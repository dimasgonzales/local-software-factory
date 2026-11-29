# Outstanding Issues & Open Opportunities

Remaining architectural gaps, operational open items, and high-leverage opportunities surfaced after pre-mortem, red-team, and cross-doc review.

---

## P0 — Core Architecture Gaps (All Resolved + Spike-Verified)

*All 5 P0 architectural gaps and the `@earendil-works/pi-durable@1.7.0` spike verification are complete and folded into the docs (archived below). Proceed to v1 implementation or P1 operational items.*

---

## P1 — Operational & Lifecycle Gaps (Day-2 Realities)

*3 of the 4 P1 operational gaps were live-validated locally against `@earendil-works/pi-durable@1.7.0`, `claude` (`2.1.332`), `codex` (`0.172.0`), and local SQLite/git sandboxes and folded into the docs (archived below). Only work-infra-dependent dev data sourcing remains P1.*

- [ ] **Dev data sourcing strategy**
  - Verifier marks stale/empty upstream dev inputs as `blocked`, and [BUILD_V1.md](./BUILD_V1.md) Step 0 asks how the shared per-Epic dev namespace is passed to Runner, but there is still no defined upstream dev-data sourcing strategy (read-only prod → dev sandbox vs. zero-copy clones vs. fixture seeding). *(Must be decided against real work warehouse capabilities; automated dev namespace/S3 GC is tracked under P2.)*

---

## P2 — High-Leverage Opportunities (v1.5 / Polish)

- [ ] **Flow 2c prod validation waits & rollback automation** *(deferred to v1.5+ in [BUILD_V1.md](./BUILD_V1.md))*
  - Automated `Pi Durable` waits across nightly prod DAG runs or backfills, ordered cross-repo deploy waits, and rollback / failure outcomes if prod regresses.

- [ ] **Automated shared dev namespace teardown (GC)** *(deferred to v1.5+ in [BUILD_V1.md](./BUILD_V1.md))*
  - v1 `factory cleanup <epic-id>` runs `git worktree remove / prune` and logs an operator reminder; add TTL or automated Epic-close teardown for **shared per-Epic dev warehouse schemas, S3 prefixes, and ad-hoc release tags**.

- [ ] **Automatic Jira child issue creation & status sync** *(deferred to v1.5+ in [BUILD_V1.md](./BUILD_V1.md))*
  - v1 keeps 2a local (`plan.json` + `checks/<repo>.yaml`) with manual Jira sync; evaluate automating child issue creation, status transitions (`In Progress` → `In Review` → `Done`), and mid-Epic `gaps` scope sync.

- [ ] **Local-only Auditor drafts vs. GitHub Draft PR comment noise** *(renderer validated; 1-line config choice in [BUILD_V1.md](./BUILD_V1.md) Step 0 Q3)*
  - Deterministic Markdown **Verification & Audit Summary** renderer (`audit-summary.ts`, with R1 vs. R2 frozen-SQL parity table) is built and tested locally. Only remaining step is choosing the default mode during Setup Step 0 Q3 (local `audit_r1.json` / `audit_r2.json` + single PR summary on publish vs. batched Draft PR comments).

- [ ] **Parallel Builders for independent repos** *(deferred to v1.5+ in [BUILD_V1.md](./BUILD_V1.md))*
  - v1 runs `plan.repoDag` sequentially (dependency-first / quickest-to-validate-first). Once the sequential multi-repo loop is battle-tested, parallelize independent (sibling) repos by topological level without changing the DAG data model.

- [ ] **Factory telemetry & compounding learning loop** *(deferred to v1.5+ in [BUILD_V1.md](./BUILD_V1.md))*
  - Roll up lightweight metrics from per-Epic `state.sqlite` files into a shared SQLite table (gate pass rates, `blocked` causes, Auditor false-positive rate, and escapes caught by Teammates or 2c Prod) and convert recurring review feedback into reusable repo rules / Verifier templates.

---

<details>
<summary>Already resolved / ruled out (archived for context)</summary>

- **Teammate comment triage UX & prompt-injection defense:** Resolved & live-verified locally — human triages PR comments in `triage.json` (`accept` | `reject` | `scope_gap`) delivered via `factory signal <epic-id> review-triage --file <path>`: any `scope_gap` immediately parks as `gaps` (0 Builder calls), all `reject` comments are stripped before Builder's prompt, and `accept` items run under the fresh mini-cap (CI: 2, Dev: 2) wrapped in `<untrusted_pr_comment>` delimiters backed by `restricted-bin/` (exit `126` on `git push` and mutating `gh pr comment|review|merge|ready`) with automatic downstream `upstreamSha` re-verification ([BUILD_V1.md](./BUILD_V1.md), [step_outcomes.md](./contracts/step_outcomes.md), [03_software_factory_mechanics.md](./03_software_factory_mechanics.md)).
- **Multi-Epic operator UX (`factory status --all`) & deduped pause notifications:** Resolved & live-verified locally across 4 concurrent Epics (active lock holder, `blocked`, `gaps`, stale PID) — `factory status --all` scans `epics/*/state.sqlite` with `{ readOnly: true }` (zero `.factory.lock` contention), reads checkpoints from `taskRow.record.state.checkpoint` (verified `@earendil-works/pi-durable@1.7.0` inspect shape), flags `ACTIVE(pid)` vs. `STALE(pid)` with exact next commands, and dispatches deduped pause notifications (`signalSeq > lastNotifiedSignalSeq`) via macOS `osascript` / Slack webhook ([BUILD_V1.md](./BUILD_V1.md), [03_software_factory_mechanics.md](./03_software_factory_mechanics.md)).
- **2a Planner & 2c Prod Validation in `step_outcomes.md` (+ Draft → Ready ownership):** Resolved & live-verified locally — live RO 2a Planner (`claude --restricted --tools "Read,Glob,Grep" --json-schema`) validated across `ready` → `await_plan`, human `veto-plan`, ambiguous spec → `gaps` (0 retries, `specHash` recovery), and CLI outage → `blocked` (never `faulted`); both **Planner (2a)** and **Prod Validation (2c)** plus human-owned Draft → Ready & Merge added to [step_outcomes.md](./contracts/step_outcomes.md) ([BUILD_V1.md](./BUILD_V1.md)).
- **Two cheap DE checks for Verifier (`idempotent_rerun` + `query_plan_guard`):** Resolved & live-verified locally — `idempotent_rerun` executes the bounded dev slice twice and compares `(rowCount, distinctGrainCount, checksum)` (proven catching a non-idempotent append bug and verifying `claude` Builder's fix); `query_plan_guard` via `SqlExecutor.explain()` records `EXPLAIN` plans in `data_evidence.json` and detects full table scans, SQLite automatic temp indexes, and O(N²) nested/Cartesian scans ([BUILD_V1.md](./BUILD_V1.md), [spec_contract.md](./contracts/spec_contract.md), [03_software_factory_mechanics.md](./03_software_factory_mechanics.md)).
- **Flow 1 → Flow 2 Spec readiness lint:** Resolved & live-verified locally — deterministic linter run in `factory init` before launching Planner checks required headings, non-placeholder Non-Goals, Data Contracts output table grains/columns, `YYYY-MM-DD` Reference Dev Slice + Flow 1 baselines, Merge Order, and `canaries.csv` header cross-checks (relaxed for `code-only` / `small-fix` tiers) ([BUILD_V1.md](./BUILD_V1.md), [spec_contract.md](./contracts/spec_contract.md)).
- **Work tiers / fast paths (`full` | `code-only` | `small-fix`):** Resolved & live-verified locally with `claude` Builder + `codex` Auditor — `plan.json` `tier` profile cleanly skips Runner/Verifier/Auditor RO SQL on `code-only`, and also skips `await_plan` (with 1-round Auditor) on `small-fix` while preserving CI + `Pi Durable` caching ([BUILD_V1.md](./BUILD_V1.md)).
- **Builder `gh` / `git` token blast radius & autonomous PR replies/merges:** Resolved & spike-verified in [BUILD_V1.md](./BUILD_V1.md) — Builder runs with `--permission-mode dontAsk --permission-prompts none`, `--disallowedTools "Bash(aws *),Bash(git push*)"`, stripped cloud/compute env vars (`stripEnvPrefixes`), and a defense-in-depth `restricted-bin/` `PATH` shim blocking forbidden `git push` / `gh` subcommands; `adapters/git-gh.ts` restricts pushes to `epic/<id>/<repo>` Draft PRs with no merges or direct teammate replies without human sign-off ([BUILD_V1.md](./BUILD_V1.md), [03_software_factory_mechanics.md](./03_software_factory_mechanics.md)).
- **v1 scope cuts for Jira sync, Flow 2c automation & dev namespace GC:** Decided — v1 keeps 2a local (`plan.json` + `checks/<repo>.yaml`, manual Jira sync), keeps merges human-signed-off, and prints a dev namespace teardown reminder on `factory cleanup`; automated Jira sync, Flow 2c multi-day prod waits/rollbacks, and automated dev warehouse/S3 GC are deferred to P2 (v1.5+) ([BUILD_V1.md](./BUILD_V1.md)).
- **Shadow-benchmark on 1–2 past Epics before live use:** Promoted from P2 into the v1 rollout plan as mandatory **Setup Step 3 — Shadow Benchmark (Zero-Risk Calibration)** before running live on an active Epic ([BUILD_V1.md](./BUILD_V1.md)).
- **`@earendil-works/pi-durable@1.7.0` spike & runtime guardrails:** Resolved & live-verified (both native `Harness` + `pi-ai` and `defineTask` wrapping local `/opt/homebrew/bin/pi`) — `Pi Durable` is an explicit phase state machine (`defineTask`) + atomic JSON documents (`defineDoc`) + one-shot signals (`defineSignal`) on Node's built-in `node:sqlite`, not Temporal-style replay-from-line-1. Tasks park with zero idle process (`Wake: { active: false }`) and resume directly at their last committed phase. Spike-verified sharp corners folded into guardrails: (1) exclusive OS lockfile (`.factory.lock`) required because concurrent SQLite writers silently clobber; (2) monotonic one-shot signal keys (reuse faults the task); (3) `try/catch` inside phases (uncaught throws permanently fault); (4) narrow per-role `--tools` + read-only DB handle for Auditor + `git status`/`HEAD` edit detection + subprocess wall-clock timeouts & `--thinking` caps for local reasoning models; (5) exact version pinning + additive `migrate()` handlers ([02_agent_harness_stack.md](./02_agent_harness_stack.md), [03_software_factory_mechanics.md](./03_software_factory_mechanics.md), [step_outcomes.md](./contracts/step_outcomes.md)).
- **Multi-repo 2b orchestration (v1 scope vs. single-repo mechanics):** Resolved — v1 executes `plan.repoDag` sequentially (dependency-first / fastest-to-validate-first) with per-hop isolation & contract verification before testing downstream integration; all repos finish through Auditor as Draft PRs then publish together; upstream teammate SQL/pipeline edits automatically re-run downstream Runner + Verifier via `upstreamSha`. Parallel Builders for independent repos parked under P2 ([01_work_workflows.md](./01_work_workflows.md), [02_agent_harness_stack.md](./02_agent_harness_stack.md), [03_software_factory_mechanics.md](./03_software_factory_mechanics.md)).
- **Checkpoint invalidation on `gaps` / re-planning & manual takeover ("escape hatch"):** Resolved — store input-fingerprinted step cache (`specHash`, `checksHash`, `headSha`, `upstreamSha`) in `FactoryStateDoc` (`defineDoc`) and wake paused tasks via monotonic one-shot `defineSignal` keys on human interventions (`gaps` spec edit, plan veto, manual git commit in `worktrees/<repo>/`, teammate review) so unchanged steps stay cached and changed ones re-run cleanly without mutating SQLite or needing replay epochs ([03_software_factory_mechanics.md](./03_software_factory_mechanics.md)).
- **Dirty worktree recovery on mid-step crashes:** Resolved — Builder wrapper records an in-flight lock `{ stepKey, baseSha }` cleared only after clean commit + checkpoint; on resume, auto `git reset --hard <baseSha> && git clean -fd` runs *only* when an in-flight lock exists, never wiping manual commits (uncommitted human edits pause with a warning) ([03_software_factory_mechanics.md](./03_software_factory_mechanics.md), [step_outcomes.md](./contracts/step_outcomes.md)).
- **Separate per-gate retry budgets:** Resolved — per-repo caps of **CI: 3**, **Dev Validation (Runner+Verifier): 3**, **Auditor: 2 rounds** under an **8-turn global ceiling**; any Builder fix always re-runs cheaper gates first without burning downstream gate budget; each teammate feedback cycle starts a fresh mini-cap (CI: 2, Dev Validation: 2) ([03_software_factory_mechanics.md](./03_software_factory_mechanics.md), [step_outcomes.md](./contracts/step_outcomes.md)).
- **Verifier SQL compilation & Flow 1 reproducibility:** Resolved — **Verifier** is a 100% deterministic template runner (zero LLM) for `spec.md` Data Contracts (`checks/<repo>.yaml` + optional `canaries.csv`, no blind custom SQL in 2a); `spec.md` includes Flow 1 **Baseline & Canary Evidence** (reference dev slice, headline numbers, canary IDs); **Auditor** checks behavioral/volume/canary alignment live via RO SQL in Round 1, logs exact executed SQL + numbers, and **freezes Round 1 SQL to re-run verbatim in Round 2** ([spec_contract.md](./contracts/spec_contract.md), [02_agent_harness_stack.md](./02_agent_harness_stack.md), [step_outcomes.md](./contracts/step_outcomes.md)).
- **Duplicate cloud jobs on crash / laptop sleep:** Resolved — Runner pre-generates a deterministic external `run_id` / job tag before submitting and follows up on that existing run on resume/retry ([02_agent_harness_stack.md](./02_agent_harness_stack.md), [03_software_factory_mechanics.md](./03_software_factory_mechanics.md)).
- **Automated branch sync with `main` & conflict handling:** Resolved — sync before Draft → Ready (rebase while Draft, merge commit after publish), diff-check upstream SQL/DAG paths to trigger re-verify, and audit/verify non-trivial conflict resolutions ([02_agent_harness_stack.md](./02_agent_harness_stack.md), [step_outcomes.md](./contracts/step_outcomes.md)).
- **PII / raw sample rows in `data_evidence.json`:** Ruled out for current domain (no PII) — turned into an explicit pattern of logging bounded offending-row samples (`LIMIT 10`, capped for context hygiene) on Verifier failures ([spec_contract.md](./contracts/spec_contract.md), [02_agent_harness_stack.md](./02_agent_harness_stack.md)).
- **Cross-doc & diagram terminology drift:** Resolved — standardized shared per-Epic dev namespace, `spec.md` contracts + Flow 1 baselines/canaries, teammate edit downstream re-verification, `gaps` vs. `blocked`, and updated/re-rendered all three diagrams.

</details>

---

**Related:** [README](./README.md) · [Work Workflows](./01_work_workflows.md) · [Agent Harness & Stack](./02_agent_harness_stack.md) · [Mechanics Reference](./03_software_factory_mechanics.md) · [Build Guide (v1)](./BUILD_V1.md)
