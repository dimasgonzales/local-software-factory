# Deterministic Work Workflows

**Core rule:** An explicit outer workflow owns the stages and gates. AI does the work inside each step. Concrete checks or human sign-off decide what advances.

![Two-Flow Work System](./diagrams/two_flow_overview.png)
<sub>Source: [two_flow_overview.drawio](./diagrams/two_flow_overview.drawio)</sub>

---

## The Two Flows

| Flow | Purpose | Exit Artifact |
| :--- | :--- | :--- |
| **1. Discovery & Design** | Research, architecture, design, docs | Research Memo / ADR **or** Spec + Jira Epic |
| **2. Ship It** | Plan child tasks, ship stacked PRs, validate in prod | Measured prod impact & Closed Epic |

<details>
<summary>Trade-offs of combining Research + Architecture/Design in Flow 1</summary>

- **Why combine:** Same rhythm (*gather → synthesize → critique → document*) and same verification style (evidence + human judgment). Keeps the system simple.
- **Watch-out:** *Research* is divergent (risk: rabbit holes → time-box it). *Design* is convergent (risk: ambiguity → require a decision gate).
- **Clean split at exit:** Stop at a Memo/ADR if no code is needed; otherwise emit the **Spec + Jira Epic**.

</details>

---

## The Handoff Contract: Spec + Tight Jira Epic

The boundary between Flow 1 and Flow 2 is a **Spec Document** paired with a **narrow, human-readable Jira Epic**:

1. **Title & Problem Statement** — What we're solving and why.
2. **Data Lineage, Contracts & Baseline/Canary Evidence** — Input/output lineage diagram, structural Data Contracts (what deterministic Verifier enforces), plus Flow 1's empirical snapshot: reference dev slice, headline volume/metric numbers, canary IDs (or small `canaries.csv`), and behavioral expectations (what Auditor compares against).
3. **Narrow Acceptance Criteria** — Only what is critical to deliver.
4. **Non-Goals** — Explicit out-of-scope boundaries.
5. **Expected Impact** — How we'll know it worked in production.

*Flow 1 owns the "what," "why," and empirical baseline. Flow 2 owns planning, building, and proving it. See [Spec Handoff Contract](./contracts/spec_contract.md) for the full `spec.md` template.*

---

## Flow 2: Ship It (Detailed)

Lightweight human checkpoints sit where they add the most leverage (plan sanity-check, optional quick-look before publishing PRs, and prod impact confirmation).

![Flow 2: Ship It — Detailed Pipeline](./diagrams/flow2_ship_it.png)
<sub>Source: [flow2_ship_it.drawio](./diagrams/flow2_ship_it.drawio)</sub>

| Phase | What Happens | Terminal Gate |
| :--- | :--- | :--- |
| **2a. Plan the Work** | Turn Spec + Epic into a sequential repo DAG plan (dependency-first / fastest-to-validate-first), env-scoped ACs, and templated per-repo Data Contract checks (`checks/<repo>.yaml`), sanity-check with human, then create child Jira issues (across repos). | Human sanity-check (no veto) |
| **2b. Implementation Loop** | Work sequentially per repo in DAG order through **Merge Gates** (CI Static Checks + Teammate PR Approval) and **Workflow Gates** (Isolated Dev Smoke + Deterministic Contract Verification + 2-Round Adversarial Review with live RO baseline/canary checks), then publish all Draft PRs together for teammate review. | CI green + 1 teammate approval |
| **2c. Prod Validation** | Merge & deploy → run in prod, verify no regressions, confirm measured impact matches Epic expectations. | Human confirms → **Close Epic** |

<details>
<summary>Details: Merge Gates vs. Workflow Gates, multi-repo &amp; stacked PRs</summary>

- **Merge Gates (enforced by CI / repo to merge):**
  1. *CI Static Checks:* Unit tests, linters, typechecks — must pass on every push (independent retry cap of 3 per repo).
  2. *Teammate PR Approval:* All Epic Draft PRs are published together once pre-audited; at least 1 teammate must approve. Comments are triaged, fixed under a fresh mini-cap, pushed (re-running CI, plus Runner + Verifier—and downstream repos' Runner + Verifier—when SQL/pipeline logic changes), and re-pinged until approved.
- **Workflow Gates (enforced by your loop before publishing):**
  1. *Dev Smoke / E2E ("water flows through the pipes"):* Run PR code sequentially in DAG order on Flow 1's reference dev slice in a shared per-Epic dev namespace/prefix (e.g., Airflow DAG w/ PR param or ad-hoc CI release tag) with a hard retry/cost cap so each upstream repo is tested in isolation before testing downstream integration.
  2. *Deterministic Data Contract Check:* Zero-LLM template checks verifying output data against `spec.md` Data Contracts (`input_freshness`, `schema_contract`, `unique_grain`, `not_null`, simple numeric/volume bounds, plus optional `canaries.csv` lookup).
  3. *Adversarial Review (2 rounds):* Cross-model audit (`codex` with RO data access) on the Draft PR — Round 1 audits code and runs live RO SQL comparing output headline numbers, canaries, and behavioral expectations against Flow 1's baseline; Round 2 **re-runs Round 1's frozen SQL verbatim** and verifies findings were addressed before burning teammate review cycles.
- **Multi-repo & Stacked PRs:** Changes spanning multiple repos are tracked as separate child issues under the Epic and executed **sequentially in DAG order** for v1 (1 PR per repo; intra-repo stacked PRs and parallel Builders deferred to v1.5).

</details>

---

## Step Artifacts & Outcomes

- **Flow 1:** `brief.md` → `findings.md` → `spec.md` + **Jira Epic**
- **Flow 2:** **Jira Epic** → Child Issues (w/ env-scoped ACs) → Stacked Draft PRs → Approved PRs → **Prod Validation Issue** → Closed Epic

<details>
<summary>Closed step outcomes (transition protocol)</summary>

Every step returns one of four outcomes:
- `ready` — Advance to next stage.
- `handoff` — Loop inside current stage (e.g., fix CI, adversarial findings, or PR comments; capped retries).
- `gaps` — Missing requirements; route back to an earlier stage or Flow 1.
- `blocked` — Needs human input/approval, upstream dependency (e.g., deploy), or hit retry cap; pause cleanly.

*See [Step Outcomes & Classification](./contracts/step_outcomes.md) for the full per-step classification matrix.*

</details>

---

**Next:** [Agent Harness & Stack](./02_agent_harness_stack.md) · [Mechanics Reference](./03_software_factory_mechanics.md)
