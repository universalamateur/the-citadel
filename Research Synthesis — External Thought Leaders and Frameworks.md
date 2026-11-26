# Research Synthesis — External Thought Leaders and Frameworks

Date: 2026-03-26
Status: Input for spec enrichment
Purpose: Findings from parallel research across five domains, used to identify gaps and improvements in The Citadel Technical Specification v0.1-draft.

---

## 1. Simon Willison — The Lethal Trifecta

**Source:** simonwillison.net/guides/agentic-engineering-patterns, "The lethal trifecta for AI agents" (newsletter)

Willison identifies three conditions that, when present simultaneously, create catastrophically compounding risk:

1. **Access to sensitive data** — credentials, tokens, confidential documents
2. **Exposure to untrusted content** — web pages, emails, user input, external API responses, repository content
3. **Ability to communicate externally** — email, messaging, HTTP calls, API writes

His core principle: *assume the model is untrusted; never let a model execute shell commands or database queries directly without a hard boundary.*

**Taint tracking insight:** treat "exposure to untrusted content" as a *taint event*. Once a task's execution context has been tainted (i.e., has processed untrusted content), any action with exfiltration potential should be blocked or require elevated approval.

### Citadel coverage
- Factor 1 (sensitive data): covered — tmpfs-only secrets, task-scoped leases
- Factor 2 (untrusted content exposure): partially covered — sandbox isolation contains the blast radius, but there is no *explicit taint tracking model* once an agent processes external content
- Factor 3 (external communication): covered — default-deny egress, proxy-enforced hostname allowlists

### Gap: No explicit taint model
Citadel isolates execution but does not specify what happens when a task reads from an approved external endpoint and then attempts further write or forge actions. A taint propagation rule would strengthen this: tasks that have read from external sources SHOULD require an additional approval step before forge push, or SHOULD be automatically downgraded to a read-only egress profile for any subsequent sub-tasks.

---

## 2. OWASP LLM Top 10 (2025)

**Source:** owasp.org/www-project-top-10-for-large-language-model-applications

| ID | Name | Citadel Status | Notes |
|----|------|---------------|-------|
| LLM01 | Prompt Injection | Partial | Sandbox isolation limits blast radius, but no explicit anti-injection control at the model boundary. Spec correctly disclaims model alignment as out of scope. |
| LLM02 | Sensitive Information Disclosure | Covered | tmpfs-only injection, no durable secret logging, redaction rules in log requirements. |
| LLM03 | Supply Chain Vulnerabilities | Partial | Egress allowlists restrict which registries are reachable. Package integrity (signing, SBOMs) is not addressed. |
| LLM04 | Data and Model Poisoning | Not addressed | Out of scope for runtime architecture. |
| LLM05 | Improper Output Handling | Partial | Patch is extracted from overlay diff. No specification for artifact scanning before forge submission (e.g., secret scanning on the output patch). |
| LLM06 | Excessive Agency | Covered | Admission controller, signed envelopes, forge review gates, no auto-merge. |
| LLM07 | System Prompt Leakage | Not addressed | Out of scope — runtime concern, not Citadel's layer. |
| LLM08 | Vector and Embedding Weaknesses | Not applicable | Coding agent runtime, not RAG. |
| LLM09 | Misinformation | Not applicable | |
| LLM10 | Unbounded Consumption | Partial | Runtime profiles cap CPU/memory per sandbox. No rate limiting specified at the ingress adapter level. |

### Key gaps from OWASP

**LLM03 — Supply chain:** Citadel declares *which* registries are allowed but does not require artifact integrity. Recommend adding: package signing verification (sigstore/cosign for container images, or equivalent) as an optional admission check and specifying that fetch responses from package registries SHOULD be verified against known-good checksums or SBOMs where available.

**LLM05 — Output handling:** The output patch is treated as clean because it comes from the OverlayFS diff. However, the agent could embed secrets or malicious content in the diff. Recommend adding: a mandatory output artifact scan step before forge push that checks for credential patterns (using tools such as truffleHog or git-secrets) and fails the task if a match is found.

**LLM10 — Unbounded consumption:** Ingress has no rate limiting in the current spec. A single compromised issue trigger could flood the orchestrator. Recommend adding an ingress rate limit and per-repository task quota.

---

## 3. NIST AI RMF (AI 100-1) — Core Function Gaps

**Source:** nist.gov/artificial-intelligence/executive-order-safe-secure-and-trustworthy-artificial-intelligence

The NIST AI RMF defines four core functions: GOVERN, MAP, MEASURE, MANAGE.

| Function | Citadel Coverage | Gap |
|----------|-----------------|-----|
| GOVERN | Good — policy-as-code, CODEOWNERS, explicit accountability via forge | No explicit owner assignment, no documented model documentation requirement for deployed router model |
| MAP | Spec identifies threats, but no formal risk categorization | No risk register or severity tiering for admission decisions |
| MEASURE | Strong audit events, structured logs, retention schedule | No specified metrics for platform health: denial rate, downgrade rate, false positive rate, task success rate |
| MANAGE | Good technical recovery (heartbeat, reap, idempotent cleanup) | No specified human escalation procedure when hard denials spike or when sandbox compromise is suspected |

### Recommended additions

1. **Risk severity tiering:** classify denial codes by severity (informational, warning, critical) and require escalation for critical denials.
2. **Platform health metrics:** define a minimum set of metrics the orchestrator SHALL expose: tasks admitted, tasks denied, tasks downgraded, tasks reaped, leases revoked early, egress denials.
3. **Human escalation procedure:** specify what happens when denial rate exceeds a configurable threshold — e.g., halt new task ingestion and alert a platform owner.

---

## 4. Google SAIF (Secure AI Framework)

**Source:** safety.google/cybersecurity-advancements/saif

Six core principles and their Citadel mapping:

| Principle | Citadel | Gap |
|-----------|---------|-----|
| Expand strong security foundations to AI ecosystem | Covered — zero-trust runtime, short-lived identity, network isolation | — |
| Extend detection and response to AI threat universe | Partial — audit events emitted, but no guidance on SIEM integration or anomaly alerting | No threat detection on egress patterns or unusual task shapes |
| Automate defenses to keep pace with threats | Partial — policy-as-code enables automated policy enforcement | No automated policy testing or regression coverage requirement |
| Harmonize platform-level controls | Covered — consistent profile system across runtime, egress, secrets, forge | — |
| Adapt controls for faster feedback loops | Not addressed | Citadel does not specify how denied tasks surface feedback to the requesting developer/agent |
| Contextualize AI risk in surrounding business processes | Not addressed | Out of scope for v0.1 |

### Recommended additions

1. **Feedback loop on denial:** when a task is denied or downgraded, the forge comment (already required) SHOULD include a human-readable explanation and a reference to the specific profile that would be needed for the task to proceed. This closes the operator feedback loop.
2. **Policy regression tests:** policy-as-code changes SHOULD be accompanied by OPA unit tests (or equivalent) validating denial and approval cases. CI SHOULD fail on policy test failures.

---

## 5. SPIFFE/SPIRE — Workload Identity Upgrade Path

**Source:** spiffe.io, github.com/spiffe/spire

SPIFFE (Secure Production Identity Framework for Everyone) provides cryptographic workload identity using SVIDs (SPIFFE Verifiable Identity Documents). SPIRE is the reference implementation.

**How it would apply to Citadel:**

Instead of the execution daemon generating a service account token and injecting it manually, each sandbox could receive a SPIFFE SVID at boot time. The SVID is scoped to the task ID, is short-lived, and is issued by SPIRE via an attestation plugin that verifies the sandbox is running the expected workload. The SVID then authenticates the sandbox to OpenBao, which issues the task secrets — replacing the manual broker handoff.

**Benefits:**
- Eliminates manual service account management at the daemon layer
- The SVID is cryptographically bound to what is running, not just to a pre-shared credential
- SPIRE + OpenBao integration is documented and production-tested (Vault JWT auth method)
- Aligns with the zero-trust identity model without adding operator complexity

**SPIFFE/SPIRE vs. current Citadel approach:**

| Aspect | Current Citadel | SPIFFE/SPIRE |
|--------|----------------|-------------|
| Identity basis | Service account + task envelope signature | Cryptographic attestation at runtime |
| Operator burden | Manual service account provisioning | SPIRE agent auto-attests via kernel/hypervisor |
| Token lifetime | Control-plane controlled, short-lived | Automatic SVID rotation, configurable TTL |
| OpenBao integration | Manual broker call | Native JWT auth method |

**Recommendation:** Treat SPIFFE/SPIRE as the *preferred production identity path* and document the current service account approach as the *compatibility path* for environments without SPIRE. This is an additive change to the spec.

---

## 6. GitLab OIDC — Simplifying Forge Credentials

GitLab supports OIDC-based workload identity for CI/CD pipelines. A task running inside Citadel could request a short-lived OIDC token from GitLab using a scoped JWT instead of a static PAT or service account.

**How it works:**
1. The orchestrator (or forge adapter) calls the GitLab OIDC endpoint with the task identity.
2. GitLab issues a short-lived JWT scoped to a specific project, ref, and permission set.
3. The JWT is injected into the sandbox tmpfs and used in place of a PAT.
4. The JWT expires when the task ends — no revocation step needed.

**Benefit:** removes the dependency on a separately-managed service account for forge operations in GitLab deployments. The task-scoped JWT is natively issued and natively revocable by GitLab. OpenBao is then responsible only for non-forge secrets (database, cloud provider, etc.).

**Recommendation:** Add GitLab OIDC as the preferred `forge-write` secret profile implementation for GitLab deployments. Keep OpenBao for non-forge dynamic secrets.

---

## 7. Policy-as-Code — OPA vs. Cedar vs. YAML profiles

**Sources:** Research searches returned OPA docs, Styra production guidance, Cedar policy language (aws.github.io/cedar)

### Current Citadel model

Citadel uses OPA/Rego for admission and downgrade logic (`policies/admission/main.rego`), with YAML profiles as the human-authored surface. This is the right split, but Rego introduces cognitive overhead for operators who aren't OPA experts.

### Cedar (AWS)

Amazon Cedar is a purpose-built authorization policy language designed to be:
- Formally verified (policies have provable semantics)
- Human-readable: `permit(principal, action, resource) when { condition };`
- Faster to evaluate than Rego for authorization decisions
- Ideal for `is this task allowed to do this?` decisions

Cedar is simpler for the admission decision use case than Rego. However, it requires a Cedar policy engine runtime, which is less widely deployed than OPA.

### Recommendation

**Keep the YAML profile system as the primary authoring surface** — this is already KISS, reviewable by humans, and governs via CODEOWNERS. The Rego/Cedar choice is an *implementation detail* that operators don't touch.

Add one improvement: the admission controller SHOULD expose a `citadel policy check` CLI command that takes a routing decision JSON and prints the admission outcome with the policy rule that matched. This makes the policy layer testable without requiring OPA/Rego expertise.

---

## 8. KISS UX Patterns — From Production Systems

### GitHub Actions environments

Key design decision: **secrets are not accessible until after approval gates pass**. The gate executes before runner assignment — the runner never starts until the gate clears. This matches Citadel's "admission before execution" model but gives a concrete YAML authoring pattern:

```yaml
jobs:
  deploy:
    environment: production  # single field triggers all protection rules
```

**Lesson for Citadel:** the simplest possible task trigger should be a single field: `citadel_profile: default`. All safe defaults flow from that. Complex overrides are available but not required.

### Atlantis (Terraform PR automation)

Atlantis gives operators a **comment-driven trigger model** where `atlantis plan` shows a diff before `atlantis apply` executes it. There is always a visible intermediate state.

**Lesson for Citadel:** every task SHOULD have a visible intermediate state that operators can inspect before execution proceeds. The routing decision (pre-admission) and the canonical task envelope (post-admission) are already this intermediate state — they should be surfaced in the forge comment as a human-readable summary before the sandbox starts.

### E2B (Cloud sandboxes for AI agents)

E2B Build System 2.0 eliminated Dockerfiles and config files — just run a script. `const sandbox = await Sandbox.create()` with ~150ms startup.

**Lesson for Citadel:** the developer/operator facing interface should require zero Dockerfile knowledge. Runtime profiles should be self-contained named presets. For common cases, `runtime_profile_ref: default` with no other fields required is the target UX.

### Simon Willison — taint model for KISS safety

The taint trifecta insight is actionable without complex implementation: a simple boolean `is_tainted` flag on the task context, set when the task reads from any non-forge external endpoint. If `is_tainted == true`, forge push is automatically downgraded to forge-read (MR comment only) unless an explicit approval overrides it.

This is a single additional admission downgrade rule — one line of policy, high value.

---

## Summary of Recommended Spec Additions

| # | Area | Type | Priority |
|---|------|------|----------|
| 1 | Taint tracking after external read | New section (§19 enhancement) | High |
| 2 | Output artifact scan before forge push | New requirement (§11 enhancement) | High |
| 3 | Ingress rate limiting and per-repo quota | New requirement (§6 ingress) | High |
| 4 | Platform health metrics (min set) | New section (§18 enhancement) | Medium |
| 5 | Human escalation on denial spike | New requirement (§16 enhancement) | Medium |
| 6 | SPIFFE/SPIRE as preferred identity path | New section (§12 or §15 enhancement) | Medium |
| 7 | GitLab OIDC as preferred forge credential | Enhancement (§15) | Medium |
| 8 | `citadel policy check` CLI command | New requirement (§9 enhancement) | Medium |
| 9 | Pre-forge denial feedback with profile reference | Enhancement (§16) | Medium |
| 10 | Policy regression tests required in CI | New requirement (§9 enhancement) | Low |
| 11 | Package signing/SBOM as optional admission check | New optional section (§10 enhancement) | Low |
| 12 | Risk severity tiering for denial codes | Enhancement (§16) | Low |
