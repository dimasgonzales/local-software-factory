# Software Factory Mechanics

How the local-first, crash-resilient **Flow 2 (Ship It)** runner turns a ready spec into verified multi-repo Draft PRs—without touching `main`, losing progress on crashes, or fighting human edits.

---

## The Big Picture

When an Epic enters Flow 2, the factory runs an autonomous loop across the Epic's repo DAG: **isolate workspaces → plan & emit contract checks → (per repo in DAG order) implement → open/update Draft PR → CI → Dev Smoke & Deterministic Contract Verification → Adversarial Audit (with live RO baseline/canary checks) → publish all Draft PRs together for Teammate Review**. Every step is checkpointed to SQLite with input fingerprints so crashes, multi-day pauses, spec revisions, and manual git edits all resume cleanly. The output is always **Draft PRs**, never a direct merge.

---

## 1. Isolate the Work (Ephemeral Epic Workspaces)

Before any agent touches code, the runner creates a disposable home folder for the Epic. This keeps two things cleanly separated:

- **The persistent `workdesk/` project (`~/source/workdesk`)** — reusable tools, skills, deterministic check templates, and the pinned `@earendil-works/pi-durable` harness that evolve over time.
- **The ephemeral Epic workspace (`~/source/workdesk/epics/<epic-id>/`)** — its own `state.sqlite` (via Node's built-in `node:sqlite`), `.factory.lock` (exclusive writer lockfile), artifacts (`spec.md`, optional `canaries.csv`, `plan.md`, `checks/<repo>.yaml`, `data_evidence.json`), and isolated `worktrees/<repo>/` checkouts.

Because every repo runs in a dedicated git worktree, `main` stays untouched and parallel Epics never collide. When the Epic closes, `git worktree remove` / `prune` cleans everything up.

<details>
<summary>See the local workspace layout</summary>

```mermaid
flowchart LR
    subgraph Shared["Shared (Persistent: ~/source/workdesk)"]
        TK["workdesk/\ntools, check templates, Pi Durable"]
    end

    subgraph E1["epics/epic-20261127-123/ (Active)"]
        E1S["state.sqlite · .factory.lock · spec.md\ncanaries.csv · plan.md · checks/*.yaml\ndata_evidence.json"]
        E1W["worktrees/\n├── repo-a/\n└── repo-b/"]
    end

    subgraph E2["epics/epic-20261128-124/ (Paused)"]
        E2S["state.sqlite · spec.md · plan.md\nchecks/*.yaml"]
        E2W["worktrees/\n└── repo-a/"]
    end

    TK -.-> E1
    TK -.-> E2
```

</details>

---

## 2. Survive Crashes, Invalidation & Manual Takeover (`Pi Durable`)

### How `@earendil-works/pi-durable` Actually Works (Spike-Verified)
Rather than Temporal-style replay-from-line-1, `Pi Durable` is an **explicit phase state machine (`defineTask`) + atomic typed JSON documents (`defineDoc`) + durable signals (`defineSignal`)** stored in one `node:sqlite` file:

1. **Claim intent (`Effect Sandwich`)** — record what is about to happen atomically in `FactoryStateDoc` (an idempotency key for external side effects like `git push` or `gh pr create`, and an in-flight `{ repo, stepKey, baseSha }` lock for Builder edits).
2. **Execute step** — run the agent CLI (or deterministic tool) inside a `try/catch` block, forwarding `runtime.signal` to child processes so aborts don't orphan subprocesses.
3. **Commit next phase** — persist the fingerprinted cache entry, clear any in-flight lock, and commit `{ status: "running", checkpoint: { phase: ... } }` or `{ status: "sleeping", signals: [...], checkpoint }`.

When a task parks in `status: "sleeping"` waiting on a signal, `harness.wake()` is `{ active: false }` and **no Node process stays running** — the CLI exits cleanly, and a separate process days later opens `state.sqlite`, sends the signal, and resumes directly at the paused phase. For long-running external jobs (Airflow DAGs, AWS Batch), Runner **pre-generates a deterministic `run_id` / job tag before submission** and checks/polls that existing run on restart or retry.

<details>
<summary>See the Effect Sandwich sequence diagram</summary>

```mermaid
sequenceDiagram
    participant Orch as defineTask Phase
    participant DB as Pi Durable (node:sqlite)
    participant Step as Agent CLI / Tool

    Orch->>DB: 1. runtime.commit() — Claim Intent / In-Flight baseSha Lock
    Orch->>Step: 2. Execute Effect (try/catch + forward runtime.signal)
    Step-->>Orch: Structured Result + Artifacts
    Orch->>DB: 3. runtime.commit() — Cache Fingerprint, Clear Lock & Advance/Sleep
```

</details>

### Input-Fingerprinted `defineDoc` Cache, Signals & Manual Takeover ("Escape Hatch")
Because `defineTask` resumes directly at its last committed phase instead of replaying an immutable log, a single long-lived `MultiRepoEpicTask` paired with a session-scoped `FactoryStateDoc` handles invalidation and manual takeover without DB surgery or epochs:

| Step | Cache Key Fingerprint (in `FactoryStateDoc`) | Automatically Invalidates When... |
| :--- | :--- | :--- |
| **`plan`** | `(specHash)` | `spec.md` changes (e.g., after `gaps`) |
| **`push-draft-pr` & `ci`** | `(repo, headSha)` | Builder or Human creates a new commit |
| **`runner`** | `(repo, headSha, upstreamSha)` | Repo commit or an upstream repo's commit changes |
| **`verify`** | `(repo, headSha, upstreamSha, checksHash)` | Code, upstream output, or `checks/<repo>.yaml` / `canaries.csv` changes |
| **`audit`** | `(repo, headSha, upstreamSha, specHash, round)` | Code, upstream output, or `spec.md` baseline/expectations change |

- **Normal crash / sleep / `blocked` resume:** Reopen `state.sqlite` and call `harness.resume()` (or deliver the current `HumanWake` signal) — picks up directly at the interrupted phase.
- **Human intervention (`gaps` spec edit, plan veto, manual commit in `worktrees/<repo>/`, teammate review cycle):** Send a `HumanWake` signal on the current monotonic key (`wake-${signalSeq}`). The task transitions directly to re-evaluating the DAG against `FactoryStateDoc`'s fingerprinted cache: unchanged steps are instant cache hits (e.g., editing `repo-a` keeps `repo-b`'s `ci` cached while invalidating `repo-b`'s `runner` + `verify`; committing manually at `HEAD` skips Builder and jumps straight to push → CI → Runner → Verifier → Auditor).

### Safe Dirty-Worktree Recovery (In-Flight Builder Lock)
To cleanly recover crashed half-edits **without** ever wiping a human's manual edits, the Builder phase tracks `inFlightLock: { repo, stepKey, baseSha }` inside `FactoryStateDoc`:

1. Commit `inFlightLock = { repo, stepKey, baseSha: HEAD }` right before launching Builder; clear it only after Builder commits cleanly.
2. On resume:
   - **In-flight lock exists** → Builder crashed mid-edit (or mid-rebase/merge) → run `git rebase --abort || true; git merge --abort || true` **first** (naive `git reset --hard` leaves `.git/.../rebase-merge` wedged in detached `HEAD`), then `git reset --hard <baseSha> && git clean -fd`, clear lock, and retry Builder cleanly.
   - **No lock, and `HEAD` moved** → intentional **manual takeover** → keep the manual commit, skip Builder, and push + verify + audit the new `HEAD`.
   - **No lock, and uncommitted dirty files exist** → **park (`status: "sleeping"`) & warn** (`"Uncommitted changes in worktrees/<repo> — commit to verify, or discard to resume"`); never auto-reset.

### Spike-Verified `Pi Durable` Runtime Sharp Corners
1. **No cross-process write locking (and `inspect()` checkpoint path):** Two writable `Harness.open()` processes on the same `state.sqlite` will **silently clobber** each other's commits with no error. Always acquire an exclusive OS lockfile (`epic-<id>/.factory.lock` via `openSync(..., "wx")` + stale-PID check) before writable commands, and pass `{ readOnly: true }` for `factory status [<epic-id> | --all]` viewers (reading checkpoints from `taskRow.record.state.checkpoint`, not `taskRow.state.checkpoint`; pause notifications dedupe on `signalSeq > lastNotifiedSignalSeq`).
2. **One-shot signal keys:** Sleeping on a previously consumed signal key permanently **faults** the task (unresumable). Always increment a monotonic `signalSeq` in `FactoryStateDoc` (`wake-1`, `wake-2`, ...).
3. **Uncaught throws or unchanged checkpoints permanently fault tasks:** Unlike built-in model turns, custom `defineTask` phases have **zero auto-retry on throw**, AND committing `{ status: "running", checkpoint }` with an identical checkpoint permanently faults the task (`"returned without durable progress"`). Catch *all* external I/O errors inside phases → `status: "sleeping"` (`blocked`), and either advance the checkpoint or commit doc-only (`return undefined`) when claiming pre-effect intent. Also track explicit `terminalStatus` in `FactoryStateDoc` + `onReport` because `harness.inspect().tasks` omits both `completed` and `faulted` terminal tasks.
4. **Crash-loop limit & lazy version migrations:** `settings.restartLimit` (default `5`) faults a task that crashes 5× in a row in the same phase without committing a new state. Task migrations (`migrate(input, checkpoint, fromVersion)`) run lazily **at reservation when woken** (not at `Harness.open()`), while Doc migrations (`migrate(oldValue, fromVersion)`) run on read; missing `migrate()` fails safe as `blocked: migration_failed` without corrupting SQLite — always ship additive `migrate()` handlers and pin `@earendil-works/pi-durable`'s exact version.

---

## 3. Multi-Repo DAG & Per-Gate Build–Verify–Audit Loop

Once workspaces are ready and `plan.md` + `checks/<repo>.yaml` pass human sanity-check, the runner executes repos **sequentially in DAG order** (`plan.repoDag` — upstream dependency or quickest-to-validate repo first):

1. **Per-hop isolation:** Each repo completes **Implement → Draft PR → CI → Runner → Deterministic Verifier → 2-Round Auditor** before downstream repos begin. Because `repo-a`'s output contract is verified in the shared per-Epic dev namespace before `repo-b` starts, downstream failures cleanly attribute to `repo-b`'s Builder (or emit `gaps` if `repo-a`'s contract itself was incomplete).
2. **Per-gate retry budgets (per repo):** Instead of one shared counter, each gate tracks its own `handoff` budget in `FactoryStateDoc` under an **8-turn global ceiling**:
   - **CI Checks:** up to **3** `handoff`s.
   - **Dev Validation (Runner + Verifier):** up to **3** `handoff`s.
   - **Auditor:** **2 rounds** (Round 1 proposes RO SQL against Flow 1 baselines/canaries, executed by the harness on a read-only DB handle and frozen in `FactoryStateDoc`; Round 2 **re-runs Round 1's frozen SQL verbatim** and checks resolution; still failing → park as `blocked`).
   - **Regression-bouncing rule:** Any Builder fix always re-runs cheaper gates first (CI, then Runner + Verifier if SQL/pipeline logic changed) without burning downstream gate budget.
3. **Publish together & downstream teammate invalidation:** Once every repo in `plan.repoDag` has an audited Draft PR, park for your optional quick-look, then publish all PRs together for Teammate Review. Each teammate feedback signal resets per-repo gate budgets to a **fresh mini-cap (CI: 2, Dev Validation: 2)**; if a teammate edit touches SQL/pipeline logic on an upstream repo, downstream repos automatically re-run Runner + Verifier via their updated `upstreamSha` fingerprint.

Not all failures are equal, so the runner routes them differently:

- **Domain failure (`handoff`)** — a real code, contract, or audit bug. Burns 1 retry on the failing gate + 1 global Builder turn, and loops back to Builder with failure feedback.
- **Environment or human pause (`blocked`)** — expired auth/VPN, infra flake, rate limit, `verifier_check_error`, uncommitted manual edits, or waiting on human input. Burns **0 retries**; caught inside the phase and parked (`status: "sleeping"` on a monotonic signal key) until resumed.
- **Spec or hypothesis gap (`gaps`)** — ambiguous spec, incomplete upstream contract, or Flow 1 baseline/assumption contradicted by real data. Burns **0 retries**; parked cleanly (`status: "sleeping"`) and routed back to human / Flow 1 to update `spec.md` or `plan.md`.

<details>
<summary>See the real <code>@earendil-works/pi-durable</code> orchestrator structure (TypeScript)</summary>

*Condensed structure matching the real `@earendil-works/pi-durable@1.7.0` API (`defineDoc`, `defineSignal`, `defineTask`, `openNodeSqliteStorage`) verified in the spike.*

```ts
import { defineDoc, defineSignal, defineTask, Harness } from "@earendil-works/pi-durable";
import { openNodeSqliteStorage } from "@earendil-works/pi-durable/storage/sqlite/node";
import { obj, opt, str } from "@earendil-works/pi-schema";

const FactoryStateDoc = defineDoc<FactoryState>({
  kind: "factory.state", version: 1, scope: "session",
  initial: () => ({
    epicTaskId: null, inFlightLock: null, repoHeads: {},
    fingerprintedCache: {}, budgetsByRepo: {}, frozenAuditSqlByRepo: {},
    signalSeq: 0, lastPauseReason: null,
  }),
  checkpointWhen: () => false,
});

const HumanWake = defineSignal({
  name: "factory.human-wake", version: 1,
  schema: obj({ action: str(), note: opt(str()) }),
});

type EpicCheckpoint =
  | { phase: "repo_step"; repoIdx: number; stage: "init_check" | "build" | "ci" | "dev_validate" | "audit"; feedback: string }
  | { phase: "await_human"; signalKey: string; reason: string; resumeRepoIdx: number };

const MultiRepoEpicTask = defineTask<EpicInput, EpicCheckpoint, EpicResult>({
  name: "factory.multirepo-dag",
  version: 1,
  initial: () => ({ phase: "repo_step", repoIdx: 0, stage: "init_check", feedback: "" }),
  phases: {
    repo_step: async (task, runtime, ctx) => {
      const { dag } = task.input;
      const { repoIdx, stage, feedback } = task.state.checkpoint;
      const st0 = (await runtime.snapshot(FactoryStateDoc, ctx))!;
      if (repoIdx >= dag.length) return parkForHuman(runtime, ctx, st0, "ready_for_teammate_review", 0);

      const node = dag[repoIdx];
      const headSha = git(node.worktree, "rev-parse", "HEAD");
      const upstreamSha = hashUpstream(node.dependsOn, st0.repoHeads);

      try {
        if (stage === "init_check") {
          // 1. Auto-reset ONLY when an in-flight Builder crash lock exists; never wipe manual human edits
          if (st0.inFlightLock?.repo === node.repo) {
            git(node.worktree, "reset", "--hard", st0.inFlightLock.baseSha);
            git(node.worktree, "clean", "-fd");
            return commitPhase(runtime, ctx, (st) => { st.inFlightLock = null; },
              { phase: "repo_step", repoIdx, stage: "build", feedback });
          }
          if (git(node.worktree, "status", "--porcelain")) {
            return parkForHuman(runtime, ctx, st0, `uncommitted_manual_edits:${node.repo}`, repoIdx);
          }
          // Start at CI on current HEAD (manual commits skip Builder automatically!)
          return commitPhase(runtime, ctx, () => {}, { phase: "repo_step", repoIdx, stage: "ci", feedback: "" });
        }

        if (stage === "build") {
          // Acquire durable in-flight lock BEFORE launching headless CLI (forward runtime.signal!)
          await runtime.commit(async (tx) => {
            (await tx.doc(FactoryStateDoc)).inFlightLock = { repo: node.repo, stepKey: `build:${headSha}`, baseSha: headSha };
            return undefined;
          }, ctx);
          await runHeadlessBuilderCli(node, feedback, runtime.signal); // strips AWS_* env vars
          commitCleanChanges(node.worktree);
          return commitPhase(runtime, ctx, (st) => {
            st.inFlightLock = null;
            st.budgetsByRepo[node.repo].totalTurns += 1;
          }, { phase: "repo_step", repoIdx, stage: "ci", feedback: "" });
        }

        if (stage === "ci") {
          // Fingerprinted cache key: ci:<repo>:<headSha> (survives upstream/downstream changes)
          return runCachedGate(runtime, ctx, `ci:${node.repo}:${headSha}`, () => runCI(node, headSha), /* cap: 3 */);
        }

        if (stage === "dev_validate") {
          // Fingerprinted keys include upstreamSha & checksHash (repo-a edit auto-invalidates repo-b!)
          // Runner uses deterministic run_id; Verifier runs 100% deterministic templates (zero LLM)
          return runCachedDevAndVerify(runtime, ctx, node, headSha, upstreamSha, /* cap: 3 */);
        }

        if (stage === "audit") {
          // Round 1 proposes RO SQL executed on a readOnly DB handle & frozen in FactoryStateDoc;
          // Round 2 re-runs Round 1's frozen SQL verbatim. Ready -> advance repoIdx + 1!
          return runAuditorRound(runtime, ctx, node, headSha, upstreamSha, /* cap: 2 rounds */);
        }
      } catch (err) {
        // NEVER throw uncaught out of a phase (throws permanently fault the task!)
        return parkForHuman(runtime, ctx, st0, `blocked_runtime_error:${String(err)}`, repoIdx);
      }
    },

    await_human: async (task, runtime, ctx) => {
      const { signalKey, resumeRepoIdx } = task.state.checkpoint;
      const sig = await runtime.readSignal(HumanWake, signalKey, ctx);
      if (!sig) {
        await runtime.commit(() => ({ status: "sleeping", signals: [HumanWake.key(signalKey)], checkpoint: task.state.checkpoint }), ctx);
        return;
      }
      if (sig.kind === "value" && sig.value.action === "approve") {
        const st0 = (await runtime.snapshot(FactoryStateDoc, ctx))!;
        await runtime.commit(() => ({ status: "terminal", outcome: { status: "completed", result: { repoHeads: st0.repoHeads } } }), ctx);
        return;
      }
      // Manual takeover / spec edit / teammate review: resume at init_check with fresh mini-cap
      await runtime.commit(async (tx) => {
        const st = await tx.doc(FactoryStateDoc);
        st.lastPauseReason = null;
        return { status: "running", checkpoint: { phase: "repo_step", repoIdx: resumeRepoIdx, stage: "init_check", feedback: "" } };
      }, ctx);
    },
  },
  abort: async (_t, runtime, ctx) => {
    await runtime.commit(() => ({ status: "terminal", outcome: { status: "aborted" } }), ctx);
  },
});

// CLI entrypoint always acquires exclusive OS lockfile (.factory.lock) before writable Harness.open();
// read-only viewers (`factory status`) pass `{ readOnly: true }` and skip the writer lock.
```

</details>

---

## Appendix: Agent Pitfalls & Safeguards

Beyond the runner mechanics above, autonomous SDLC loops fail in predictable ways—agents claiming tests passed when they didn't, infinite fix loops, credential leakage, concurrent SQLite clobbering, or stale evidence after human edits. These cross-cutting safeguards defend against common agent and runtime pitfalls structurally (deterministic verification, per-gate retry caps, fingerprinted `defineDoc` cache, exclusive lockfiles, role env stripping, narrow tool allowlists, shared per-Epic dev namespaces) rather than relying on prompts.

<details>
<summary>See the full guardrails &amp; failure modes reference</summary>

| Failure Mode | Guardrail |
| :--- | :--- |
| False "tests passed" claims | Run lint/tests deterministically outside the LLM. |
| Self-graded or improvised data checks | Verifier runs **100% deterministic templates** for `spec.md` Data Contracts (`checks/<repo>.yaml` + optional `canaries.csv`); clean-context Auditor checks behavioral/volume/canary alignment live via RO SQL (executed on a read-only DB handle) against Flow 1 baselines and logs exact executed SQL + numbers. |
| Moving goalposts across Auditor rounds | Auditor **freezes Round 1's RO SQL** into `FactoryStateDoc` / `data_evidence.json` and re-runs it verbatim in Round 2 for apples-to-apples verification. |
| Shared dev pollution / cloud spend | Shared per-Epic dev namespace/prefix (DAG order) + hard retry/cost cap. |
| Cheap lint failures starving downstream gates / infinite fix loops | Independent per-repo gate caps (**CI: 3**, **Dev Validation: 3**, **Auditor: 2 rounds**) under an **8-turn global ceiling** → park as `blocked`; fresh mini-cap per teammate review cycle. |
| Scope creep / spec gaps | Auditor checks PR against ACs & Non-Goals; `gaps` parks cleanly (`status: "sleeping"`, 0 retries) and routes back to Spec / human. |
| Stale checkpoints on `gaps` / manual takeover | Input-fingerprinted cache in `FactoryStateDoc` (`specHash`, `checksHash`, `headSha`, `upstreamSha`) + monotonic `HumanWake` signals so unchanged steps stay cached and manual commits in `worktrees/<repo>/` verify cleanly without DB surgery. |
| Mid-step crash leaving dirty or wedged worktree *(spike-verified)* | In-flight Builder lock (`{ repo, stepKey, baseSha }` in `FactoryStateDoc`) runs `git rebase --abort \|\| true; git merge --abort \|\| true` **first** before `git reset --hard <baseSha> && git clean -fd` (naive `reset --hard` leaves `.git/.../rebase-merge` wedged in detached `HEAD`), and **only** on crashed Builder claims; never resets manual human edits (uncommitted human files park with a warning). |
| Orphaned grandchild processes on timeout/abort *(spike-verified)* | Spawn agent CLIs with `detached: true` and kill the entire process group via `process.kill(-child.pid, "SIGTERM")` (escalating to `SIGKILL` after 2s); plain `child.kill()` leaks grandchild shell commands. |
| Concurrent CLI writers clobbering SQLite *(spike-verified)* | Acquire an exclusive OS lockfile (`epic-<id>/.factory.lock` with stale-PID check) before every writable `Harness.open()`, and force `{ readOnly: true }` for status/viewer commands. |
| Reused signal key, unchanged checkpoint, or uncaught throw permanently faulting a task *(spike-verified)* | Allocate monotonic signal keys (`wake-${++signalSeq}`), advance checkpoint (or commit doc-only with `return undefined`) on pre-effect claims, catch all external I/O inside `defineTask` phases → `status: "sleeping"` (`blocked`), and track explicit `terminalStatus` in `FactoryStateDoc` + `onReport` (since `inspect().tasks` omits terminal `faulted` tasks). |
| Zero-diff Builder spin loop *(spike-verified)* | Check `git status --porcelain` after Builder exits `0`; if zero files changed (`newHead === baseSha`), never advance into cached CI/Runner — pass `git ls-files` + `priorAttempts` feedback and park `blocked:builder_noop` after 2 consecutive zero-diff turns. |
| Local/small model tool/JSON/reasoning quirks *(spike-verified)* | Strip `bash` from read-only roles (detect edits via `git status`/`HEAD`, never tool names); minimize `--tools` per role and **always override `--system-prompt`** when using `--no-tools` (otherwise default coding prompts make local models hallucinate garbled tool-call tokens); cap `--thinking` + enforce a hard subprocess wall-clock timeout; stream-parse `--mode json` keeping only `message_end`; parse JSON robustly across fences/prose. |
| Upstream repo edit invalidating downstream repo | Downstream Runner & Verifier cache keys include `upstreamSha`, so teammate SQL/logic edits to `repo-a` automatically re-run Runner + Verifier on `repo-b` while keeping `repo-b`'s `ci` cached. |
| Duplicate pushes/PRs | Idempotency keys + check-before-create per branch (`epic/<id>/<repo>`). |
| Duplicate cloud jobs on crash / sleep | Pre-generate deterministic `run_id` / job tag before submit; on replay, poll/follow up on the existing external run rather than re-triggering. |
| Branch drift / merge conflicts during pauses | Auto-sync before Draft → Ready (rebase while Draft; merge commit after publish to preserve review diffs). Re-run Runner + Verifier if `main` touched upstream SQL/DAGs or on non-trivial conflicts, and verify `main` changes weren't dropped. |
| Context bloat / retry amnesia | Fresh context per step, seeded with a concise summary of prior failed attempts. |
| Working tree collisions | Ephemeral per-Epic `worktrees/<repo>/` + `git worktree prune` on Epic close. |
| Role credential leakage, prompt-injected PR comments & forbidden `git`/`gh` commands | Strip cloud/compute env vars per role (`env` / `NodeExecutionEnv.shellEnv`), filter teammate PR comments through a human `triage.json` boundary (`accept` \| `reject` \| `scope_gap`, stripping rejected items and wrapping accepted text in `<untrusted_pr_comment>`), and prepend a `restricted-bin/` `PATH` shim blocking `git push` and mutating `gh` subcommands (`pr comment\|review\|merge\|ready`, exit `126`) as defense-in-depth beyond `--disallowedTools`. |
| Non-idempotent pipelines or O(N²) full scans masked by a 1-day slice | Verifier supports `idempotent_rerun` (runs the bounded dev slice twice and asserts identical `rowCount`, `distinctGrainCount`, and checksum) and `query_plan_guard` (`SqlExecutor.explain()` recording `EXPLAIN` plans, full scans, automatic temp indexes, and nested-loop warnings in `data_evidence.json`). |
| Stale data evidence after PR edits | Deterministically re-run Runner + Verifier (and downstream dependents) on teammate-requested SQL/pipeline/DAG edits. |
| Auth / infra flakes or malformed check configs burning retries | Classify auth/VPN/rate-limit/infra flakes and `verifier_check_error` as `blocked` (0 retries burned, park & wake on signal), not `handoff`. |
| `workdesk` drift during multi-day pauses | Pin exact `@earendil-works/pi-durable` version in `workdesk/package.json` and write additive `migrate()` handlers on task version bumps (missing `migrate()` fails safe as `blocked: migration_failed`). |

</details>

---

**Related:** [Work Workflows](./01_work_workflows.md) · [Agent Harness & Stack](./02_agent_harness_stack.md) · [Step Outcomes](./contracts/step_outcomes.md)
