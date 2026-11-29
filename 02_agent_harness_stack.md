# Agent Harness & Stack

Architecture for running [01_work_workflows.md](./01_work_workflows.md), prioritized around **Flow 2 (Ship It)** as the primary unlock.

**Core principle:** Let headless agent CLIs (`claude`, `codex`, `omp`) + MCPs do the work across five least-privilege roles (**Planner**, **Builder**, **Runner**, **Verifier**, **Auditor**) with explicit I/O contracts, wrapped in **Pi Durable** so progress survives crashes, per-gate retry caps are enforced, stale checkpoints invalidate cleanly, and multi-day PR pauses resume without friction.

---

## Roles, Permissions & I/O Contracts

| Role | Focus & Permissions | Inputs | Outputs | Concrete Choice |
| :--- | :--- | :--- | :--- | :--- |
| **Pi Durable** *(Runtime Rail)* | Explicit `defineTask` phase state machine + `defineDoc` fingerprinted cache (`specHash`, `checksHash`, `headSha`, `upstreamSha`), monotonic one-shot `defineSignal` pauses (zero idle process), exclusive `.factory.lock` writer guard, per-gate retry caps & crash-safe Builder lock | Step outcomes (`ready` / `handoff` / `gaps` / `blocked`) & signals | Resumable SQLite state & artifacts | **Pi Durable** (`@earendil-works/pi-durable`, `node:sqlite`) |
| **Planner** *(2a)* | Decomposes Spec/Epic into sequential repo DAG, merge order, reference dev slice & per-repo deterministic contract checks (no blind custom SQL); **no code edits**. Repo (RO) + Jira MCP | `spec.md` (contracts + Flow 1 baselines/canaries) + Jira Epic | `plan.md` + `checks/<repo>.yaml` → *(post-sanity-check)* Child Jira issues | Headless **`claude` / `omp`** + Jira MCP |
| **Builder** *(2b)* | Implements code & fixes feedback under an in-flight crash-recovery lock; **no cloud job triggers**. Worktree (RW) + Git/GitHub MCP | `plan.md` + `priorAttempts` / failure or review findings | Pushed Draft PR commit (or `gaps`) | Headless **`claude` / `omp`** + GitHub MCP |
| **Runner** *(2b)* | Triggers & monitors bounded dev runs in DAG order on Flow 1's reference slice using a pre-generated deterministic `run_id`/tag (resumes by polling the existing run); **no code edits, no data queries**. Dev compute (Airflow / AWS Batch) | Draft PR ref(s) + shared per-Epic dev namespace + reference dev slice | `run.json` (incl. external `run_id`): `ready` (run succeeded), `handoff` (runtime logs → Builder), or `blocked` (infra flake / cap hit → Human) | Thin script or small **`claude` / `omp`** operator |
| **Verifier** *(2b)* | **100% deterministic template runner (zero LLM)** verifying output data against `spec.md` Data Contracts (+ optional `canaries.csv` lookup); **no code edits, no job triggers**. Read-only data / SQL | `checks/<repo>.yaml` + `run.json` output ref (+ optional `canaries.csv`) | `data_evidence.json` (exact SQL, results + bounded `LIMIT 10` failing-row sample): `ready`, `handoff` (contract bug), or `blocked` (stale dev inputs / `verifier_check_error`) | Deterministic SQL template runner |
| **Auditor** *(2b)* | Clean-context adversarial reviewer; **no code edits, no job triggers**. GitHub MCP/`gh` + RO data | Draft PR diff + `plan.md` + `spec.md` (baselines/canaries) + `data_evidence.json` | Labeled Draft PR review + RO behavioral/volume/canary SQL evidence (Round 1 SQL frozen & re-run verbatim in Round 2) | Headless **`codex` CLI** + GitHub MCP/`gh` |
| **Teammate** *(Human)* | Reviews the pre-audited PRs (published together across Epic repos), leaves final comments, and approves | Pre-audited PRs | PR comments (→ Builder + downstream re-verify if upstream SQL/logic changed) or Approval (→ Merge Gate) | GitHub PR Review |

*Flow 1 (Discovery & Design) stays lightweight and interactive (`omp` / `claude`) for now.*

---

## Flow 2b: PR Execution & Data Validation Loop

![Flow 2b: PR Execution & Data Validation Loop](./diagrams/harness_flow2b_cycle.png)
<sub>Source: [harness_flow2b_cycle.drawio](./diagrams/harness_flow2b_cycle.drawio)</sub>

---

## Deeper Details

<details>
<summary>Data engineering E2E, multi-repo DAG &amp; adversarial PR review model</summary>

- **2a. Planner sets the execution plan & contract checks:** **Planner** translates `spec.md` into platform conventions, a **sequential repo DAG** (upstream dependencies or quickest-to-validate repo first), **cross-repo merge/deploy order** (backward-compatible/expand-and-contract by default), the **reference dev slice** from Flow 1, and templated per-repo **Data Contract checks** (`checks/<repo>.yaml`, zero hand-written blind SQL) locally for human sanity-check *before* creating Jira child issues.
- **2b. Sequential multi-repo DAG with per-hop isolation (v1):** Repos run sequentially in DAG order (`repo-a`, then `repo-b`). `repo-a` is built, tested in isolation, and contract-verified on its own output (`analytics.clean_events`) in the shared per-Epic dev namespace *before* `repo-b` runs and verifies the integration point (`analytics.daily_metrics`). That makes failure attribution unambiguous (`repo-b` failures route to `repo-b`'s Builder, or emit `gaps` if `repo-a`'s contract itself was incomplete). All repos finish through **Auditor** as Draft PRs, then publish together for Teammate Review.
- **2b. Dev Smoke Test (Runner) + Deterministic Contract Check (Verifier):**
  1. *Dev Smoke Test (**Runner**):* Pre-generates a deterministic external `run_id` / job tag before submitting, then triggers and monitors the PR code on Flow 1's **reference dev slice** (e.g., 1 partition / 1 day) in a **shared per-Epic dev namespace/prefix** (Airflow DAG / AWS Batch) with a hard retry/cost cap. On restart or resume after laptop sleep/crash, Runner checks and follows up on that existing `run_id` instead of launching a duplicate job. If it fails, Runner attaches runtime logs and routes code bugs to **Builder** (`handoff`), or pauses as `blocked` for a Human on dev infra flakes.
  2. *Deterministic Data Contract Check (**Verifier**):* Zero-LLM template runner. First pre-checks that upstream dev inputs are present/fresh (`blocked` if stale/empty). Then executes templated structural checks (`schema_contract`, `unique_grain`, `not_null`, simple numeric/row-count bounds, plus optional `canaries.csv` lookup), recording **exact SQL, aggregate results, and—on failures—a bounded sample of offending rows** (`LIMIT 10`, capped for context-window hygiene) in `data_evidence.json`. Contract violations emit `handoff`; malformed check configs emit `blocked` (`verifier_check_error`) so Builder is never asked to fix a broken check file.
- **2b. Adversarial Review + Live RO Baseline Check (2-round Auditor → Builder loop):** A clean **Auditor** (`codex` with RO data access) audits the Draft PR diff and `data_evidence.json`, and runs live read-only SQL against the real dev output to verify `spec.md`'s **behavioral, volume, reconciliation, and canary expectations** against Flow 1's recorded baseline. **Round 1** surfaces findings and records exact executed SQL + raw numbers in `data_evidence.json` (and the PR summary); **Round 2** **re-runs Round 1's frozen SQL verbatim** (no moving goalposts) and verifies findings were addressed before a teammate ever looks at the PR.

</details>

<details>
<summary>Full Flow 2 phase-by-phase mapping (2a, 2b, 2c)</summary>

| Phase / Step | Actor | What Happens / Loop |
| :--- | :--- | :--- |
| **2a. Plan the Work** | Planner (`claude` + Jira MCP) | Reads `spec.md` + Epic, drafts local `plan.md` (repo DAG, merge order, reference dev slice) & templated `checks/<repo>.yaml` → **Paused for human sanity-check** → creates child Jira issues |
| **2b. Build & Draft PR** | Builder (`claude` / `omp`) | Implements repo issue sequentially in DAG order inside isolated worktree (with in-flight crash-recovery lock) & pushes Draft PR (CODEOWNERS suppressed while Draft) |
| **2b. CI Checks** | GitHub CI | Unit tests, lint, typechecks (cap: 3 `handoff`s/repo) → **CI red loops back to Builder** |
| **2b. Dev Smoke Test** | Runner (Dev Platform) | Runs & monitors Airflow / AWS Batch in shared per-Epic dev namespace on Flow 1's reference slice (shared Dev Validation cap: 3 `handoff`s/repo) → **Code failure loops back to Builder; infra flake pauses as `blocked`** |
| **2b. Data Contract Check** | Verifier (Deterministic SQL) | Runs templated Data Contract checks (`checks/<repo>.yaml` + optional `canaries.csv`) per hop and emits `data_evidence.json` → **Contract mismatch loops back to Builder; stale input/check error pauses as `blocked`** |
| **2b. Adversarial Review** | Auditor (`codex`, clean + RO data) | 2 rounds on Draft PR: Round 1 audits code + runs live RO SQL vs. Flow 1 baselines/canaries/expectations; Round 2 re-runs frozen Round 1 SQL & verifies resolution |
| **2b. Teammate Review** | Teammate *(Pi Durable paused)* | All Epic Draft PRs published together after quick-look → **Comments loop back to Builder with a fresh mini-cap (re-run CI + Runner/Verifier; if upstream SQL/logic changed, also auto-re-run downstream repos' Runner + Verifier); Approval advances to Merge Gate** |
| **2c. Prod Validation** | Verifier + Human | Merge & deploy; verify prod impact vs. Epic expectations → **Human confirms & closes Jira Epic** |

</details>

<details>
<summary>Key design guardrails</summary>

- **MCPs for messy I/O:** Use Jira MCP, GitHub MCP/`gh`, etc. inside `claude`/`codex` instead of writing custom API wrappers.
- **Concrete merge/CI signals:** Advance past CI and Merge Gates on actual GitHub status (`gh pr checks`, `gh pr view` approval), never on an LLM guess.
- **Fresh context per step (with retry memory):** Builder and Auditor invocations start clean with only the target worktree, PR, prior step artifacts, and a concise summary of previous failed attempts (to prevent oscillation).
- **Per-gate retry budgets & regression bouncing:** Independent per-repo caps (**CI: 3**, **Dev Validation [Runner+Verifier]: 3**, **Auditor: 2 rounds**) under an **8-turn global ceiling**, plus a fresh mini-cap per teammate review cycle. Any Builder fix re-runs cheaper gates first without burning downstream gate budget.
- **Fingerprinted cache, one-shot signals & manual takeover:** `Pi Durable` is an explicit phase state machine (`defineTask` + `defineDoc` + `defineSignal`), not a replay-from-line-1 log—so tasks resume directly at their last committed phase with zero idle process while `sleeping`. Caching step results in `FactoryStateDoc` by input fingerprints (`specHash`, `checksHash`, `headSha`, `upstreamSha`) lets human interventions (`gaps`, plan veto, manual commits in `worktrees/<repo>/`, teammate review) wake the task via monotonic one-shot signals (`wake-${seq}`)—reusing unchanged cached steps and re-running only stale ones. An in-flight Builder lock distinguishes crashed half-edits (auto-reset) from intentional human edits (never wiped).
- **Pi Durable runtime guardrails (spike-verified):** Wrap every writable CLI invocation in an exclusive OS lockfile (`epic-<id>/.factory.lock`) because `Pi Durable` has no cross-process write lock (concurrent writers silently clobber in-memory state); open status/viewer commands with `{ readOnly: true }`. Catch all external I/O errors inside `defineTask` phases and commit a `sleeping` (`blocked`) state (any uncaught `throw` or reused signal key permanently `fault`s the task). Forward `runtime.signal` to child CLI processes so aborts don't orphan subprocesses, and pin exact `@earendil-works/pi-durable` versions (pre-1.0 API stability) with additive `migrate()` functions on version bumps.
- **Isolated dev runs & PR hygiene:** Dev smoke tests write to a shared per-Epic dev namespace/prefix (so multi-repo PRs test together in DAG order) with a hard retry/cost cap. Auditor posts **one batched `COMMENT` review per round** on Draft PRs (reusing your `gh` credentials), restricted to `blocking:` findings (no style nits), includes exact executed RO SQL + numbers, and resolves addressed threads in Round 2.
- **Enforced role boundaries & narrow tool allowlists:** Enforce least privilege via environment stripping (e.g., unset `AWS_*` / compute creds for Builder via `env` or `NodeExecutionEnv.shellEnv`) and strict per-role tool allowlists, not prompts alone. Never grant `bash` to read-only roles (models can bypass `edit` and mutate files via `bash`/`python3`, and extra tools cause eager exploration on local models); detect edits via `git status` / `HEAD` SHA rather than tool names, execute Auditor's RO SQL on a strictly read-only database handle, override `--system-prompt` whenever passing `--no-tools` (prevents local models from hallucinating raw tool-call tokens), and cap `--thinking` + subprocess wall-clock timeouts.
- **Constrained stacked PRs & worktrees:** Use 1 worktree per repo per Epic if using `gt` / `git-spice` (Git forbids checking out the same branch in two worktrees), or use `jj` workspaces if you want 1 directory per stacked PR.
- **Automated branch sync with `main` & conflict handling:** Sync with `main` right before publishing Draft → Ready (rebase + `--force-with-lease` while Draft) and only on demand after publish when `CONFLICTING` or required by branch protection (prefer `git merge origin/main` after publish to preserve incremental review diffs, and watch for stale-approval dismissal rules). Even on a clean sync, check `git diff --name-only <old-base>..<new-base>` and re-run Runner + Verifier if `main` touched shared/upstream SQL, models, or DAGs. On non-trivial conflict resolution by Builder, re-run CI + Runner + Verifier and pass the conflicting `main` diff to Auditor (or pause for a quick human check) so recent `main` changes aren't silently dropped.

</details>

<details>
<summary>Tool snapshots: Pi Durable &amp; Oh My Pi</summary>

- **Pi Durable (`@earendil-works/pi-durable`):** Explicit phase state machine (`defineTask`), typed JSON documents (`defineDoc`), durable one-shot signals (`defineSignal`), and durable agent conversations (`Harness`) on Node's built-in `node:sqlite`. Parks with zero running process (`Wake: { active: false }`), survives crashes/sleep, and supports both wrapping external CLIs (`pi`, `claude`, `codex` + MCPs) in `defineTask` phases and running native `pi-ai` models directly inside `Harness`. *(Pin exact versions — marked experimental.)*
- **Oh My Pi (`omp`):** Batteries-included Pi fork (LSP, DAP, worktree subagents, memory). Strong fit for interactive Flow 1 and optional as the Builder runner in Flow 2.

</details>

---

## Next Decisions (v1 Scope)

1. **Sequential multi-repo v1 (locked in; defer intra-repo stacks & parallel Builders):** Build the sequential DAG, 1-PR-per-repo slice of **2b** (per-hop verification in a shared per-Epic dev namespace) before adding intra-repo stacked PRs or parallel Builders.
2. **Pick a stacked PR / workspace strategy:** Decide between 1 worktree per repo + `gt`/`git-spice`, or 1 workspace per PR with `jj`.
3. **CLI-wrapper vs. native `Pi Durable` roles (spike-verified):** Use `defineTask` wrapping headless CLIs (`pi`, `claude`, `codex` + MCPs) as the default v1 execution path so all roles share one uniform durable orchestrator across providers/MCPs, while keeping native `Harness` + `pi-ai` (4.4s local-model turns with mid-turn tool durability) available for pure-Pi roles later.

---

**Related:** [Work Workflows](./01_work_workflows.md) · [Mechanics Reference](./03_software_factory_mechanics.md) · [Spec Contract](./contracts/spec_contract.md) · [Step Outcomes](./contracts/step_outcomes.md)
