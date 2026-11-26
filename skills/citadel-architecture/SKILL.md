---
name: citadel-architecture
description: Maintain the Citadel architecture repository. Use when Codex needs to update or reconcile the research report, technical specification, kickoff reasoning log, or README; refine decisions around isolation, egress, secrets, forge workflows, or router-to-daemon handoff; or keep repository documentation aligned as the architecture evolves.
---

# Citadel Architecture

## Overview

Treat this repository as an architecture and specification repo, not an implementation repo. Keep the normative design, the recorded reasoning, and the repo index consistent whenever the architecture changes.

## Working Set

Read only the documents needed for the task:

- `../../README.md`
  Use first for the current repository map and status.

- `../../AGENTS.md`
  Use for repo-local editing rules and document maintenance expectations.

- `../../The Citadel Technical Specification.md`
  Treat as the normative source for target architecture, trust boundaries, defaults, and acceptance criteria.

- `../../The Citadel Kickoff Conversation and Reasoning Log.md`
  Use for decision history, tradeoffs, and why defaults were chosen.

- `../../AI Agent Security Architecture Analysis.md`
  Use as supporting research and prior-art context. If it conflicts with the technical specification, treat the specification as authoritative for this repo.

- `../../.gitlab/duo/mr-review-instructions.yaml`
  Use when repo review priorities need to stay aligned with the documented architecture.

## Update Rules

When changing the architecture:

1. Update `../../The Citadel Technical Specification.md` first if the change affects normative behavior.
2. Update `../../The Citadel Kickoff Conversation and Reasoning Log.md` if the change alters a decision, default, or rationale.
3. Update `../../README.md` if the repository layout, status, or usage guidance changes.
4. Update `../../AGENTS.md` if repo-local agent rules or the important file map need to change.
5. Update `../../.gitlab/duo/mr-review-instructions.yaml` if the architectural review focus changed.

Keep the distinction explicit:

- **Specification** explains what the platform should do.
- **Reasoning log** explains why those choices were made.
- **README** explains what is in the repo today.

## Architecture Guardrails

Preserve these core Citadel positions unless the task explicitly changes them:

- router output is advisory, not executable
- admission and policy must sit between routing and execution
- sandboxes do not get long-lived credentials
- base repository state remains immutable during task execution
- outbound network is default-deny and policy-authored as code
- forge review remains the human checkpoint
- cleanup and secret revocation must survive control-plane failure

If a requested change weakens one of these, call it out clearly and update all affected documents together.

## Writing Guidance

- Prefer precise, normative language in the specification: `SHALL`, `MUST`, `MAY`, `SHOULD`.
- Keep the reasoning log explanatory and historically grounded.
- Avoid implying implementation exists where the repo only contains design.
- When introducing new defaults, record concrete values and the reason they were selected.
- Keep examples short and structured so future edits remain easy to diff.

## Typical Tasks

- Extend the technical specification with new control-plane, runtime, or policy requirements.
- Reconcile the research report with the current spec after new findings.
- Tighten or revise decisions around egress, DNS, secret leases, task envelopes, or forge workflows.
- Refresh the README after adding or renaming repository artifacts.
- Prepare the repo for later implementation without pretending code already exists.

## Completion Checklist

Before finishing:

1. Check whether the spec, reasoning log, and README still agree.
2. Confirm that normative versus explanatory content has not been mixed accidentally.
3. If the repo structure changed, reflect it in `../../README.md`.
