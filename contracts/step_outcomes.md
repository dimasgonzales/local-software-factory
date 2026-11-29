# Step Outcomes & Classification (`Pi Durable`)

Closed transition protocol for all **Flow 2** steps. Separating **domain failures** (`handoff`) from **environment/external pauses** (`blocked`) and **Spec/assumption mismatches** (`gaps`) prevents `Pi Durable` from burning retry budget or waking **Builder** on expired creds, infra flakes, or broken check configs.

---

## The Four Outcomes

| Outcome | Meaning | Retry Budget | Engine Action |
| :--- | :--- | :--- | :--- |
| **`ready`** | Step succeeded and passed its gate. | N/A | Persist fingerprinted checkpoint and advance to next stage. |
| **`handoff`** | Step ran cleanly; **the code/data failed a check**. | **Burns 1 attempt on that gate + 1 global turn** | Append feedback to `priorAttempts` and route back to **Builder** (pause as `blocked` if gate or global cap hit). |
| **`gaps`** | Missing requirements, **upstream contract gap**, or **Spec/Flow 1 assumption doesn't hold**. | **0 retries burned** | Park (`status: "sleeping"` on a new monotonic `defineSignal` key) and route to human / **Flow 1** to update `spec.md` or `plan.md`; signal wakes task directly into re-evaluation against the fingerprinted `defineDoc` cache. |
| **`blocked`** | Step **couldn't run** or is waiting on an external actor. | **0 retries burned** | Catch inside phase (never throw — uncaught throws permanently `fault` tasks), park (`status: "sleeping"` on a new signal key), alert human; signal wakes the exact paused phase. |

---

## Per-Step Classification Matrix

| Step | `handoff` (Route to Builder) | `blocked` (Pause, 0 Retries) | `gaps` (Route to Spec / Human) |
| :--- | :--- | :--- | :--- |
| **Planner (2a)** *(RO Spec → DAG + Checks)* | *(N/A — human plan veto loops back to Planner via `veto-plan` signal)* | `claude` CLI outage/timeout, invalid `--json-schema` output, or Jira MCP error *(never throw — park cleanly)* | Missing/TBD grain, contradictory requirements, missing lineage/slice, or spec-lint failure *(resumes cleanly via `specHash` once `spec.md` is fixed)* |
| **Builder** | *(N/A — produces commit)* | LLM `429`/outage, `gh` rate limit, git/network error, or uncommitted manual edits found on resume | Conflicting/missing requirements in `spec.md` / `plan.md`, upstream repo contract gap, or Builder proves code is right against real data while Spec expectation fails |
| **Branch Sync** *(vs. `main`)* | Merge/rebase conflict in PR code (route to Builder to resolve + re-verify) | Git/network error, complex logic/SQL conflict needing human check, or post-approval sync risking approval dismissal | Upstream `main` change invalidates Spec assumptions |
| **CI Checks** | Lint, typecheck, or unit test failure on PR diff | GitHub runner outage, registry `503`, unrelated flaky test | — |
| **Runner** *(Dev Smoke)* | Python/SQL exception or transform bug in PR code | Expired AWS/SSO/VPN creds, Spot preemption, cluster timeout, cost cap hit *(resume polls existing pre-generated `run_id`)* | — |
| **Verifier** *(Deterministic Contracts)* | Schema mismatch, duplicate grain, null violation, numeric/volume bound failure, `canaries.csv` mismatch, `idempotent_rerun` drift, or strict `query_plan_guard` full-scan/O(N²) failure | Warehouse timeout, upstream dev input table stale/empty, or `verifier_check_error` *(malformed `checks/<repo>.yaml` / SQL template error — fix config, never route to Builder)* | Explicit contract deviation flagged for human review |
| **Auditor** *(PR Review + RO Data Audit)* | `blocking:` correctness, AC, or behavioral/volume/canary discrepancy vs. `spec.md` *(R1 RO SQL frozen & re-run verbatim in R2)* | `codex` API/MCP/warehouse outage, `gh` rate limit, or Round 2 still has unresolved `blocking:` findings | Spec ambiguity, out-of-scope requirement, or Flow 1 baseline/assumption contradicted by real data |
| **Teammate Review** *(Human-owned Draft → Ready & Triage)* | Human-triaged `accept` comments in `triage.json` *(all `reject` items stripped before Builder prompt; re-runs CI + Runner/Verifier, plus downstream repos' Runner + Verifier via `upstreamSha` if upstream SQL/logic changed)* | Waiting for human Draft → Ready publish, teammate review/approval, or human triage signal | Any teammate comment triaged as `scope_gap` *(immediately parks as `gaps`, 0 retries burned, Builder not invoked)* |
| **Prod Validation (2c)** *(Human-owned Merge & Confirm in v1)* | *(N/A — prod regressions route to human rollback / new fix PR in v1)* | Waiting for human Merge (in `mergeOrder`), prod DAG run, or human prod impact confirmation | Measured prod impact contradicts Spec **Expected Prod Impact** — open follow-up Flow 1 investigation |

---

## Per-Gate Retry Budgets (Per Repo)

Each repo in `plan.repoDag` gets independent per-gate `handoff` caps under a single per-repo global ceiling so cheap lint/test stumbles never starve Dev Validation or Auditor Round 2:

| Gate | Cap (`handoff` retries) | Notes |
| :--- | :--- | :--- |
| **CI Checks** | **3** | Fast & cheap; isolated from downstream caps. |
| **Dev Validation** *(Runner + Verifier)* | **3** | Grouped under one cap because both consume dev compute / share the cloud cost guardrail. |
| **Auditor** | **2 rounds** | Round 1 surfaces findings → Builder fixes → Round 2 re-runs frozen R1 SQL & verifies resolution. Still failing in Round 2 → pause as `blocked`. |
| **Global Ceiling (per repo)** | **8 Builder turns** | Hard safety ceiling across all gates so regression bouncing can never spin forever. |
| **Teammate Review Cycle** | **Fresh mini-cap (CI: 2, Dev Validation: 2)** | Each teammate feedback signal resets per-repo gate budgets to a fresh mini-cap in `FactoryStateDoc` so earlier Draft retries don't block fixing teammate comments. |

- **Regression-bouncing rule:** After *any* Builder fix (including an Auditor Round 1 fix), always re-run cheaper gates first (CI, then Runner + Verifier if SQL/pipeline code changed). If that fix introduces a lint/CI error, fixing it burns a **CI** retry and a global turn — Auditor Round 2 only runs once CI + Dev Validation are green again.

---

## Minimal Step Result Envelope

Every step wrapper returns a structured result before `Pi Durable` checkpoints (always include the explicit `ready` / `handoff` / `gaps` decision boundary verbatim in LLM step prompts—local/smaller models otherwise confuse `"gaps"` in code with Spec `"gaps"` and pause instead of routing `handoff` to Builder):

```json
{
  "outcome": "ready | handoff | gaps | blocked",
  "reason": "short_machine_readable_code",
  "feedback": "concise human/agent-readable summary or log excerpt",
  "artifactPath": "optional/path/to/artifact.json"
}
```

---

**Related:** [Work Workflows](../01_work_workflows.md) · [Mechanics Reference](../03_software_factory_mechanics.md) · [Spec Contract](./spec_contract.md)
