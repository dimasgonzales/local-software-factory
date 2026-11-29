# Building a Software Factory for Individual Contributors

Notes on designing a personal, local-first software factory for an individual contributor (IC) — not a platform-team mega-system, and not magical full autonomy.

**The premise:** Automate the repeatable execution and verification loop (**Flow 2: Ship It**) using off-the-shelf CLIs, MCPs, and a durable local runtime, buying back time to focus on discovery, architecture, and high-leverage judgment (**Flow 1**).

---

## Core Principles

1. **Deterministic outer loop, AI inner steps:** Explicit stages, per-gate retry caps, and fingerprinted checkpoints control what advances; agents do the bounded work inside each step.
2. **Prove it before burning teammate review cycles:** Don't just generate code and hope unit tests pass. Run isolated dev smoke tests per repo in DAG order, verify output Data Contracts deterministically, and have a clean-context **Auditor** check code + live read-only data against Flow 1's baseline numbers and canaries before a human reviews the PRs.
3. **Lean plumbing:** Let headless agent CLIs (`claude`, `codex`, `omp`) + MCPs handle messy Jira/GitHub/dev I/O; use a durable SQLite runtime (**Pi Durable**) underneath to save progress, cap retries per gate, support clean manual takeovers, and pause cleanly across multi-day PR waits.
4. **Human leverage at the boundaries:** Keep lightweight human checkpoints where judgment matters most — Spec + Epic handoff (with Flow 1 baselines & canaries), plan sanity-check, teammate PR approval, and prod impact confirmation.

---

## Reading Order

1. **[Deterministic Work Workflows](./01_work_workflows.md)** — The two-flow system (**Discovery & Design** → **Ship It**), the Spec + Jira Epic handoff contract, merge vs. workflow gates, and closed step outcomes.
2. **[Agent Harness & Stack](./02_agent_harness_stack.md)** — Flow 2 execution architecture: 5 least-privilege roles (**Planner**, **Builder**, **Runner**, **Verifier**, **Auditor**) with explicit I/O contracts on top of **Pi Durable**, including the data engineering smoke test & data validation loop.
3. **[Software Factory Mechanics (Reference)](./03_software_factory_mechanics.md)** — Lower-level implementation patterns: `Pi Durable` phase state machines (`defineTask`), atomic fingerprinted cache (`defineDoc`), one-shot durable signals (`defineSignal`), exclusive OS lockfile, crash-safe worktrees, multi-repo DAG orchestrator, and spike-verified guardrails.

### Contracts & Bootstrap (Agent-Loadable)
- **[Spec Handoff Contract](./contracts/spec_contract.md)** — Structured `spec.md` template (lineage, Data Contracts, Flow 1 baseline & canary evidence, behavioral expectations, merge order) for Flow 1 → Flow 2.
- **[Step Outcomes & Classification](./contracts/step_outcomes.md)** — `ready` / `handoff` / `gaps` / `blocked` rules, per-step classification matrix, and per-gate retry budgets for `Pi Durable`.
- **[Build Guide (v1 Bootstrap)](./BUILD_V1.md)** — Self-contained prompt & build spec for setting up `workdesk/` (`~/source/workdesk`) on a machine with `claude` (SSO OAuth) and `codex` (Setup Steps 0–3: machine discovery, verified CLI flags & `pi-durable@1.7.0` invariants, data/triage/adapter contracts, and phased Step 1A/1B local E2E + chaos test suite).
