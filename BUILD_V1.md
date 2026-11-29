# Build Guide (v1): Local Software Factory Bootstrap

Self-contained handoff & build specification for setting up **`workdesk/`** (`~/source/workdesk`) on a target machine (with **`claude`** and **`codex`** installed) using everything locked down in this repo and verified in our `@earendil-works/pi-durable@1.7.0` spikes.

---

## Starter Prompt (Paste into Claude Code / Codex on the Target Machine)

> Read [README.md](./README.md), [02_agent_harness_stack.md](./02_agent_harness_stack.md), [03_software_factory_mechanics.md](./03_software_factory_mechanics.md), [contracts/spec_contract.md](./contracts/spec_contract.md), [contracts/step_outcomes.md](./contracts/step_outcomes.md), and [BUILD_V1.md](./BUILD_V1.md).
>
> Start with **Setup Step 0 (Machine Discovery & Smoke Tests)** in `BUILD_V1.md`. Inspect my installed CLIs/MCPs without printing secrets, verify the headless flags for `claude` (company SSO OAuth — do NOT pass `--bare`) and `codex`, and ask me the 4 short environment questions before scaffolding `~/source/workdesk`. Follow the v1 scope boundary, implement and verify **Setup Step 1A** before **Setup Step 1B**, and follow all spike-verified `Pi Durable` invariants strictly.

---

## 1. Strict v1 Scope Boundary

**Build in v1 (Flow 2b Core + Thin Work Adapters):**
- Local `factory` CLI (`init`, `run`, `resume`, `signal`, `status [--all]`, `cleanup`) backed by `@earendil-works/pi-durable@1.7.0` on Node's built-in `node:sqlite`, with deterministic **Spec Readiness Lint** in `init`, lock-free multi-Epic `status --all`, and deduped pause notifications (`lastNotifiedSignalSeq`).
- Ephemeral per-Epic workspaces (`~/source/workdesk/epics/<epic-id>/`) with isolated `worktrees/<repo>/`, `state.sqlite`, `.factory.lock`, `spec.md`, optional `canaries.csv`, `plan.json` (with work tiers `full` | `code-only` | `small-fix`), `checks/<repo>.yaml`, `triage/*.json`, and `data_evidence_<repo>.json`.
- Sequential multi-repo DAG execution (`plan.json` `repoDag`, 1 PR per repo) with per-hop isolation & verification before downstream repos run, plus live RO **2a Planner** (`claude --restricted --json-schema`).
- Independent per-repo retry budgets (**CI: 3**, **Dev Validation: 3**, **Auditor: 2 rounds**, **8-turn global ceiling**; **fresh mini-cap CI: 2 / Dev: 2** per teammate review cycle) + regression-bouncing rule + human-triaged teammate comments (`triage.json`: `accept` | `reject` | `scope_gap`).
- **100% deterministic Verifier** (template checks for `spec.md` Data Contracts + optional `canaries.csv` lookup, **`idempotent_rerun`** double-run check, and **`query_plan_guard`** via `SqlExecutor.explain()` — zero LLM).
- **2-round clean-context RO Auditor (`codex`)** checking PR diff + `data_evidence.json` + live RO SQL vs. Flow 1 baselines/canaries (Round 1 SQL executed on a read-only handle & frozen in `FactoryStateDoc`; Round 2 re-runs frozen SQL verbatim; code-only/small-fix tiers skip RO SQL).
- Crash-safe in-flight Builder lock, manual git takeover escape hatch, downstream invalidation via `upstreamSha`, exclusive OS lockfile, `restricted-bin/` PATH shim, and automated **local mock 2-repo E2E + Tier-1 validation suite** before touching real repos.

**Explicitly DEFER to v1.5+ (Do NOT over-build in v1):**
- Automatic Jira child issue creation / status sync (keep 2a local `plan.json` + `checks/<repo>.yaml` first, or manual Jira sync).
- Intra-repo stacked PRs (`gt`/`git-spice`/`jj`) and parallel Builders across independent repos.
- Flow 2c multi-day prod DAG waits / rollback automation.
- Automated dev warehouse / S3 garbage collection (log a reminder on `factory cleanup` instead).
- Cross-Epic telemetry rollups.

---

## 2. Setup Step 0: Machine Discovery & Smoke Tests (Do First)

Before writing code on the target machine, execute these read-only checks (never echo API keys, tokens, or `.env` secrets):

1. **Runtime & core CLIs:**
   - Check `node -v` (**requires `Node >= 22.19.0`** for `node:sqlite` + `@earendil-works/pi-durable@1.7.0`), `git --version`, `gh --version` (and `gh auth status`).
   - Check `claude --version` (**requires `2.1.x+` native binary** — older npm `2.0.x` crashes on Node 26 because `Buffer.SlowBuffer` was removed) and `codex --version` (tested on `0.172.0`).
2. **Verify headless flags (pre-verified below) with a 1-shot smoke test:**
   - Confirm the exact tested `claude` and `codex` invocations in **Section 3B** work on this machine (using local MTPLX if available for zero-cost testing, or your configured work auth).
3. **Discover available work-environment tooling (read-only):**
   - Check which data/compute CLIs exist (`which dbt airflow aws snow bq psql duckdb trino sqlite3` etc.) and what MCPs are configured in Claude/Codex configs (names only, no credentials).
4. **Ask the human these 4 targeted questions before scaffolding `~/source/workdesk` (ephemeral Epic workspaces live at `~/source/workdesk/epics/`):**
   1. **Dev compute & dev data sourcing (Runner):** What triggers and monitors a bounded dev slice (e.g., Airflow REST/CLI, AWS Batch, Databricks, local dbt/script), how is the shared per-Epic dev namespace/schema passed, and how are upstream dev inputs populated (read-only prod reads, zero-copy clones, or seeded fixtures)?
   2. **Read-only Warehouse SQL (Verifier + Auditor):** Which warehouse & read-only CLI/driver should `SqlExecutor` use (e.g., Snowflake `snow`/`snowflake-sdk`, BigQuery `bq`, Athena, Postgres, DuckDB)?
   3. **PR & Auditor noise preference for v1:** Should Builder push Draft PRs + Auditor post batched Draft PR comments from day 1, or keep Round 1/2 Auditor output local (`audit_r1.json` / `audit_r2.json`) and post a single Verification & Audit Summary when publishing Draft → Ready? (Also confirm any `gh` push/PR restrictions.)
   4. **Pause notifications:** Terminal exit + macOS `osascript` notification, or also a Slack webhook/self-DM?

---

## 3. Pinned Dependencies, Verified CLI Flags & `Pi Durable` Patterns

### 3A. Pinned `package.json` (`@earendil-works/pi-durable@1.7.0`)

Create `~/source/workdesk/package.json` with `"type": "module"` (Node >= 22.19 runs `.ts` natively or via `tsx`) and **pin exact versions** because `pi-durable` is marked experimental:

```json
{
  "name": "workdesk",
  "private": true,
  "type": "module",
  "engines": { "node": ">=22.19.0" },
  "dependencies": {
    "@earendil-works/chord": "1.7.0",
    "@earendil-works/pi-ai": "1.7.0",
    "@earendil-works/pi-durable": "1.7.0",
    "@earendil-works/pi-schema": "1.7.0",
    "yaml": "^2.7.0"
  }
}
```

### 3B. Live-Verified `claude` & `codex` Headless Invocations (Work SSO OAuth Default + Local MTPLX Dev Mode)

Default target environment is a work laptop using **company-paid Claude Code (SSO OAuth)** and **Codex** (no Bedrock/Vertex, so stripping `AWS_*` / compute creds from Builder never interferes with LLM auth). Both CLIs were also de-risked live against a local **MTPLX** server (`http://127.0.0.1:8000`) for zero-cost offline testing.

#### Claude Code (`2.1.332`+) — Builder (RW) & Planner (RO)

```bash
# Production default (Work SSO OAuth — DO NOT pass --bare, keep keychain/OAuth, strip cloud/compute creds):
env -u AWS_ACCESS_KEY_ID -u AWS_SECRET_ACCESS_KEY -u AWS_SESSION_TOKEN -u AWS_PROFILE \
    -u GOOGLE_APPLICATION_CREDENTIALS \
  claude -p \
    --no-session-persistence \
    --setting-sources project,local \
    --tools "Read,Edit,Write,Bash,Glob,Grep" \
    --permission-mode dontAsk \
    --permission-prompts none \
    --allowedTools "Read,Edit,Write,Glob,Grep,Bash(pytest*),Bash(node *),Bash(git diff*),Bash(git status*)" \
    --disallowedTools "Bash(aws *),Bash(git push*),Bash(gh pr comment*),Bash(gh pr merge*),Bash(gh pr review*)" \
    --output-format json \
    -- \
    "<prompt>"
```

- **Read-Only Planner / JSON mode:** Add `--restricted --tools "Read,Glob,Grep" --allowedTools "Read,Glob,Grep"` (or `--tools "" --system-prompt "..."` for pure JSON) + `--json-schema '<schema>'` (always put `--` before `"<prompt>"` or pipe via `stdin`). `--output-format json` returns a parsed `structured_output` field directly (verified working with tools in 4.2s).
- **Local MTPLX Dev Mode (zero-subscription testing):** Swap `--setting-sources project,local` for `--bare --model mtplx-inkling-2-mini-optimized-quality --effort low`, unset `CLAUDE_CODE_OAUTH_TOKEN`, and set `ANTHROPIC_API_KEY=mtplx-local ANTHROPIC_BASE_URL=http://127.0.0.1:8000 ANTHROPIC_MODEL=mtplx-inkling-2-mini-optimized-quality CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 ENABLE_TOOL_SEARCH=false`.
- **Verified Claude CLI sharp corners:**
  1. **Never pass `--bare` with SSO OAuth!** `--bare` skips keychain/OAuth (only reads `ANTHROPIC_API_KEY` or `--settings`) — use `--no-session-persistence --setting-sources project,local` on the work laptop, and reserve `--bare` strictly for API-key / local MTPLX dev runs.
  2. **Always put `--` before the positional prompt (or pipe via `stdin`)!** `--tools`, `--allowedTools`, and `--disallowedTools` are variadic flags — omitting `--` causes `claude` to swallow your prompt as a tool name and exit `1`.
  3. **Always separate `stdout` and `stderr`!** Claude writes `[claude-code:unrecognized_model] ...` and warnings to `stderr` — merging `2>&1` breaks `JSON.parse(stdout)`.
  4. **`--permission-mode dontAsk --permission-prompts none`** prevents headless hangs: denied tool calls (including compound shell commands like `cd . && git push`, verified blocked by `2.1.332`!) fail cleanly and appear in `result.permission_denials`, letting the model fall back to allowed tools (`Edit`). For defense-in-depth against `sh -c` / `python3` indirection, also prepend a tiny `restricted-bin/` `PATH` shim blocking `git push` and mutating `gh` subcommands (exit `126`).

#### Codex CLI (`0.172.0`+) — Clean-Context Read-Only Auditor

```bash
# Production default (OpenAI cloud / work Codex auth):
codex exec \
  --ephemeral \
  --sandbox read-only \
  -C "<worktree-dir>" \
  -o "<last-message-out-file>" \
  --json \
  "<prompt>"
```

- **Local MTPLX Dev Mode (zero-subscription testing):** Add `--ignore-user-config -m mtplx-inkling-2-mini-optimized-quality -c model_provider=mtplx -c 'model_providers.mtplx={name="MTPLX",base_url="http://127.0.0.1:8000/v1",env_key="MTPLX_API_KEY",wire_api="responses"}' -c 'web_search="disabled"' -c model_reasoning_effort=low` with `env -u OPENAI_API_KEY -u OPENAI_BASE_URL MTPLX_API_KEY=mtplx-local`.
- **OS-enforced Read-Only Sandbox:** Verified live — `--sandbox read-only` blocks file mutations (e.g., `touch HACKED.txt`) at the OS Seatbelt layer while still allowing shell inspection (`cat`, `git diff`, etc.).
- **Verified Codex CLI sharp corners:**
  1. **`-c 'web_search="disabled"'` is required on any non-OpenAI Responses endpoint (e.g. local MTPLX)**; without it, Codex sends OpenAI's hosted `web_search` tool and non-OpenAI endpoints reject with HTTP 400.
  2. **Avoid `--output-schema` on tool-using Codex turns on local/non-OpenAI models** (constrained decoding forces JSON on turn 1 with 0 tool calls). Read the final message from `-o <last-message-out-file>` (falling back to the last `item.type === "agent_message"`) and parse with `extractJson()` — works uniformly across both cloud OpenAI and local MTPLX.
  3. **Ignore benign `item.type === "error"` metadata warnings in `--json` JSONL:** Custom model IDs emit `"Model metadata for ... not found"` as an `item.completed` error item even when `EXIT=0`. Gate success on **exit code `0` and absence of `turn.failed`**, not absence of `item.type === "error"`.
  4. **Context size note:** Codex sends ~10k input tokens of built-in prompt/tool schema per turn.

### 3C. Verified `@earendil-works/pi-durable@1.7.0` Imports & Invariants

```ts
import { BACKGROUND_CONTEXT } from "@earendil-works/chord/context";
import { createModels } from "@earendil-works/pi-ai/models";
import {
  createRegistry,
  defineDoc,
  defineExtension,
  defineSignal,
  defineTask,
  Harness,
  type TaskId,
} from "@earendil-works/pi-durable";
import { openNodeSqliteStorage } from "@earendil-works/pi-durable/storage/sqlite/node";
import { bool, obj, opt, str } from "@earendil-works/pi-schema";
```

### Mandatory Spike-Verified Invariants (Do Not Violate)

1. **Explicit phase state machine — NOT Temporal replay:** `defineTask` resumes directly at its last committed `{ phase, ...checkpoint }`. Store the fingerprinted cache (`specHash`, `checksHash`, `headSha`, `upstreamSha`), `repoHeads`, `budgetsByRepo`, `frozenAuditSqlByRepo`, `inFlightLock`, and `signalSeq` in a session-scoped `defineDoc` (`FactoryStateDoc`, `checkpointWhen: () => false`).
2. **Exclusive OS lockfile on every writable command (and exact `inspect()` shape):** `pi-durable` has **no cross-process write lock** — two concurrent writable `Harness.open()` processes silently clobber SQLite with zero error! Acquire `epics/<id>/.factory.lock` via `fs.openSync(lockPath, "wx")` (reclaiming only if the stored PID fails `process.kill(pid, 0)`) before every writable open; open `factory status [<epic-id> | --all]` with `{ readOnly: true }` (no lock needed). *(Spike-verified sharp corner: `harness.inspect(ctx).tasks[i]` stores the phase checkpoint at **`taskRow.record.state.checkpoint`** and pending signals at `taskRow.record.state.signals`, NOT `taskRow.state.checkpoint`.)*
3. **One-shot monotonic signal keys:** Reusing a consumed signal key **permanently faults** the task. Always increment `st.signalSeq` and wait on `HumanWake.key(\`wake-${st.signalSeq}\`)`.
4. **Never throw uncaught out of a `defineTask` phase (and always advance checkpoint on `running`):** Any uncaught `throw` transitions the task to terminal `faulted` (zero auto-retry), AND committing `{ status: "running", checkpoint }` with an **unchanged checkpoint** permanently faults the task with `"returned without durable progress"` (even if `FactoryStateDoc` changed!). Always wrap external I/O in `try/catch` → `sleeping` (`blocked`), and when claiming pre-effect intent (`deterministicRunId` / `inFlightLock`), either advance the checkpoint (`{ phase: "runner_step", runId }`) or commit doc-only (`return undefined` inside `runtime.commit()`) and continue.
5. **Run-until-parked CLI loop (and explicit `terminalStatus`):** Enable scheduling with `harness.resume()`, wait until `harness.inspect(ctx)` reports zero `running`/`pending` tasks (`harness.wake()` has `active: false` when parked), then `await harness.close(ctx)` and exit cleanly. *(Spike-verified sharp corner: `harness.inspect(ctx).tasks` omits **all** terminal tasks — both `completed` and `faulted`! Never assume `tasks.length === 0` means success: always set an explicit `terminalStatus: "completed" | "aborted"` in `FactoryStateDoc` on completion and register `onReport` to catch `task_faulted` / `migration_failed`.)*
6. **In-flight Builder lock, zero-diff guardrail & manual takeover:** Commit `inFlightLock = { repo, stepKey, baseSha: HEAD }` right before launching Builder and clear it only after committing Builder's clean changes.
   - **Zero-diff Builder check:** If Builder exits `0` with empty `git status --porcelain`, do **NOT** advance to cached CI/Runner (which would spin identically); pass `git ls-files` + `priorAttempts` and park as `blocked:builder_noop` after 2 consecutive zero-diff turns.
   - On resume:
     - `inFlightLock` present → crashed mid-edit, mid-rebase/merge, or **after `git commit` before `Pi Durable` checkpoint** → run **`git rebase --abort || true; git merge --abort || true`** *first*, then `git reset --hard <baseSha> && git clean -fd` (verified: naive `git reset --hard` alone leaves `.git/.../rebase-merge` or `MERGE_HEAD` wedged!).
     - No lock + `HEAD` moved → intentional manual takeover → keep commit, skip Builder, jump straight to CI/Runner/Verifier/Auditor.
     - No lock + uncommitted dirty files → park as `blocked` (`uncommitted_manual_edits`) with a warning; **never auto-reset**.
7. **Subprocess & LLM hygiene:**
   - Spawn agent CLIs with **`detached: true`** and kill the entire process group via **`process.kill(-child.pid, "SIGTERM")`** (escalating to `SIGKILL` after 2s) on abort or wall-clock timeout — verified: plain `child.kill("SIGTERM")` leaks grandchild shell processes as orphans!
   - Strip `AWS_*` / compute credentials from Builder's `env`, prepend a tiny `restricted-bin/` `PATH` shim blocking forbidden `git push` / `gh` subcommands (defense-in-depth beyond `--disallowedTools`), and never grant `bash` or file-write tools to read-only roles (detect code edits via `git status`/`HEAD`, never by inspecting tool names).
   - Stream-parse JSONL stdout line-by-line (keeping final assistant message/result — avoid buffering raw token-delta noise), extract JSON robustly (prefer ` ```json ` fence, fallback to balanced `{...}` scan), and embed the explicit 3-line `ready` / `handoff` / `gaps` decision boundary verbatim in Auditor prompts so code bugs aren't misclassified as `gaps`.
   - If passing `--no-tools` to a CLI, always override its system prompt so it doesn't hallucinate raw tool-call tokens.
8. **Version migrations (exact `@earendil-works/pi-durable@1.7.0` signatures):** When bumping `version` on parked Epics, ship additive `migrate()` handlers:
   - `defineDoc`: `migrate(oldValue, fromVersion) => T` (runs lazily on read/snapshot).
   - `defineTask`: `migrate(input, checkpoint, fromVersion) => { input, checkpoint }` (runs lazily **at reservation when woken**, NOT at `Harness.open()`; missing `migrate()` fails safe as `{ kind: "blocked", reason: "migration_failed" }` without corrupting SQLite).

---

## 4. Target Directory Layout & Operator CLI

```text
~/source/workdesk/
├── package.json
├── epics/                     # Ephemeral per-Epic workspaces (gitignored: <epic-id>/state.sqlite, .factory.lock, worktrees/)
├── src/
│   ├── cli.ts                 # init | run | resume | signal | status [--all] | cleanup
│   ├── lockfile.ts            # Exclusive .factory.lock (O_EXCL + stale PID reclaim + non-blocking inspectLock)
│   ├── spec-lint.ts           # Deterministic Flow 1 -> Flow 2 Spec readiness linter (run in `factory init`)
│   ├── triage.ts              # Human teammate-comment triage boundary (accept | reject | scope_gap)
│   ├── notify.ts              # Lock-free multi-Epic status aggregator + deduped pause notifications (osascript/Slack)
│   ├── state.ts               # FactoryStateDoc (defineDoc), HumanWake / PlanDecision signals
│   ├── orchestrator.ts        # MultiRepoEpicTask (defineTask), DAG, work tiers & per-gate retry loop
│   ├── verifier.ts            # 100% deterministic template SQL runner + canaries.csv + idempotent_rerun + query_plan_guard
│   ├── audit-summary.ts       # Deterministic Markdown PR Verification & Audit Summary renderer (R1 vs R2 frozen SQL delta)
│   ├── json-extract.ts        # Robust JSON extraction from LLM stdout
│   └── adapters/
│       ├── types.ts           # AgentCliAdapter, RunnerAdapter, SqlExecutor, GitHubAdapter
│       ├── agent-claude.ts    # Headless `claude` (Builder / Planner)
│       ├── agent-codex.ts     # Headless `codex` (clean-context RO Auditor)
│       ├── agent-pi.ts        # Optional local `pi` adapter for offline/mock testing
│       ├── runner-mock.ts     # Local mock runner (for E2E tests)
│       ├── runner-work.ts     # Work compute adapter (Airflow / AWS Batch / etc.)
│       ├── sql-sqlite.ts      # Local read-only node:sqlite executor (for E2E tests)
│       ├── sql-work.ts        # Work read-only warehouse SQL executor
│       └── git-gh.ts          # Worktree setup (branch or pinned baseRef), branch sync, idempotent Draft PR / local-only mode, CI polling
└── test/
    └── e2e-mock-multirepo.ts  # Mandatory local 2-repo E2E verification suite
```

### CLI Commands

| Command | Lock / Mode | Behavior |
| :--- | :--- | :--- |
| `factory init <epic-id> --spec <spec.md> [--tier full\|code-only\|small-fix] [--canaries <canaries.csv>] --plan <plan.json>` | `.factory.lock` (RW) | Runs deterministic **Spec Readiness Lint** first (blocks malformed specs before spending LLM tokens), creates `epics/<epic-id>/`, copies spec/canaries/plan/checks, initializes git worktrees (`epic/<epic-id>/<repo>` from `baseRef ?? baseBranch`), creates `MultiRepoEpicTask` parked in `await_plan` (skipped on `small-fix`), prints next command, exits. |
| `factory run <epic-id>` | `.factory.lock` (RW) | Opens `state.sqlite`, runs `MultiRepoEpicTask` until parked (`sleeping`) or terminal, prints clear status + pause reason, fires deduped pause notification (`signalSeq > lastNotifiedSignalSeq` via macOS `osascript` / Slack webhook), exits. |
| `factory status [<epic-id> \| --all]` | **No lock (`readOnly: true`)** | Safe to run while other Epics hold `.factory.lock`. Single-Epic mode shows detailed DAG progress, `repoHeads`, per-gate budgets, fingerprints, and pause reason; `--all` (or no args) scans `epics/*/state.sqlite` read-only and prints a unified table (`ACTIVE(pid)` / `STALE(pid)` / `sleeping` + phase from `record.state.checkpoint` + exact next command). |
| `factory resume <epic-id>` | `.factory.lock` (RW) | Reclaims stale lock if prior process died. If task was interrupted mid-phase (`pending`), calls `harness.resume()` (triggering crash lock reset if needed). If `sleeping`, sends `HumanWake` (`action: "resume"`), re-checks dirty worktrees / new manual `HEAD`, and runs until parked or done. |
| `factory signal <epic-id> <approve-plan\|veto-plan\|review-triage\|reverify\|approve\|stop> [--file <triage.json>] [--note "..."]` | `.factory.lock` (RW) | Delivers the typed signal to the current monotonic signal key and runs until next park or completion. `review-triage` enforces `accept` \| `reject` \| `scope_gap` (stripping rejected comments before Builder sees the prompt and parking immediately as `gaps` on any `scope_gap`). |
| `factory cleanup <epic-id>` | `.factory.lock` (RW) | Runs `git worktree remove` + `git worktree prune` for each repo in the Epic and reminds the operator to tear down the shared dev warehouse namespace/prefix. |

---

## 5. Exact Data & Adapter Contracts

### A. `plan.json` (Repo DAG Manifest)

```json
{
  "epicId": "epic-20261128-123",
  "tier": "full",
  "prMode": "draft-pr",
  "devNamespace": "dev_epic_123",
  "referenceSlice": { "start": "2026-11-20", "end": "2026-11-20" },
  "mergeOrder": ["repo-a", "repo-b"],
  "repoDag": [
    {
      "repo": "repo-a",
      "localRepoPath": "/path/to/local/repo-a",
      "baseBranch": "main",
      "dependsOn": [],
      "ciMode": "github-or-local",
      "localCiCmd": ["pytest"],
      "runnerConfig": { "job": "transform_job" },
      "checksPath": "checks/repo-a.yaml",
      "sqlPaths": ["sql/", "models/", "dags/"]
    },
    {
      "repo": "repo-b",
      "localRepoPath": "/path/to/local/repo-b",
      "baseBranch": "main",
      "dependsOn": ["repo-a"],
      "ciMode": "github-or-local",
      "localCiCmd": ["pytest"],
      "runnerConfig": { "job": "daily_metrics_dag" },
      "checksPath": "checks/repo-b.yaml",
      "sqlPaths": ["sql/", "models/", "dags/"]
    }
  ]
}
```

- **Optional shadow / quiet fields:**
  - `prMode`: `"draft-pr"` *(default)* or `"local-only"`. In `"local-only"` mode, `adapters/git-gh.ts` skips `git push`, `gh pr create`, and remote branch sync, runs `localCiCmd` for CI, and writes Auditor output (`audit_r1.json` / `audit_r2.json`) + `audit-summary.ts` strictly locally (zero GitHub/Slack bot noise).
  - `repoDag[].baseRef` *(optional commit SHA or tag)*: Overrides `baseBranch` when creating the worktree (`git worktree add -b epic/<id>/<repo> <dir> <baseRef ?? baseBranch>`). Whenever `baseRef` is set, pre-publish sync/rebase against `origin/<baseBranch>` is skipped automatically and Auditor diffs anchor to `<baseRef>..HEAD`.

### B. `checks/<repo>.yaml` (Deterministic Verifier Templates — Zero LLM SQL)

```yaml
repo: repo-b
table: "{{dev_schema}}.daily_metrics"

pre_checks: # failure -> blocked (0 retries burned)
  - type: row_count_gt_zero
    table: "{{dev_schema}}.clean_events"
    where: "event_date BETWEEN '{{slice_start}}' AND '{{slice_end}}'"

contract_checks: # failure -> handoff (malformed config -> blocked: verifier_check_error)
  - type: schema_contract
    columns:
      org_id: string
      metric_date: date
      event_count: bigint
  - type: unique_grain
    keys: [org_id, metric_date]      # auto-generates dupe count + LIMIT 10 sample
  - type: not_null
    columns: [org_id, metric_date, event_count]
  - type: min_value
    column: event_count
    min: 0
  - type: row_count_range            # optional volume guardrail
    min: 1
    max: 1000000
  - type: canary_lookup              # optional deterministic lookup against canaries.csv
    csv_path: "canaries.csv"
    key_cols: [org_id, metric_date]
    expected_col: expected_event_count
    actual_col: event_count
  - type: idempotent_rerun           # optional: runs dev slice 2x and asserts identical rowCount/grain/checksum
    keys: [org_id, metric_date]
    slice_where: "metric_date BETWEEN '{{slice_start}}' AND '{{slice_end}}'"
  - type: query_plan_guard           # optional: records EXPLAIN plan + detects full scans / O(N^2) joins
    sql: "SELECT ... FROM {{dev_schema}}.daily_metrics WHERE metric_date = '{{slice_start}}'"
    fail_on_full_scan: false         # true -> handoff; false -> warning in data_evidence.json
    max_full_table_scans: 0
```

### C. `triage/<repo>_r<N>.json` (Human Teammate-Comment Triage Contract)

Delivered via `factory signal <epic-id> review-triage --file triage/<repo>_r<N>.json`:
- Any `scope_gap` item immediately parks the Epic as `gaps` (0 retries burned, Builder is **not** invoked).
- All `reject` items are stripped before Builder's prompt is constructed.
- Only `accept` items reach Builder, wrapped in `<untrusted_pr_comment>` delimiters under the `restricted-bin/` `PATH` shim + fresh mini-cap (CI: 2, Dev: 2).

```json
{
  "repo": "repo-a",
  "round": 1,
  "comments": [
    {
      "id": "c-101",
      "author": "teammate-bob",
      "file": "sql/clean_events.sql",
      "line": 14,
      "body": "Use 'unassigned' instead of 'unknown' for null category.",
      "decision": "accept",
      "humanNote": "Update COALESCE fallback to 'unassigned' and adjust unit test."
    },
    {
      "id": "c-102",
      "author": "teammate-carol",
      "file": "sql/clean_events.sql",
      "body": "Optional style nit: rename file to etl_v2.sql.",
      "decision": "reject"
    }
  ]
}
```

### D. Pluggable Adapter Interfaces (`src/adapters/types.ts`)

```ts
export type StepOutcome = {
  outcome: "ready" | "handoff" | "gaps" | "blocked";
  reason: string;
  feedback: string;
  artifactPath?: string;
};

export interface AgentCliAdapter {
  readonly name: "claude" | "codex" | "pi";
  run(opts: {
    role: "planner" | "builder" | "auditor";
    cwd: string;
    prompt: string;
    systemPromptOverride?: string;
    readOnly: boolean;
    stripEnvPrefixes?: string[]; // default ["AWS_", "AIRFLOW_", "SNOWFLAKE_", "GOOGLE_APPLICATION_CREDENTIALS"] for Builder
    timeoutMs: number;
    signal: AbortSignal;
  }): Promise<{ code: number; text: string; stderr: string; elapsedMs: number }>;
}

export interface RunnerAdapter {
  /** Must use deterministicRunId to check/poll an existing job before submitting a new one. */
  runOrPoll(opts: {
    repo: string;
    gitRef: string;
    devNamespace: string;
    referenceSlice: { start: string; end: string };
    deterministicRunId: string;
    runnerConfig: Record<string, unknown>;
    signal: AbortSignal;
  }): Promise<StepOutcome & { externalRunId: string }>;
}

export interface SqlExecutor {
  /** MUST execute on a strictly read-only connection/role (no DDL/DML allowed). */
  queryReadOnly(sql: string, opts?: { maxRows?: number; timeoutMs?: number }): Promise<Record<string, unknown>[]>;
  /** Optional EXPLAIN / query-plan guard hook (logs plan lines, full scans, automatic temp indexes, or bytes scanned). */
  explain?(sql: string): Promise<{ planLines: string[]; fullTableScans: string[]; hasCartesianOrNestedFullScan: boolean; bytesScannedEstimate?: number }>;
}
```

---

## 6. Setup Sequence & Verification Plan

### Setup Step 1A — Core Durable Loop + Local Mock 2-Repo E2E (Build & Pass First)
Build `lockfile.ts`, `state.ts`, `orchestrator.ts`, `verifier.ts`, `json-extract.ts`, `agent-claude.ts`, `agent-codex.ts`, `runner-mock.ts`, and `sql-sqlite.ts`, then prove **all 7 core behaviors** in an automated local E2E test (`node test/e2e-mock-multirepo.ts`) using two temp git repos (`repo-a → repo-b`) and a local SQLite mock warehouse:

1. **Mid-step crash recovery (incl. `SIGKILL` post-commit):** Crash Builder (`SIGKILL` / `exit 137`) mid-edit or after `git commit` before `Pi Durable` clears `inFlightLock` → resume runs `git rebase/merge --abort`, `git reset --hard <baseSha> && git clean -fd`, and retries cleanly.
2. **Uncommitted human edit guardrail:** Dirty a file while parked (no lock) → resume refuses to auto-reset and parks cleanly (`uncommitted_manual_edits`).
3. **Manual takeover escape hatch:** Commit the manual edit → resume skips Builder and runs CI/Runner/Verifier/Auditor on the new `HEAD`.
4. **Per-hop deterministic contract catch (`repo-a`):** Seed duplicate `event_id` bug → Verifier catches `unique_grain` with `LIMIT 10` sample → `claude` Builder fixes → Verifier green → `codex` Auditor R1 green.
5. **Frozen-SQL Auditor 2-round loop & RO tamper guard (`repo-b`):** Seed a behavioral bug dropping canary `org_789` → `codex` Auditor R1 freezes RO SQL (`active_orgs` / canary mismatch) → emits `handoff` → `claude` Builder fixes → CI + Runner + Verifier re-run → `codex` Auditor R2 **re-runs frozen R1 SQL verbatim** → emits `ready`; also assert RO SQLite rejects `DROP`/`INSERT` and an unresolved R2 parks cleanly as `blocked:auditor_r2_unresolved` (never R3).
6. **Downstream invalidation on upstream edit:** Commit an edit on `repo-a` → `repo-b` CI is a **`CACHE HIT`**, while `repo-b` Runner + Verifier + Auditor are **`CACHE MISS`** (invalidated via `upstreamSha`) and re-verify cleanly.
7. **Lockfile & read-only status:** Second concurrent writable invocation fails cleanly (`LOCKED`), while concurrent `factory status` (`readOnly: true`, reading `record.state.checkpoint`) succeeds.

### Setup Step 1B — Day-2 Hardening & Chaos Suite (Build & Pass Before Work Adapters)
Only after Step 1A passes 7/7, add `spec-lint.ts`, `triage.ts`, `notify.ts`, `audit-summary.ts`, work tiers, and `idempotent_rerun` / `query_plan_guard`, and prove **all 6 hardening & chaos behaviors**:

8. **Spec Readiness Lint + 2a RO Planner (`claude --restricted --json-schema`):** `spec-lint` catches missing Non-Goals/grain/slice/canary header mismatches before LLM calls; RO Planner emits allowlisted check templates (`ready` → `await_plan`), handles `veto-plan`, parks `gaps` on ambiguous specs (0 retries), and catches CLI outages as `blocked` (never `faulted`).
9. **Verifier DE checks (`idempotent_rerun` + `query_plan_guard`) + `audit-summary.ts`:** Non-idempotent append bug caught on double-run & fixed by `claude`; `EXPLAIN` catches unindexed scans / O(N²) joins; `audit-summary.ts` renders R1 vs. R2 frozen-SQL parity Markdown.
10. **Teammate triage (`triage.json`) + `restricted-bin/` shim:** `scope_gap` parks immediately as `gaps` (0 Builder calls); `reject` comments stripped before Builder prompt; prompt-injected `gh pr comment|review|merge` & `git push` blocked with exit `126`; accepted upstream fixes re-verify downstream via `upstreamSha`.
11. **Multi-Epic `status --all` + deduped pause notifications:** Lock-free `{ readOnly: true }` scan across concurrent active/parked/stale-lock Epics + pause notifications deduped on `signalSeq > lastNotifiedSignalSeq`.
12. **Work tiers (`full` | `code-only` | `small-fix`):** `code-only` skips Runner/Verifier/Auditor RO SQL; `small-fix` also skips `await_plan` while preserving CI + `codex` Auditor verification.
13. **Budget caps, `SIGKILL` Runner idempotency, branch sync & `v1 → v2` migration:** Regression bounce after Auditor R1 burns CI retry (not Auditor R2) and hard caps (`CI: 3`, `Dev: 3`, `Global: 8`) park cleanly; `SIGKILL` mid-Runner polls existing `deterministicRunId` (`submitCalls === 1`); branch sync rebases/resolves conflicts with `codex` preservation audit; additive `migrate()` wakes parked v1 Epics cleanly (missing `migrate()` fails safe as `blocked: migration_failed`).

### Setup Step 2 — Wire Work Adapters
Only after Setup Steps 1A (7/7) and 1B (6/6) pass:
- Implement `adapters/sql-work.ts` (read-only warehouse role/CLI) and test against 1 known dev table.
- Implement `adapters/runner-work.ts` (pre-generated deterministic `run_id` / tag + poll-before-submit) and test on a 1-day slice in an isolated dev schema.
- Implement `adapters/git-gh.ts` (idempotent Draft PR push on `epic/<id>/<repo>`, `gh pr checks`, restricted `gh` commands — no merges/direct teammate replies without human sign-off), hardened for both live Epics and Step 3 shadow replays:
  - **Pinned `baseRef` support:** Create worktrees from `baseRef ?? baseBranch` (`git worktree add -b epic/<id>/<repo> <dir> <ref>`) so historical commit SHAs/tags work without creating temporary branches on repos; when `baseRef` is pinned, automatically skip pre-publish rebase/sync against `origin/<baseBranch>` and anchor Auditor diffs to `<baseRef>..HEAD` (never `origin/main...HEAD`).
  - **Quiet `prMode: "local-only"` mode (zero GitHub footprint):** Skip `git push`, `gh pr create`, and remote branch sync, run `localCiCmd` for CI, and keep Auditor output + `audit-summary.ts` strictly local (`audit_r1.json` / `audit_r2.json`) so shadow runs never trigger noisy org GitHub/Slack bots. Keep branch push decoupled from PR creation in case `runner-work.ts` needs a pushed remote branch without opening a PR.

### Setup Step 3 — Shadow Benchmark (Zero-Risk Calibration)
Before running live on an active Epic, run 1 past multi-repo Epic using a disposable `epicId` / `devNamespace`, pinned pre-Epic `baseRef` SHAs per repo, and `prMode: "local-only"` (zero GitHub/teammate noise) — where real bugs & teammate comments are already known — to calibrate `claude` Builder + `codex` Auditor signal-to-noise, diff/check fidelity, and token/time budgets. Optionally replay 1–2 historical teammate comments via `review-triage`, then tear down shadow worktrees and the dev schema via `factory cleanup`.

---

**Related:** [README](./README.md) · [Agent Harness & Stack](./02_agent_harness_stack.md) · [Mechanics Reference](./03_software_factory_mechanics.md) · [Spec Contract](./contracts/spec_contract.md) · [Step Outcomes](./contracts/step_outcomes.md) · [Outstanding Issues](./OUTSTANDING_ISSUES.md)
