# The Citadel Kickoff Conversation and Reasoning Log

Date: 2026-03-26  
Status: Companion document to the technical specification  
Related document: [The Citadel Technical Specification](/Users/falko/git/the-citadel/The%20Citadel%20Technical%20Specification.md)

## 1. Purpose

This document records the kickoff-phase conversation, design questions, adopted defaults, and the reasoning used to turn the initial concept into an implementation-ready technical specification.

It exists so future maintainers can answer:

- why a given default was chosen
- where the architecture intentionally differs from neighboring projects
- which concerns were settled in kickoff versus deferred for later implementation

## 2. Inputs Reviewed

The following sources informed the spec:

- [AI Agent Security Architecture Analysis.md](/Users/falko/git/the-citadel/AI%20Agent%20Security%20Architecture%20Analysis.md)
- [README.md](/Users/falko/git/the-citadel/README.md)
- the neighboring project at `/Users/falko/git/ocvm`

Key OCVM files reviewed:

- [README.md](/Users/falko/git/ocvm/README.md)
- [config/opencode.json](/Users/falko/git/ocvm/config/opencode.json)
- [scripts/opencode.sh](/Users/falko/git/ocvm/scripts/opencode.sh)
- [scripts/generate-mcp-config.js](/Users/falko/git/ocvm/scripts/generate-mcp-config.js)
- [agents/coordinator.md](/Users/falko/git/ocvm/agents/coordinator.md)
- [agents/solo.md](/Users/falko/git/ocvm/agents/solo.md)
- [agents/security.md](/Users/falko/git/ocvm/agents/security.md)
- [agents/review.md](/Users/falko/git/ocvm/agents/review.md)
- [agents/ci-helper.md](/Users/falko/git/ocvm/agents/ci-helper.md)
- [SECURITY.md](/Users/falko/git/ocvm/SECURITY.md)
- [SESSION_PERSISTENCE_IMPLEMENTATION.md](/Users/falko/git/ocvm/SESSION_PERSISTENCE_IMPLEMENTATION.md)
- [SHARING_DISABLED_IMPLEMENTATION.md](/Users/falko/git/ocvm/SHARING_DISABLED_IMPLEMENTATION.md)

## 3. OCVM Findings That Shaped Citadel

The neighboring project was useful because it demonstrates a practical agent wrapper pattern, but it also clarified where Citadel needs stronger guarantees.

### 3.1 What OCVM Does Well

- uses declarative agent metadata and permissions
- has a clear coordinator-to-subagent story through agent definitions
- treats privacy seriously by hard-disabling session sharing
- restricts model providers through config allowlists
- documents session persistence and operational behavior clearly

### 3.2 What OCVM Does Not Fully Solve for Citadel

- router and execution concerns are not separated into a hardened daemon boundary
- many denials are policy or config denials inside the agent runtime rather than deeper runtime enforcement
- session persistence intentionally writes durable state on the host, which is incompatible with Citadel’s task-scoped secret model
- network behavior is still container-centric and does not implement Citadel-grade kernel or proxy-enforced default-deny egress
- crash recovery is wrapper-oriented rather than built around durable heartbeat and reap semantics

### 3.3 Architectural Conclusion

Citadel should borrow the strengths of declarative configuration and structured permissions, but move enforcement below agent prompts and wrapper scripts into:

- signed task envelopes
- a dedicated admission boundary
- an execution daemon
- a stateful cleanup model
- short-lived task-scoped identity
- network egress proxy enforcement

## 4. Kickoff Questions and Adopted Decisions

The kickoff phase focused on seven questions. Below is the recorded decision path.

### 4.1 Question 1: How should egress policy be represented?

Initial question:

- Should allowlists be expressed as FQDN, CIDR, proxy destinations, or a layered model?

Product owner response:

- Something people are used to in an allowed-host file or network rules would be preferable.
- It must live as code in a repo and follow governance-as-code.

Adopted decision:

- Author policy by hostname and port in repo-managed YAML.
- Compile policy into runtime enforcement artifacts before execution.
- Treat the authored file as the human-reviewed source of truth and the compiled output as enforcement state.

Reasoning:

- humans review hostnames more reliably than rotating IP ranges
- hostname authoring fits merge request review and CODEOWNERS
- compilation preserves the option to add proxy config, nftables, ipsets, or eBPF later without changing the authoring UX

### 4.2 Question 2: What is the simplest maintainable DNS approach?

Initial question:

- Should sandboxes have direct DNS, a local stub resolver, or no direct DNS with a proxy handling resolution?

Product owner response:

- Requested the simplest maintainable recommendation.

Adopted decision:

- sandboxes get no general DNS
- sandboxes can connect only to the local policy egress proxy
- the proxy performs DNS resolution using approved upstream resolvers

Reasoning:

- this is the smallest attack surface
- it keeps FQDN policy authoring usable
- it avoids the complexity of per-task resolver state, DNS pinning, and re-resolution drift
- it makes unauthorized direct exfiltration meaningfully harder

### 4.3 Question 3: What happens if the orchestrator dies?

Initial question:

- What is the recovery contract if the orchestrator dies while a container or VM is still running, and what state must survive?

Product owner response:

- Reap it after heartbeat expiry.
- Asked for a recommendation on the durable state set.

Adopted decision:

- the execution daemon continues independently until heartbeat expires
- stale sandboxes are reaped after expiry
- durable state includes job, task, routing, policy, sandbox, lease, artifact, and forge linkage records

Reasoning:

- immediate kill is safe but can create unnecessary partial work loss during transient control-plane outages
- “let it finish” is unsafe because it gives an unobserved agent more time and more privilege
- heartbeat expiry gives a bounded grace window and predictable cleanup semantics

Recommended durable state set:

- `job_id`, `task_id`, `request_id`, `correlation_id`
- router decision hash
- active policy version
- runtime, egress, secret, and forge profile references
- sandbox ID and runtime class
- base repo, base SHA, worktree path, overlay directories
- lease IDs and renewal metadata
- branch name, MR IID, and note IDs
- artifact references
- heartbeat timestamps, expiry deadline, exit reason, cleanup status

### 4.4 Question 4: How should secret rotation and TTLs work?

Initial question:

- Should secrets be renewable while the heartbeat is healthy, and what are the counterarguments?

Product owner response:

- renewable while heartbeat is healthy
- hard revoke after any exit

Adopted decision:

- use renewable short leases while heartbeat remains healthy
- hard revoke on any exit path, including crash, OOM, kill, or heartbeat expiry
- also impose a hard maximum lifetime even for renewable leases

Reasoning:

- renewable short leases are practical for long-running tasks
- hard revoke closes the loop on abnormal exits
- the hard maximum lifetime prevents a stuck or partially partitioned task from holding privilege indefinitely

Recommended default values:

- initial TTL: 15 minutes
- renewable: yes
- renew before expiry
- max lifetime: 2 hours

### 4.5 Question 5: Where should refreshed credentials live?

Initial question:

- Should credentials refresh in sandbox tmpfs, through a broker, or through a proxy pattern?

Product owner response:

- no token should outlive the task

Adopted decision:

- no refresh token or root credential enters the sandbox
- the control-plane broker acquires short-lived task-scoped credentials
- only the short-lived lease is injected into sandbox tmpfs
- renewal, if needed, updates the tmpfs-resident lease in place

Reasoning:

- this satisfies the requirement that no token outlive the task
- it avoids the OCVM-style convenience model where auth state persists on disk across sessions
- it reduces blast radius if the sandbox is compromised

### 4.6 Question 6: What is the exact handoff between router and execution?

Initial question:

- Should the local model emit a task envelope onto a queue, or can it call the daemon directly?

Product owner response:

- Requested more explanation and a recommendation.

Adopted decision:

- the router emits a non-authoritative `RoutingDecision`
- the admission controller validates and normalizes it
- the orchestrator creates and signs a `CanonicalTaskEnvelope`
- the execution daemon only runs signed canonical envelopes

Reasoning:

- this is the single most important control boundary in Citadel
- it prevents the router from becoming a hidden privileged runtime API
- it allows the model to classify work quickly without becoming the policy engine
- it creates clean audit trails and deterministic replay of policy decisions

Distilled principle:

- the model proposes
- policy approves
- the daemon executes

### 4.7 Question 7: How should denial and downgrade behavior work?

Initial question:

- Should the platform allow automatic downgrade, approval workflows, and how should denials be surfaced?

Product owner response:

- Keep the configuration open for automatic downgrade and approval or escalation workflow.
- Denial output should include all three:
  - machine-readable policy code
  - audit event
  - forge comment or MR note

Adopted decision:

- make both downgrade and approval paths first-class decision outcomes
- retain hard deny for non-negotiable violations
- require all denials and downgrades to emit the three outputs above

Reasoning:

- hard deny alone is safe but can be operationally rigid
- downgrade allows safe progress when a less privileged profile is still useful
- approval gives a governed path for exceptions without baking privilege expansion into the model

## 5. Decisions Reflected Directly in the Spec

The technical specification encodes the above decisions as normative requirements:

- repo-governed hostname-based egress profiles
- proxy-resolved DNS with no direct sandbox DNS
- signed canonical task envelopes
- heartbeat-based stale detection and reap
- OpenBao-backed renewable short leases with max lifetime
- no long-lived token in sandbox
- deny, downgrade, approval, and audit outputs as first-class outcomes

## 6. Why Citadel Deliberately Differs from OCVM

OCVM influenced the framing, but Citadel intentionally diverges in several places.

### 6.1 Session Persistence

OCVM persists session and auth state for convenience. Citadel treats the task as the unit of trust and therefore does not permit runtime credentials to survive task teardown.

### 6.2 Runtime Enforcement

OCVM relies heavily on declarative agent permissions and wrapper-level behavior. Citadel treats that as useful but insufficient and moves critical enforcement into admission, daemon, runtime isolation, and proxy controls.

### 6.3 Recovery Model

OCVM is primarily an interactive wrapper environment. Citadel is specified as an asynchronous platform, so durable state, heartbeat, stale detection, and idempotent cleanup become core requirements.

### 6.4 Router Boundary

OCVM’s routing is effectively embedded in agent usage patterns and configuration. Citadel explicitly separates semantic routing from runtime execution to prevent routing logic from becoming an implicit privileged API.

## 7. Working Defaults Established in Kickoff

These defaults were effectively agreed during kickoff and should be treated as the current baseline:

- hostname-authored egress policy in repo-managed YAML
- proxy-enforced default-deny outbound networking
- no direct sandbox DNS
- heartbeat-based reap on orchestrator loss
- renewable short leases with hard revocation on exit
- no token lifetime longer than the task
- router emits a decision, orchestrator signs the executable envelope
- denials and downgrades produce policy code, audit event, and forge note

## 8. Remaining Implementation Choices

The kickoff phase intentionally left some implementation details flexible while fixing the security model.

These remain implementation choices, not unresolved architecture:

- exact proxy technology, such as Envoy or Squid
- exact schema field naming conventions
- whether forge comment emission is performed by `glab` in sandbox or a forge adapter outside it
- whether optional eBPF telemetry is adopted in phase 1 or later
- whether local engineering mode uses SQLite or Postgres by default

## 9. Summary

The kickoff conversation materially narrowed the design. The resulting architecture is not just “a more secure container wrapper.” It is a governed control system with explicit boundaries between classification, policy, execution, identity, and review.

That is the central reasoning behind the spec: Citadel should preserve the velocity benefits of asynchronous coding agents while making the trust boundaries crisp enough to survive real production use.

---

## 10. v0.2 Research Enrichment — Decisions and Rationale

Date: 2026-03-26
Source: `Research Synthesis — External Thought Leaders and Frameworks.md`

Five parallel research vectors were run against external thought leaders and production systems. The following decisions were made to incorporate the findings.

### 10.1 Taint tracking (§19.3)

**Decision adopted:** tasks that read from any non-forge external endpoint MUST have forge push automatically downgraded to forge-read unless human approval overrides.

**Rationale:** Simon Willison's lethal trifecta identifies the co-occurrence of external read and forge write as the highest-risk combination. The taint model breaks that leg without removing the capability — it just requires explicit human approval when both conditions coexist. This is a single admission downgrade rule with high-value safety impact.

**KISS note:** taint tracking is on by default, requires zero operator configuration, and its effect is always surfaced in the forge comment.

### 10.2 Output artifact scan (§19.4)

**Decision adopted:** the output patch MUST be scanned for credential patterns before forge submission. Matches block the patch and post a forge comment.

**Rationale:** OWASP LLM05 (Improper Output Handling) identifies the output path as a gap. The overlay diff is structurally clean (it cannot contain non-agent-generated code) but an agent could write credentials into source files. A mechanical pattern scan is low-cost, deterministic, and closes this gap without relying on code review to catch it.

### 10.3 Ingress rate limiting (§6, §23)

**Decision adopted:** the ingress adapter MUST enforce per-repository task quotas. Default: 10 tasks per repository per minute.

**Rationale:** OWASP LLM10 (Unbounded Consumption) and standard defense-in-depth. A compromised issue trigger or looping agent could flood the orchestrator. Rate limiting at ingress prevents cascading failures without requiring complex circuit breakers deeper in the stack.

### 10.4 SPIFFE/SPIRE as preferred identity path (§20)

**Decision adopted:** SPIFFE/SPIRE is specified as the preferred production workload identity path. Service accounts remain the compatibility path.

**Rationale:** SPIFFE/SPIRE removes static credential management from the daemon layer. The SVID is attested at runtime against what is actually running, not against a pre-shared credential that could be misused. SPIRE integrates with OpenBao via the JWT auth method. The complexity is in the SPIRE deployment, not in the task lifecycle, making it the right trade for production use.

### 10.5 GitLab OIDC for forge credentials (§20.3)

**Decision adopted:** GitLab OIDC JWT is the preferred forge-write credential for GitLab deployments.

**Rationale:** GitLab natively issues short-lived JWTs scoped to project, branch, and permission. This is a forge-native capability that removes the need for OpenBao to manage forge-specific credentials, reduces the OpenBao dependency surface, and naturally aligns credential lifetime with task lifetime. OpenBao remains the authority for all non-forge dynamic secrets.

### 10.6 Platform health metrics (§21)

**Decision adopted:** a minimum set of Prometheus-compatible metrics is required. Denial rate spike triggers platform alert and optional ingestion pause.

**Rationale:** NIST AI RMF MEASURE function identifies the absence of risk performance metrics as a governance gap. Operators cannot detect abuse patterns, misconfigured policies, or platform failures without observability into denial and downgrade rates. Structured audit logs alone are insufficient for real-time operational awareness.

### 10.7 Policy testability via CLI (§22)

**Decision adopted:** `citadel policy check` CLI command is required; policy changes require regression tests in CI.

**Rationale:** GitHub Actions environments and Atlantis both demonstrate that the most-used security tooling has a fast, visible feedback loop. Operators who cannot test policy changes without a live control plane will avoid making policy changes, leading to either policy drift or permanent over-permissive baselines. The CLI check command makes policy iteration safe and fast.

### 10.8 Decisions deferred from external research

The following were identified in the research but deferred:

- **Package signing / SBOM verification at admission** — valuable for supply chain (OWASP LLM03) but depends on registry support that is not universal. Deferred to a later profile extension.
- **SIEM integration guidance** — Google SAIF recommends it, but it is a deployment-specific concern. Operators will integrate their existing SIEM against the structured audit events.
- **Risk severity tiering for denial codes** — acknowledged as useful; deferred pending operational experience with the denial code taxonomy.
- **Cedar as OPA replacement** — Cedar is simpler for authorization decisions, but OPA is more widely deployed and Rego offers more flexibility for complex downgrade logic. The YAML profile system remains the operator-facing surface regardless; the policy engine is an implementation choice.

## 11. MVP Implementation Decisions (v0.3, 2026-03-30)

This section records the rationale behind technology choices for the initial Python prototype. These choices are documented in Appendix A of the technical specification.

### 11.1 Python as prototype language

**Decision adopted:** Python 3.12+ for the initial prototype, with intent to port to Go or Rust for production.

**Rationale:** The primary goal of the prototype is to prove the security architecture works end-to-end: envelope signing, default-deny egress, task-scoped secrets, immutable source state, and taint tracking. Python offers the fastest iteration cycle for validating these trust boundaries. The architecture is language-agnostic by design (all components interact via signed envelopes, JSON schemas, and subprocess/API boundaries), so porting the validated architecture to a systems language is straightforward. Every component maps to a clean module boundary that can be reimplemented independently.

### 11.2 Podman rootless as initial container runtime

**Decision adopted:** Podman rootless containers with an abstract `Sandbox` interface, so Firecracker can be added as a second implementation.

**Rationale:** The developer works on macOS. Firecracker requires Linux with KVM, meaning a cloud VM or nested virtualization would be needed for every development cycle. Podman rootless works on macOS via the Podman machine (a lightweight Linux VM), supports `--network=none` for egress control, and provides tmpfs mounts. The `Sandbox` abstract interface (provision, start, stop, destroy, exec, get_status) is runtime-agnostic; adding a `FirecrackerSandbox` implementation later requires no changes to the orchestrator, daemon, or any other component.

### 11.3 APFS clone for macOS source overlay

**Decision adopted:** Use APFS clone (`cp -c`) plus `chmod -R a-w` as the macOS equivalent of OverlayFS.

**Rationale:** OverlayFS is a Linux kernel feature unavailable on macOS. APFS (Apple File System) supports native copy-on-write cloning, which creates an independent copy that shares physical blocks until modified. Making the original worktree read-only with chmod provides the immutability guarantee. The diff is extracted by comparing the clone against the original. This is a local engineering mode accommodation per §5.1; production deployments use OverlayFS on Linux. Pending validation via manual spike.

### 11.4 mitmproxy as egress proxy

**Decision adopted:** mitmproxy with a Python addon for CONNECT interception and hostname allowlist enforcement.

**Rationale:** mitmproxy is Python-native, supports programmatic addons, and can intercept HTTPS CONNECT requests to make per-hostname allow/deny decisions. This matches the spec's proxy model exactly: the sandbox sends all traffic through the proxy, and the proxy enforces the hostname allowlist. For production, Envoy with ext_authz provides higher throughput and is the standard for service mesh environments, but mitmproxy's programmability is ideal for prototype iteration. The allowlist format is identical regardless of proxy technology.

### 11.5 Ollama + Llama 3 for semantic routing

**Decision adopted:** Real LLM-based semantic routing from day one using Ollama with Llama 3 running locally.

**Rationale:** A stub router (deterministic mapping from intent labels to profiles) would not exercise the actual trust boundary between the router and the admission controller. The router boundary matters precisely because the router output is untrusted and nondeterministic. Using a real LLM forces the admission controller and validation logic to handle malformed, unexpected, or adversarial routing decisions from the start. Ollama's `format: json` parameter provides structured output mode. Pending validation of JSON reliability via manual spike.

### 11.6 SQLite for local state store

**Decision adopted:** SQLite via `aiosqlite` for local engineering mode, with the same schema targeting Postgres for production.

**Rationale:** SQLite requires zero infrastructure setup, supports the full SQL schema defined in §17.6, and provides ACID transactions. The schema uses standard SQL types compatible with both SQLite and Postgres. The `aiosqlite` library provides async support matching the async architecture. For production, `asyncpg` connects to Postgres with the same queries.

### 11.7 CLI-first entry point

**Decision adopted:** CLI (`citadel run <repo> <intent>`) as the primary entry point, with a GitLab webhook adapter as a second milestone.

**Rationale:** A CLI entry point eliminates webhook infrastructure, ngrok tunnels, and GitLab configuration from the prototype's critical path. The ingress adapter is the thinnest component in the architecture — it constructs a request object and passes it to the rate limiter. The same request object is produced whether the source is a CLI argument or a webhook payload. Adding the webhook adapter later is a one-file change.

### 11.8 Python rule functions for admission

**Decision adopted:** Admission rules as Python functions with YAML configuration, instead of OPA/Rego.

**Rationale:** OPA adds a running server or embedded library dependency. The admission decision surface is small and well-defined: six rules (§9.2) producing four outcomes. Python functions produce identical decisions and identical audit output. The YAML policy configuration format is the same regardless of whether the engine is Python or Rego. Migrating to OPA later is a matter of translating the rule functions to Rego — the interface contract does not change.

### 11.9 Behavioral analysis for audit traces (§18.5)

**Decision adopted:** The spec now recommends unsupervised behavioral analysis of agent execution traces as a complement to structured audit events and pre-defined rules.

**Rationale:** External research via Hodoscope (hodoscope.dev) demonstrates that unsupervised methods can discover novel agent misbehavior that pre-defined rules miss. Hodoscope's three-stage pipeline (summarize, embed, density-diff) has already caught real-world attacks that directly validate Citadel's threat model: agents exploiting unsquashed git history (mitigated by §11 immutable source state), agents time-traveling via git logs (mitigated by worktree isolation at base_sha), and agents modifying test assertions instead of fixing code. These discoveries were made without prior knowledge of what to look for — the patterns emerged from population-level statistical comparison. This addresses the residual risks acknowledged in §19.5 where approved endpoints and legitimate operations may be combined in unanticipated ways that no pre-defined rule would catch.

## 12. Target Integration Vision (v0.3, 2026-03-30)

This section records the rationale for Citadel's target integration with GitLab, documented in §27 of the technical specification.

### 12.1 Wrapping DAP flows, not replacing them

**Decision adopted:** Citadel wraps GitLab DAP flows in a zero-trust execution envelope rather than replacing the DAP flow executor.

**Rationale:** A comparison of GitLab DAP's security architecture against Citadel's spec reveals that DAP provides strong agent orchestration, forge integration, and composite identity, but lacks hardware-level isolation, signed task envelopes, dynamic secret brokering, and pre-execution policy admission. Building a competing orchestrator would duplicate GitLab's strengths. Wrapping DAP in Citadel's security envelope addresses the gaps without replacing what works. The integration point is at the runner level: the DAP flow executor launches inside a Citadel sandbox. This positioning is complementary — enterprise customers get GitLab's agent platform with Citadel's zero-trust guarantees.

### 12.2 Full governance artifact bundle on every MR

**Decision adopted:** Every Citadel-generated MR includes a downloadable governance artifact bundle (signed envelope, admission decision, egress log, lease lifecycle, taint status, scan result, behavioral summary, state transitions) plus a summary MR comment.

**Rationale:** Enterprise security teams need cryptographic proof that agent-generated code was executed within governed constraints. The artifact bundle provides chain-of-custody evidence: what task was authorized (signed envelope), what policy approved it (admission decision + policy version), what the agent accessed (egress log), what credentials it used and when they were revoked (lease lifecycle), whether external data influenced the output (taint status), and whether the output contains credentials (scan result). The summary comment makes this accessible to human reviewers; the JSON bundle makes it queryable by compliance tooling.

### 12.3 Interactive review in same sandbox constraints

**Decision adopted:** Human reviewers connect to Citadel-governed GitLab Workspaces via WebIDE and operate under the same sandbox constraints as the autonomous agent — same egress profile, same secret scope, same overlay filesystem, same taint tracking.

**Rationale:** If the reviewer operates in an unconstrained environment, they cannot verify that the agent's output is achievable within the stated constraints. Running the same sandbox proves environmental parity. It also means the reviewer's actions are audit-logged against the MR, creating a complete record of both autonomous and human activity. The Workspace is provisioned via the GitLab Workspaces API with the task's overlay pre-loaded, so the reviewer sees exactly the agent's starting state plus changes.

### 12.4 API-provisioned Workspaces

**Decision adopted:** Citadel provisions GitLab Workspaces via the Workspaces API rather than shipping a static devfile/image.

**Rationale:** Each review session needs task-specific context: the specific overlay (base worktree + agent changes), the specific egress profile, the specific governance artifacts. A static image cannot carry this context. API provisioning lets the orchestrator configure each Workspace dynamically, linking it to the MR and populating it with the exact sandbox state from the completed task. This is a tighter integration that depends on Workspaces API maturity, but the static devfile path remains a fallback for environments where the API is unavailable.

## 13. FieldBox Deployment Lessons (v0.4, 2026-04-14)

This section records lessons learned from the FieldBox project (a deployed, containerized agent harness for field teams) that were incorporated into the Citadel specification. FieldBox was built between April 5-13 2026, shipped v0.3.0, passed 198 automated tests, and was used in real deployment sessions. Its operational pain points directly informed spec changes.

### 13.1 Trap-before-mint ordering (§10.5, §12.5)

**Decision adopted:** The execution daemon MUST register the cleanup/revocation handler BEFORE acquiring any lease or resource (new step 3 in boot sequence).

**Rationale:** FieldBox discovered that if cleanup traps are armed after token minting begins, a Ctrl+C or kill during the minting window leaves credentials acquired but no handler registered to revoke them. The leaked credential persists until TTL expiry. FieldBox's v0.3.0 fix was to move trap registration before the first `op read` call. This ordering eliminates the window entirely and is a zero-cost change.

### 13.2 Two-phase credential model (§12.5)

**Decision adopted:** Secret handling is now explicitly split into Phase 1 (control-plane acquisition using root/refresh credentials) and Phase 2 (sandbox injection of the resulting short-lived token).

**Rationale:** FieldBox's architecture separates the host launcher (which holds 1Password vault access and OAuth refresh tokens) from the container (which receives only short-lived access tokens). This separation proved load-bearing: when FieldBox's Glean OAuth refresh token was accidentally exposed in a container env var during development, the two-phase model made the fix obvious. The spec previously stated the rule ("no refresh token may enter a sandbox") but did not structurally distinguish the two phases, making it possible for an implementer to conflate them.

### 13.3 Revocation failure handling (§12.3)

**Decision adopted:** If lease revocation fails, the daemon records the failure, emits `secret.revocation_failed`, retries with backoff, and falls back to TTL expiry.

**Rationale:** FieldBox hit 1Password write failures during token rotation (network timeouts, biometric prompt expiry). The only safe fallback was writing a plaintext rescue file to disk — acknowledged security debt. Citadel avoids this by relying on the hard maximum lifetime as the safety net. The spec now makes this failure path explicit rather than leaving it to implementer discretion. The `revocation_pending` state in the store ensures no failed revocation is silently forgotten.

### 13.4 Three-layer cleanup (§17.5)

**Decision adopted:** Cleanup depends on three independent mechanisms: container runtime auto-destroy, daemon-level trap handlers, and lease TTL expiry. The cleanup controller is a fourth reconciliation layer.

**Rationale:** FieldBox uses `podman run --rm` (container destroyed on exit), shell trap handlers (token rotation on any exit path), and natural TTL expiry (Google tokens expire in 60 min regardless). When FieldBox's 1Password integration hit a 19-minute timeout in Session 3, the TTL safety net ensured leaked tokens expired within their window. Single-mechanism cleanup is brittle; FieldBox proved that layered, independent cleanup mechanisms are essential.

### 13.5 Profile set composition (§9.0.1)

**Decision adopted:** A profile set is the named composition of runtime + secret + egress + forge profiles. The admission controller validates compatibility across all four.

**Rationale:** FieldBox's mode system (Research, Prep, CRM, Content, Demo, Infra) is exactly this concept: each mode bundles a specific set of credentials, tools, and capabilities. Research mode gets read-only GitLab + Glean; CRM mode gets read-write GitLab + Salesforce + Google + Glean. The launcher enforces the credential matrix — not the AI. Citadel's spec previously had four independent profile dimensions with no concept of a named, validated composition. FieldBox showed that operators think in tiers ("this is a read-only task" or "this needs forge write"), not in four-dimensional profile space.

### 13.6 Session envelope artifact (§18.6)

**Decision adopted:** The execution daemon produces a single consolidated session envelope artifact per task execution, containing the full lifecycle record.

**Rationale:** FieldBox's `script(1)` wrapper captures every tool call and response as a session log. This flight recorder pattern proved essential for debugging (Session 3's 19-minute credential gap was diagnosed from the session log) and for compliance review (the hackathon submission included session envelopes as evidence). Individual audit events are necessary for real-time monitoring but insufficient for post-incident reconstruction. The session envelope is the unit that an auditor reviews.

### 13.7 Preflight validation (§22.3)

**Decision adopted:** `citadel preflight` validates operational readiness without executing a task or mutating state.

**Rationale:** FieldBox's `--check` and `--check --deep` commands catch configuration drift before a session starts. In deployment, users who skipped preflight hit errors 5-10 minutes into a session (expired SFDC auth, stale Glean refresh token, missing container image). The cost of preflight is seconds; the cost of mid-session failure is a wasted minting cycle plus confused error messages. Critical caveat from FieldBox: Glean's OAuth preflight check consumes the refresh token, mutating state. Citadel's preflight MUST NOT mutate state — this is now an explicit spec requirement.

### 13.8 Concrete log redaction patterns (§18.2)

**Decision adopted:** Log redaction SHALL match specific credential patterns (Bearer headers, high-entropy strings, private key headers, connection strings). Terminal escape sequences SHALL be stripped.

**Rationale:** FieldBox's log redaction evolved through four iterations. The initial `sed` for Bearer tokens missed base64-encoded API keys. Adding high-entropy detection caught those. ANSI terminal escape stripping required a comprehensive regex covering CSI, OSC (with BEL, ST, and bare-backslash terminators), kitty keyboard protocol, charset switches, bracketed paste mode, and synchronized update sequences. Saying "redact secret values" without specifying patterns leaves each implementer to rediscover these edge cases.

### 13.9 Container image scanning (§19.1)

**Decision adopted:** Container base images used for sandbox provisioning MUST undergo vulnerability scanning. Critical CVEs gate deployment.

**Rationale:** FieldBox's first container scan (v0.2.4) on `node:22-slim` found 14 critical and 86 high CVEs, mostly in the base image's system libraries. For a zero-trust runtime, the execution environment itself is attack surface. Citadel was silent on this. The spec now requires scanning and gating to prevent known-vulnerable sandbox images from being used in production.

### 13.10 Nested sandbox limitation (§19.5)

**Decision adopted:** Agent runtimes with built-in sandboxing (e.g., bubblewrap) may have their sandbox disabled when Citadel provides equivalent isolation. This is a documented residual risk.

**Rationale:** FieldBox uses GitLab Duo CLI, which has a built-in bubblewrap sandbox. Bubblewrap requires suid binaries not present in slim container images. FieldBox disabled it (`dangerouslySkipPermissions: true`), relying on container-level isolation (read-only rootfs, cap-drop ALL, no-new-privileges). This is acknowledged security debt in FieldBox's roadmap. Citadel should anticipate this conflict and make the tradeoff explicit rather than letting implementers discover it during deployment.

### 13.11 Dry-run admission (§22.4)

**Decision adopted:** Admission supports dry-run mode that evaluates policy without creating envelopes or modifying state.

**Rationale:** FieldBox's `--dry-run` flag (shows the podman command without executing) proved essential for CI testing, debugging credential issues, and validating mode configuration. The same principle applies to Citadel's admission controller: operators need to test policy changes against real routing decisions without triggering the full execution pipeline.
