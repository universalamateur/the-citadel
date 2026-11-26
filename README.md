# The Citadel

![Project logo](./logo.png)

[Lead repository on GitLab](https://gitlab.com/universalamateur1/the-citadel)

This GitHub repository contains a source snapshot of [GitLab commit `84c4ba48b886`](https://gitlab.com/universalamateur1/the-citadel/-/commit/84c4ba48b88606549cbfa76525301d373eb41b858e02db4e3f1256cee28a3b33). GitLab hosts the SHA-256 history.

The Citadel is a zero-trust runtime architecture for autonomous, asynchronous coding agents. This repository contains the normative technical specification, design reasoning, research inputs, and an early Python prototype scaffold.

## Current State

The technical specification is at **v0.3-draft**, enriched with implementation-ready algorithms, state store schemas, audit event definitions, and sandbox lifecycle state machine. A Python prototype scaffold exists with CLI entry point, JSON schemas, sample policy profiles, and test infrastructure.

The specification draws on external research across five domains: Simon Willison's lethal trifecta framework, OWASP LLM Top 10, NIST AI RMF, SPIFFE/SPIRE workload identity, and production sandbox platforms (E2B, GitHub Actions, Atlantis).

The target integration wraps GitLab's Duo Agent Platform (DAP) in a zero-trust execution envelope: issue triggers flow, Citadel provisions sandbox on GitLab Runner, agent executes inside governed envelope, MR is posted with full governance artifact bundle, human reviews in the same sandboxed environment via GitLab Workspaces/WebIDE.

The working design centers on:

- strong workload isolation with Firecracker as the production default
- short-lived task-scoped secrets injected only into tmpfs via OpenBao
- immutable source state via Git worktrees and OverlayFS
- default-deny outbound networking enforced through a policy egress proxy
- Ed25519-signed canonical task envelopes with policy-as-code admission
- taint tracking to prevent external reads from flowing directly into forge writes
- output artifact scanning before any patch reaches the forge
- governance artifact bundles attached to every MR for compliance audit trail
- interactive review sessions in Citadel-governed GitLab Workspaces
- forge-native human review through protected branches, CODEOWNERS, and merge requests
- behavioral analysis of agent traces for unsupervised anomaly detection

## Repository Contents

- [AI Agent Security Architecture Analysis.md](/Users/falko/git/the-citadel/AI%20Agent%20Security%20Architecture%20Analysis.md)  
  Landscape analysis and prior-art research used to frame the architecture.

- [The Citadel Technical Specification.md](/Users/falko/git/the-citadel/The%20Citadel%20Technical%20Specification.md)  
  Normative specification for the target platform architecture, policy model, runtime behavior, and acceptance criteria.

- [The Citadel Kickoff Conversation and Reasoning Log.md](/Users/falko/git/the-citadel/The%20Citadel%20Kickoff%20Conversation%20and%20Reasoning%20Log.md)  
  Companion decision log capturing kickoff questions, adopted defaults, tradeoffs, and reasoning.

- [Research Synthesis — External Thought Leaders and Frameworks.md](/Users/falko/git/the-citadel/Research%20Synthesis%20%E2%80%94%20External%20Thought%20Leaders%20and%20Frameworks.md)
  External research synthesis across OWASP LLM Top 10, NIST AI RMF, Simon Willison's lethal trifecta, SPIFFE/SPIRE, and production sandbox platforms. Source for v0.2 spec enrichments.

- [AGENTS.md](/Users/falko/git/the-citadel/AGENTS.md)
  Repo-local working rules for agents editing this repository.

- [skills/citadel-architecture/SKILL.md](/Users/falko/git/the-citadel/skills/citadel-architecture/SKILL.md)  
  Repo-local Codex skill for updating and reconciling the Citadel docs consistently.

- [skills/citadel-architecture/agents/openai.yaml](/Users/falko/git/the-citadel/skills/citadel-architecture/agents/openai.yaml)  
  Generated UI metadata for the local skill.

- [.gitlab/duo/agent-config.yml](/Users/falko/git/the-citadel/.gitlab/duo/agent-config.yml), [.gitlab/duo/mr-review-instructions.yaml](/Users/falko/git/the-citadel/.gitlab/duo/mr-review-instructions.yaml), and [.gitlab/duo/mcp.json](/Users/falko/git/the-citadel/.gitlab/duo/mcp.json)  
  GitLab Duo scaffolding for repo-specific execution, review, and MCP integration guidance.

- [.vscode/extensions.json](/Users/falko/git/the-citadel/.vscode/extensions.json)  
  Recommended editor extensions for working in this docs-first repo.

- [logo.png](/Users/falko/git/the-citadel/logo.png) and [logo-source.png](/Users/falko/git/the-citadel/logo-source.png)  
  The current project logo and the original source asset used to derive it.

## Recommended Reading Order

1. Start with [README.md](/Users/falko/git/the-citadel/README.md) for the repository map.
2. Read [The Citadel Technical Specification.md](/Users/falko/git/the-citadel/The%20Citadel%20Technical%20Specification.md) for the authoritative architecture.
3. Read [The Citadel Kickoff Conversation and Reasoning Log.md](/Users/falko/git/the-citadel/The%20Citadel%20Kickoff%20Conversation%20and%20Reasoning%20Log.md) for the design rationale.
4. Use [AI Agent Security Architecture Analysis.md](/Users/falko/git/the-citadel/AI%20Agent%20Security%20Architecture%20Analysis.md) as supporting research and prior art.

## Skill Usage

This repo now includes a local skill named `citadel-architecture`.

Use it when you want Codex to:

- update the Citadel technical specification
- reconcile the spec with the reasoning log
- refresh the README after repo changes
- evolve decisions around isolation, networking, secrets, forge integration, or routing boundaries

Typical invocation pattern:

```text
Use $citadel-architecture at /Users/falko/git/the-citadel/skills/citadel-architecture to update the Citadel docs.
```

## Repository Layout

```text
the-citadel/
├── .gitlab/
│   └── duo/
│       ├── agent-config.yml
│       ├── mcp.json
│       └── mr-review-instructions.yaml
├── .vscode/
│   └── extensions.json
├── src/citadel/              # Python prototype scaffold
│   ├── cli/                  # CLI entry point (citadel run, citadel policy-check)
│   ├── ingress/              # Ingress adapter and rate limiter
│   ├── router/               # Semantic router (Ollama + Llama 3)
│   ├── admission/            # Admission controller and policy rules
│   ├── orchestrator/         # Envelope signing, state machine, orchestration
│   ├── execution/            # Sandbox provisioning, source overlay, daemon
│   ├── secrets/              # OpenBao lease broker
│   ├── proxy/                # mitmproxy egress enforcement
│   ├── forge/                # GitLab forge adapter (glab wrapper)
│   ├── store/                # SQLite/Postgres state store
│   ├── audit/                # Structured audit events
│   └── config/               # Settings
├── citadel-policies/         # Sample policy-as-code
│   ├── schemas/              # JSON schemas for RoutingDecision, TaskEnvelope
│   ├── profiles/             # Runtime, egress, secret, forge profiles
│   └── policies/             # Admission rules
├── tests/                    # pytest: unit, integration, e2e
├── AGENTS.md
├── CLAUDE.md
├── AI Agent Security Architecture Analysis.md
├── README.md
├── Research Synthesis — External Thought Leaders and Frameworks.md
├── The Citadel Kickoff Conversation and Reasoning Log.md
├── The Citadel Technical Specification.md
├── pyproject.toml
├── Makefile
└── skills/
    └── citadel-architecture/
        ├── SKILL.md
        └── agents/
            └── openai.yaml
```

## Maintenance Rules

- Treat the technical specification as the normative source of truth.
- Follow `AGENTS.md` for repo-local editing rules.
- Update the reasoning log when changing defaults, tradeoffs, or rationale.
- Update this README when repository structure or document roles change.
- Keep `.gitlab/duo/mr-review-instructions.yaml` aligned with the repo's current architecture priorities.
- Do not imply implementation exists until code is actually added to the repo.
