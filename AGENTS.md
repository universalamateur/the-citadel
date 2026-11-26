# AGENTS.md — The Citadel

Single source of truth for agentic development in this repository. All agents (Claude Code, GitLab Duo, future integrations) follow these rules.

## What This Repo Is

The Citadel is a zero-trust runtime for autonomous coding agents. The repo contains:

1. The normative technical specification (v0.4-draft)
2. A Python prototype scaffold implementing the spec
3. Policy-as-code samples

The spec is the source of truth. The code implements it.

## Key Documents (priority order)

1. **The Citadel Technical Specification.md** — normative architecture. Authoritative.
2. **The Citadel Kickoff Conversation and Reasoning Log.md** — decision history, tradeoffs, rationale.
3. **AI Agent Security Architecture Analysis.md** — prior-art research. Spec wins on conflicts.
4. **Research Synthesis — External Thought Leaders and Frameworks.md** — OWASP, NIST, Willison, SPIFFE/SPIRE research.

## Build & Test

```bash
python3 -m venv .venv && source .venv/bin/activate
make dev                # install with dev + proxy deps
make test               # unit tests (no external deps)
make test-integration   # needs Ollama, Podman, OpenBao running
make lint               # ruff check + format check
citadel --help          # verify CLI
citadel run <repo> <intent>            # execute a task (WIP)
citadel policy-check < decision.json   # evaluate admission policy (WIP)
```

## Code Structure

`src/citadel/` maps 1:1 to the 10 architecture components (§6 of the spec):

| Package | Spec Component | Key Files |
|---------|---------------|-----------|
| `cli/` | Entry point | `main.py` (Click CLI) |
| `ingress/` | Ingress Adapter (§6.1) | `rate_limiter.py` (token bucket) |
| `router/` | Semantic Router (§14) | `semantic_router.py` (Ollama client) |
| `admission/` | Admission Controller (§9.2) | `rules.py`, `policy_loader.py` |
| `orchestrator/` | Orchestrator (§14.5) | `envelope.py`, `crypto.py`, `state_machine.py` |
| `execution/` | Execution Daemon (§10.4-10.5) | `daemon.py`, `sandbox.py`, `source_overlay.py` |
| `secrets/` | Secret Broker (§12) | `broker.py`, `lease_manager.py` |
| `proxy/` | Policy Egress Proxy (§13) | `egress_proxy.py`, `allowlist.py` |
| `forge/` | Forge Adapter (§15) | `adapter.py`, `glab_wrapper.py` |
| `store/` | State Store (§17.6) | `database.py`, `models.py` |
| `audit/` | Audit Pipeline (§18.4) | `events.py`, `sink.py` |

`citadel-policies/` contains sample policy-as-code: JSON schemas, YAML profiles, admission rules.

## Architecture Guardrails

These are load-bearing. Flag if a change weakens any:

- Router output is advisory, not executable
- Admission + policy sit between routing and execution
- Sandboxes never get long-lived credentials
- Base repo state is immutable during task execution (worktree + overlay)
- Outbound network is default-deny, policy-authored as code
- Forge review is the human checkpoint (no auto-merge to protected branches)
- Cleanup and secret revocation survive control-plane failure
- Taint tracking prevents external reads from flowing into forge writes without human approval
- Envelope signature verification is mandatory — daemon rejects unsigned envelopes

## Editing Rules

When changing the architecture, update documents together:

1. **Technical Specification** if normative behavior changes.
2. **Reasoning Log** if a default, tradeoff, or rationale changed.
3. **README.md** if repo structure or document roles changed.

Use `SHALL`, `MUST`, `SHOULD`, `MAY` in the specification.

When changing code, ensure the implementation matches the spec section it implements. Reference the spec section in module docstrings.

## MVP Technology Choices (Appendix A of spec)

- **Python 3.12+** prototype, port to Go/Rust later
- **Podman rootless** (abstract Sandbox interface for Firecracker later)
- **mitmproxy** for egress proxy (production: Envoy)
- **SQLite** for local state (production: Postgres)
- **Python rule functions + YAML** for admission (production: OPA/Rego)
- **Ollama + Llama 3** for semantic routing
- **Ed25519 via PyNaCl** for envelope signing
- **APFS clone** for macOS source overlay (Linux: OverlayFS)

## CI/CD

GitLab CI runs SAST and Secret Detection (`.gitlab-ci.yml`). Unit tests run without external dependencies. Integration tests need Ollama, Podman, and OpenBao dev server.

## Scope for Agents

Agents working here should:

- Improve architectural clarity, consistency, and traceability
- Keep the spec, reasoning log, and README aligned
- Preserve the distinction between normative requirements and explanatory rationale
- Reference spec sections in code docstrings

Agents should not:

- Imply runtime code exists when it does not
- Invent implemented components, commands, or test procedures
- Overwrite existing docs with generic templates
- Auto-commit or auto-merge changes
- Weaken any architecture guardrail without flagging it

## GitLab Duo Config

`.gitlab/duo/` contains repo-local GitLab Duo guidance:

- `mr-review-instructions.yaml` — review priorities (consistency, security posture, design drift)
- `agent-config.yml` — lightweight execution guidance
