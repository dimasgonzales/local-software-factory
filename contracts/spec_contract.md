# Spec Handoff Contract (`spec.md`)

Structured template for the **Flow 1 → Flow 2** handoff. Loaded by **Planner** (to decompose the repo DAG and emit per-repo deterministic contract checks), **Verifier** (to execute deterministic Data Contract checks), and **Auditor** (to compare live dev output against Flow 1's empirical baselines, canaries, and behavioral expectations).

---

## 1. Problem & Scope

- **Title & Problem Statement:** What we're solving and why.
- **Narrow Acceptance Criteria:** Only what is critical to deliver.
- **Non-Goals:** Explicit out-of-scope boundaries (checked by **Auditor** to prevent scope creep).
- **Expected Prod Impact:** How we'll confirm it worked in **2c (Prod Validation)**.

---

## 2. Data Lineage

Include a concise lineage diagram showing upstream inputs, transforms/repos, and downstream outputs:

```mermaid
flowchart LR
    A["upstream.raw_events (Input)"] --> B["repo-a: transform_job"]
    B --> C["analytics.clean_events (Output)"]
    C --> D["repo-b: daily_metrics_dag"]
    D --> E["analytics.daily_metrics (Output)"]
```

---

## 3. Data Contracts (Inputs & Outputs — Deterministic Verifier Truth)

Define the hard structural contract for every upstream input and downstream output touched by the Epic. **Planner** compiles these into templated `checks/<repo>.yaml` assertions (`input_freshness`, `schema_contract`, `unique_grain`, `not_null`, simple numeric/row-count bounds) executed **100% deterministically by Verifier** (zero LLM-written SQL). Any deviation is either a code bug (`handoff`) or an explicit contract change to hash out (`gaps`).

| Table / Entity | Role | Grain / Primary Key | Key Columns (Name, Type, Nullability, Bounds) |
| :--- | :--- | :--- | :--- |
| `upstream.raw_events` | Input | `(event_id)` | `event_id` (string, NOT NULL), `org_id` (string, NOT NULL), `event_ts` (timestamp, NOT NULL) |
| `analytics.clean_events` | Intermediate Output (`repo-a`) | `(event_id)` | `event_id` (string, NOT NULL), `org_id` (string, NOT NULL), `event_date` (date, NOT NULL) |
| `analytics.daily_metrics` | Output (`repo-b`) | `(org_id, metric_date)` | `org_id` (string, NOT NULL), `metric_date` (date, NOT NULL), `event_count` (bigint, NOT NULL, `>= 0`) |

---

## 4. Baseline & Canary Evidence (From Flow 1)

Empirical ground truth captured during Flow 1 exploration (`findings.md`) so Flow 2 runs reproducibly on the same slice and can verify whether Builder's output stayed directionally aligned with the assumptions that shaped the Spec:

- **Reference Dev Slice:** Exact date/partition window explored in Flow 1 (e.g., `2026-11-20` to `2026-11-20`) — reused by **Runner** as the bounded dev slice.
- **Headline Baseline Numbers:** Expected ballpark volumes, aggregates, and coverage observed in Flow 1 (e.g., `~42k` rows in `raw_events`, `~312` active orgs, `new_column` populated for `~96–98%` of active orgs).
- **Canary IDs / Golden Sample:** Specific entity IDs with known expected behavior (or an optional small `canaries.csv` attached alongside `spec.md` for deterministic Verifier lookup + Auditor comparison):
  - `org_123` *(normal active org)* → expected `event_count ≈ 142`, `new_column IS NOT NULL`.
  - `org_456` *(duplicate raw events edge case)* → deduped cleanly to 1 row per `event_id`.
  - `org_789` *(null upstream attribute)* → falls back to `'unknown'` without dropping the row.

---

## 5. Verification Split (Contracts vs. Behavioral Expectations)

1. **Input Pre-Checks (Deterministic Verifier → `blocked` if failed):**
   - `upstream.raw_events` exists and has `> 0` rows for the reference dev slice.
2. **Structural Data Contracts (Deterministic Verifier → `handoff` if failed):**
   - Compiled directly from Section 3 templates (`schema_contract`, `unique_grain`, `not_null`, simple numeric/volume bounds, optional `canaries.csv` lookup, plus optional `idempotent_rerun` double-run check and `query_plan_guard` `EXPLAIN` scan/cost guard). Logs exact SQL, aggregate results, `EXPLAIN` plans, and bounded failing-row samples (`LIMIT 10`, capped for context hygiene) in `data_evidence.json`.
   - **Pre-flight Spec Readiness Lint (`factory init`):** Before invoking Planner, `factory init` deterministically lints `spec.md` for all required sections, explicit Non-Goals, non-placeholder grain/columns for every Output table, a concrete `YYYY-MM-DD` Reference Dev Slice + Flow 1 baselines, stated Merge Order, and `canaries.csv` column alignment *(relaxed for `code-only` / `small-fix` tiers)*.
3. **Behavioral, Reconciliation & Impact Expectations (Live RO Auditor → `handoff` or `gaps`):**
   - **Directional Bounds / Reconciliation:** e.g., `SUM(daily_metrics.event_count) <= COUNT(raw_events.event_id)` for the reference slice.
   - **Domain / Distribution / Canary Alignment:** e.g., `new_column IS NOT NULL` for `>= 95%` of active orgs; headline volumes and canary IDs match Section 4's Flow 1 baseline.
   - **Reproducibility rule:** **Auditor** translates these into read-only SQL against the live dev output in **Round 1**, logs exact executed SQL + raw results into `data_evidence.json` (and the PR summary), and **freezes Round 1's SQL to re-run verbatim in Round 2**.

---

## 6. Cross-Repo Dependencies & Merge Order

- **Execution Order (2b):** Repos execute **sequentially in DAG order** (upstream dependency or quickest-to-validate repo first). Each repo's output contract is verified in isolation before downstream repos test the integration point in the shared per-Epic dev namespace.
- **Default Merge Order:** Backward-compatible (expand-and-contract) so each repo's PR can merge independently once all Epic PRs are reviewed.
- **If Ordered:** Explicitly state the required merge/deploy sequence (e.g., `repo-a` must merge & deploy before `repo-b`, or hold both until both are approved).

---

**Related:** [Work Workflows](../01_work_workflows.md) · [Agent Harness & Stack](../02_agent_harness_stack.md) · [Step Outcomes](./step_outcomes.md)
