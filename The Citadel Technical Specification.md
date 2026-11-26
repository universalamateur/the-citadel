# The Citadel Technical Specification

Version: 0.4-draft
Date: 2026-04-14
Status: Draft for implementation — enriched with FieldBox deployment lessons and operational hardening
Audience: Platform Engineering, DevSecOps, Security Architecture, AI Infrastructure

## 1. Purpose

The Citadel is a zero-trust runtime and control plane for autonomous, asynchronous coding agents. It is designed to execute untrusted agent workflows with strict containment, short-lived identity, immutable source handling, default-deny networking, and forge-native human review gates.

This specification defines the production target architecture, normative control boundaries, policy model, runtime lifecycle, and operational defaults for The Citadel.

This architecture directly addresses what Willison and Fowler identify as the *lethal trifecta* for AI agents: access to sensitive data, exposure to untrusted content, and the ability to communicate externally. All three must be simultaneously present for catastrophic compromise. Citadel's layered controls are designed to break at least two of the three legs in every task execution path.

## 2. Scope

This specification covers:

- control plane and execution plane architecture
- workload isolation profiles
- policy-as-code and governance model
- source state handling with Git worktrees and OverlayFS
- secret brokering, lease renewal, and revocation
- network egress control and DNS handling
- semantic routing and sub-agent orchestration
- forge integration via service accounts, short-lived tokens, and `glab`
- denial, downgrade, approval, and audit behavior
- failure recovery, heartbeat, and sandbox reaping
- observability, auditability, and minimum retention requirements

This specification does not attempt to solve:

- model alignment or prompt safety as a primary trust control
- automatic merge of agent-authored changes into protected branches
- full endpoint security of developer laptops
- generalized internet browsing for agent tasks outside approved policy

## 3. Design Principles

The Citadel SHALL be built around the following principles:

1. Agent outputs are untrusted by default.
2. Policy enforcement MUST live below prompts and agent instructions.
3. Secrets MUST be task-scoped, lease-bound, and memory-resident only.
4. Base repository state MUST remain immutable during task execution.
5. Network egress MUST be denied by default and explicitly declared as code.
6. Routing decisions MUST be advisory until admitted by policy.
7. Human review MUST be enforced structurally by the forge, not by chat convention.
8. Cleanup and revocation MUST be idempotent and crash-safe.

## 4. Terms

- **Router**: The local lightweight model that classifies work and proposes a task shape.
- **Routing Decision**: Untrusted structured output emitted by the router.
- **Admission Controller**: Policy engine that validates or transforms a routing decision.
- **Canonical Task Envelope**: The signed task description accepted by policy and executable by the runtime.
- **Execution Daemon**: Node-local component that provisions, monitors, and tears down sandboxes.
- **Sandbox**: The isolated runtime environment for one task or sub-task.
- **Lease**: A short-lived credential issued by OpenBao or an equivalent broker.
- **Egress Profile**: Repo-governed declaration of permitted outbound destinations.
- **Secret Profile**: Repo-governed declaration of secrets and scopes a task may request.
- **Runtime Profile**: Repo-governed declaration of the required isolation class and resource limits.

## 5. Target Deployment Model

The Citadel SHALL support two deployment modes:

### 5.1 Local Engineering Mode

- single control-plane instance
- single execution node
- SQLite MAY be used for local development only
- rootless containers or gVisor MAY be used where Firecracker is unavailable
- intended for platform development and local validation, not production trust guarantees

### 5.2 Production Mode

- Linux-based control plane and Linux-based execution nodes
- Postgres as the authoritative state store
- OpenBao as the authoritative lease broker
- Firecracker as the default sandbox runtime for untrusted code execution
- gVisor MAY be used for low-risk read-only or compute-bound profiles
- rootless containers MAY be used only for explicitly approved lower-assurance profiles

## 6. High-Level Architecture

The Citadel consists of the following components:

1. **Ingress Adapter**
   - accepts work from issue webhooks, MR comments, schedules, API calls, CLI invocations, or internal queue producers
   - MUST enforce per-repository task quotas and global ingress rate limits to prevent queue flooding

### 6.1 Ingress Rate Limiting

The ingress adapter SHALL implement a token bucket rate limiter per repository:

- **Bucket capacity**: 10 tokens (configurable per repository)
- **Refill rate**: 10 tokens per minute (configurable)
- **Algorithm**: on each incoming request, refill tokens based on elapsed time since last check, then consume one token; if no tokens remain, reject immediately

When the rate limit is exceeded:

- The request SHALL be rejected with policy code `RATE_LIMIT_EXCEEDED`
- An `ingress.rate_limited` audit event SHALL be emitted with repository, requester, and current bucket state
- If the request is forge-linked, a forge comment SHALL be posted indicating the rate limit was hit

For local engineering mode (MVP), the token bucket MAY be implemented as an in-memory dictionary keyed by repository path. For production mode, the token bucket SHOULD use a shared store (Redis or equivalent) to enforce limits across multiple ingress adapter instances.

If the `tasks_denied_total` rate for `RATE_LIMIT_EXCEEDED` exceeds a configurable threshold (default: 50 denials per repository per hour), the platform SHOULD emit an operator alert and MAY pause ingestion for that repository pending review.

2. **Semantic Router**
   - local model such as Llama 3 8B classifying intent and proposing task structure

3. **Admission Controller**
   - validates routing decisions against policy-as-code
   - may accept, reject, downgrade, or route to approval

4. **Orchestrator**
   - persists accepted work
   - builds the canonical task envelope
   - signs the envelope
   - schedules sandboxes and tracks workflow state

5. **Execution Daemon**
   - provisions worktrees, OverlayFS layers, tmpfs mounts, runtime namespace, proxy connectivity, and token injection
   - sends heartbeats and completion events

6. **Secret Broker**
   - acquires and renews short-lived leases from OpenBao
   - writes only task-scoped credentials to task tmpfs

7. **Policy Egress Proxy**
   - resolves DNS on behalf of sandboxes
   - enforces hostname allowlists, port restrictions, and transfer logging

8. **Forge Adapter**
   - standardizes service account identity, branch naming, MR creation, comments, and pipeline triggers
   - MAY be exercised through `glab` inside the sandbox using task-scoped credentials

9. **State Store**
   - durable store for jobs, sandboxes, leases, decisions, approvals, and audit linkage

10. **Audit and Telemetry Pipeline**
    - structured event sink for all task lifecycle, denial, egress, and cleanup actions

## 7. Trust Boundaries

The architecture SHALL enforce these boundaries:

### 7.1 Router Boundary

The router is not trusted to launch work directly. It MAY only emit a routing decision.

### 7.2 Admission Boundary

The admission controller is the first authoritative gate. It SHALL:

- validate schema
- map requested profiles to allowed policy references
- deny raw runtime flags or arbitrary command surfaces
- attach policy version metadata
- either reject, downgrade, or approve

### 7.3 Execution Boundary

The execution daemon SHALL only accept canonical task envelopes signed by the orchestrator. It MUST reject unsigned or malformed envelopes.

### 7.4 Sandbox Boundary

The sandbox SHALL not be trusted with:

- long-lived credentials
- unrestricted network
- host filesystem write access
- the ability to self-modify runtime policy

## 8. Canonical Task Model

### 8.1 Routing Decision

The semantic router SHALL emit a structured, non-authoritative `RoutingDecision`.

Minimum fields:

```json
{
  "request_id": "req_01HV...",
  "intent": "implement_bugfix",
  "agent_topology": ["implementer", "security-review", "test"],
  "runtime_profile_ref": "firecracker-default",
  "egress_profile_ref": "forge-and-packages",
  "secret_profile_ref": "forge-write",
  "source_ref": {
    "repo": "group/project",
    "git_ref": "refs/heads/main"
  },
  "expected_outputs": ["patch", "test-report", "mr-note"],
  "timeout_seconds": 1800,
  "confidence": 0.86
}
```

### 8.2 Canonical Task Envelope

The orchestrator SHALL transform the admitted decision into a canonical, signed `TaskEnvelope`.

Minimum fields:

```json
{
  "task_id": "task_01HV...",
  "request_id": "req_01HV...",
  "router_decision_hash": "sha256:...",
  "policy_version": "git:abc1234",
  "agent_topology": ["implementer", "security-review", "test"],
  "runtime_profile_ref": "firecracker-default",
  "egress_profile_ref": "forge-and-packages",
  "secret_profile_ref": "forge-write",
  "forge_profile_ref": "gitlab-service-account-standard",
  "resource_class": "medium",
  "timeout_seconds": 1800,
  "heartbeat_ttl_seconds": 60,
  "source": {
    "repo": "group/project",
    "base_ref": "refs/heads/main",
    "base_sha": "abc123..."
  },
  "approval_mode": "auto",
  "expected_outputs": ["patch", "test-report", "mr-note"],
  "admission_actions": [],
  "signature": {
    "alg": "Ed25519",
    "kid": "orchestrator-1",
    "sig": "..."
  }
}
```

### 8.2.1 Envelope Signature Specification

The `signature` field SHALL be computed as follows:

1. Construct the envelope with all fields except `signature`
2. Serialize the envelope as canonical JSON per RFC 8785 (JSON Canonicalization Scheme): sorted keys, no whitespace, deterministic number formatting
3. Compute the Ed25519 signature over the canonical JSON bytes using the orchestrator's signing key
4. Set `signature.alg` to `"Ed25519"`
5. Set `signature.kid` to the hex-encoded SHA-256 hash of the Ed25519 public key bytes
6. Set `signature.sig` to the base64-encoded signature bytes

The execution daemon SHALL verify the signature by:

1. Extracting and removing the `signature` field from the envelope
2. Serializing the remaining fields as canonical JSON per RFC 8785
3. Looking up the public key by `kid` from its configured key store
4. Verifying the Ed25519 signature over the canonical JSON bytes
5. Rejecting the envelope if any step fails

Key management:

- The orchestrator SHALL generate an Ed25519 key pair at first startup if none exists
- For MVP and local engineering mode, the public key MAY be distributed as a file path in the execution daemon's configuration
- For production mode, the key SHOULD be distributed via SPIFFE-issued SVIDs or a dedicated key distribution service
- Key rotation: the orchestrator MAY maintain multiple active key pairs; the `kid` field determines which key to use for verification; old keys SHOULD be retained for a configurable grace period after rotation

### 8.3 Admission Rules

The canonical task envelope SHALL only carry references to governed profiles. It MUST NOT carry:

- raw `docker run` arguments
- arbitrary mount targets
- arbitrary secret names
- arbitrary CIDR blocks or hostnames
- ad hoc permission overrides outside approved policy files

## 9. Policy-As-Code Model

The Citadel configuration SHALL live in a Git repository and follow existing repository governance such as merge request review, CODEOWNERS, branch protection, and CI validation.

Recommended repository layout:

```text
citadel/
  schemas/
    task-envelope.schema.json
    routing-decision.schema.json
  profiles/
    runtime/
      firecracker-default.yaml
      gvisor-readonly.yaml
      rootless-dev.yaml
    egress/
      forge-only.yaml
      forge-and-packages.yaml
      readonly-none.yaml
    secrets/
      forge-read.yaml
      forge-write.yaml
      forge-write-and-registry-read.yaml
    forge/
      gitlab-service-account-standard.yaml
  policies/
    admission/
      main.rego
    downgrade/
      main.rego
  commands/
    allowed-hosts.lock
  templates/
    mr-comment.md
```

Policy changes MUST be versioned and the resolved policy version MUST be attached to every task and audit event.

### 9.0.1 Profile Set Composition

A **profile set** is the composition of exactly one runtime profile, one secret profile, one egress profile, and one forge profile. The task envelope (§8.2) carries references to all four.

Profile sets SHOULD be defined as named combinations in the policy repository:

```yaml
version: 1
name: read-only-audit
description: Read-only security review with no egress and no write credentials
runtime_profile: gvisor-readonly
egress_profile: forge-only
secret_profile: forge-read
forge_profile: gitlab-service-account-standard
```

The admission controller SHALL validate profile set compatibility during admission (§9.2):

1. A `readonly` runtime class MUST NOT be paired with a secret profile that includes write capabilities. Deny with code `INCOMPATIBLE_PROFILE_SET`.
2. An egress profile that includes non-forge targets MUST NOT be paired with a secret profile that includes forge write capabilities unless the task carries explicit human approval. Downgrade per Rule 5 (§9.2).
3. A profile set that does not match any named combination MAY still be admitted if all individual profiles are valid and all compatibility checks pass.

Named profile sets simplify policy authoring and audit: operators define graduated capability tiers (e.g., `read-only-audit`, `forge-write-standard`, `forge-write-with-packages`) rather than reasoning about four independent profile dimensions per task.

### 9.1 Policy Engine

For production deployments, the admission and downgrade policies SHOULD be authored in OPA/Rego. For local engineering mode and MVP prototyping, the policies MAY be implemented as rule functions in the host language with equivalent decision semantics.

Regardless of implementation, all policy decisions MUST produce the same four outcomes (`approved`, `approved_with_downgrade`, `pending_approval`, `denied`) and the same structured audit output.

### 9.2 Admission Rule Examples

The admission controller SHALL evaluate the following minimum rule set. Each rule takes a `RoutingDecision` and the resolved profile set as input and returns an admission outcome with a policy code.

**Rule 1: Profile reference validation**

All profile references (`runtime_profile_ref`, `egress_profile_ref`, `secret_profile_ref`) MUST resolve to a defined profile in the policy repository. If any reference is undefined, deny with code `UNKNOWN_PROFILE_REF`.

**Rule 2: Confidence threshold**

If the routing decision's `confidence` score is below a configurable threshold (default: 0.5), deny with code `LOW_CONFIDENCE`. This prevents the router from scheduling work it is uncertain about.

**Rule 3: Timeout limit**

If `timeout_seconds` exceeds the maximum allowed by the runtime profile (default: 7200), deny with code `TIMEOUT_EXCEEDS_LIMIT`.

**Rule 4: Read-only egress downgrade**

If the intent is classified as read-only (e.g., `security_review`, `code_analysis`, `documentation_review`) and the requested egress profile allows package registry access, downgrade the egress profile to `forge-only` with code `EGRESS_DOWNGRADE_READONLY_INTENT`.

**Rule 5: Taint-aware forge downgrade**

If the egress profile includes any non-forge target and the secret profile includes forge write capabilities, downgrade the secret profile to `forge-read` with code `TAINT_PREEMPTIVE_DOWNGRADE`. This prevents the trifecta condition (external read + forge write + secrets) from being possible without human approval.

**Rule 6: Protected branch guard**

If the routing decision's `source_ref` targets a protected branch pattern (configurable, default: `main`, `master`, `release/*`) and the intent involves write operations, deny with code `FORGE_PUSH_PROTECTED_REF`.

Example admission policy configuration:

```yaml
version: 1
name: default-admission
rules:
  confidence_threshold: 0.5
  max_timeout_seconds: 7200
  protected_branch_patterns:
    - "main"
    - "master"
    - "release/*"
  readonly_intents:
    - "security_review"
    - "code_analysis"
    - "documentation_review"
    - "dependency_audit"
```

## 10. Compute Isolation

### 10.1 Runtime Classes

The Citadel SHALL support three runtime classes:

1. **Firecracker**
   - default for all untrusted code execution
   - required for write-capable or secret-bearing workloads in production

2. **gVisor**
   - allowed for read-only, compute-heavy, or lower-risk workloads
   - not the default for mutable implementation tasks

3. **Rootless Containers**
   - local engineering and explicitly approved lower-assurance profiles only
   - not sufficient for production zero-trust guarantees

### 10.2 Runtime Profile Requirements

Every runtime profile MUST define:

- runtime class
- CPU and memory limits
- filesystem mounts
- tmpfs size
- max process count
- syscall/capability restrictions
- hard timeout
- whether nested container execution is allowed

Example:

```yaml
version: 1
name: firecracker-default
runtime: firecracker
cpu: "2"
memory_mb: 4096
pids_limit: 512
read_only_root: true
tmpfs:
  - path: /run/citadel
    size_mb: 32
  - path: /tmp
    size_mb: 512
capabilities: []
hard_timeout_seconds: 1800
allow_nested_container: false
```

### 10.3 Host Protection

Production sandboxes MUST:

- run with a read-only root filesystem unless task requirements explicitly need writable scratch
- use dedicated ephemeral scratch volumes or tmpfs for writable paths
- drop all unnecessary Linux capabilities
- run as a non-root workload user inside the sandbox
- prohibit host Docker socket mounting

### 10.4 Sandbox Lifecycle State Machine

Every sandbox SHALL progress through the following states:

```
PENDING → PROVISIONING → READY → RUNNING → DRAINING → STOPPED → CLEANED
```

| State | Owner | Description | Timeout |
|-------|-------|-------------|---------|
| PENDING | Orchestrator | Envelope signed, sandbox not yet requested | 60 seconds |
| PROVISIONING | Execution Daemon | Worktree, overlay, tmpfs, container being created | 120 seconds |
| READY | Execution Daemon | All mounts verified, secrets injected, container ready to start | 30 seconds |
| RUNNING | Execution Daemon | Task executing inside sandbox, heartbeat active | `timeout_seconds` from envelope |
| DRAINING | Execution Daemon | Task complete or timed out, extracting artifacts and logs | 60 seconds |
| STOPPED | Execution Daemon | Container stopped, artifacts captured, awaiting cleanup | 30 seconds |
| CLEANED | Cleanup Controller | Leases revoked, mounts removed, container destroyed | Terminal |

Allowed transitions:

- `PENDING → PROVISIONING`: execution daemon accepts the envelope
- `PROVISIONING → READY`: all pre-start checks pass
- `PROVISIONING → STOPPED`: provisioning fails (rollback mounts, skip DRAINING)
- `READY → RUNNING`: container started, first heartbeat sent
- `RUNNING → DRAINING`: task exits, timeout fires, or heartbeat expires
- `DRAINING → STOPPED`: artifacts extracted or extraction timeout reached
- `STOPPED → CLEANED`: cleanup controller completes teardown

Any state except CLEANED MAY transition to STOPPED on unrecoverable failure. The cleanup controller SHALL then transition STOPPED to CLEANED.

If a state timeout expires, the execution daemon SHALL force the transition to the next downstream state. If the sandbox is in RUNNING and the heartbeat TTL expires, the transition SHALL be RUNNING → DRAINING.

### 10.5 Execution Daemon Boot Sequence

When the execution daemon receives a signed task envelope, it SHALL execute the following steps in order:

1. **Verify envelope signature** — reject if signature is invalid or key ID is unknown
2. **Transition to PROVISIONING** — persist state
3. **Register cleanup handler** — arm the teardown handler (lease revocation, mount cleanup, container destruction) BEFORE any resources are acquired. This ensures that if the daemon is interrupted at any subsequent step, all acquired resources are released. The handler MUST be registered before step 4.
4. **Create Git worktree** at `source.base_sha` from `source.repo`
5. **Set up source overlay**:
   - Linux: mount worktree as OverlayFS `lowerdir`, create ephemeral `upperdir` and `workdir`
   - Non-Linux (local engineering mode): create a copy-on-write clone of the worktree directory, make the original read-only
6. **Create tmpfs mounts** for secrets (`/run/citadel/secrets`) and scratch (`/tmp`)
7. **Provision container** with overlay mount at `/workspace`, tmpfs mounts, resource limits from runtime profile
8. **Configure egress proxy** — load task's egress profile into the proxy, assign task-scoped proxy rules
9. **Request secrets from broker** — present task ID and secret profile to the secret broker
10. **Inject secrets into tmpfs** — write lease-bound credentials to `/run/citadel/secrets/`
11. **Transition to READY** — persist state, verify all mounts and secrets are healthy
12. **Start container** — begin task execution, transition to RUNNING
13. **Begin heartbeat loop** — send heartbeats at `heartbeat_ttl_seconds / 4` interval

If any step from 4 through 11 fails, the daemon SHALL:

- revoke any leases already acquired
- unmount any filesystems already mounted
- destroy any containers already created
- transition directly to STOPPED
- emit an audit event with the failure reason

## 11. Immutable Source State

### 11.1 Source Preparation

For each task, the execution daemon SHALL:

1. materialize a Git worktree at the requested base SHA or branch
2. mount the worktree as the OverlayFS `lowerdir`
3. create a fresh `upperdir` and `workdir`
4. expose only the merged overlay path to the sandbox

### 11.2 Requirements

- `lowerdir` MUST be read-only
- `upperdir` MUST be task-scoped and ephemeral
- direct writes to the base repository MUST be impossible from the sandbox
- patch extraction MUST be performed from the overlay delta, not from the mutable base worktree

### 11.3 Output Artifacts

At task completion, the daemon SHALL capture:

- unified diff or patch artifact
- changed file manifest
- optional formatted branch commit if policy allows forge push
- task logs and test outputs

### 11.4 Crash Recovery

If the orchestrator fails, the execution daemon SHALL continue to heartbeat. If the heartbeat expires, the sandbox SHALL be reaped and the cleanup controller SHALL:

- revoke all associated leases
- stop or destroy the runtime
- remove the worktree and overlay directories
- mark artifacts as partial if finalization did not complete

Cleanup MUST be idempotent.

## 12. Secret Management

### 12.1 Secret Authority

OpenBao SHALL be the primary runtime lease broker.

Bitwarden SDK MAY be used for operator bootstrap or non-dynamic platform secrets, but such secrets MUST remain in the control plane and MUST NOT be injected directly into task sandboxes as long-lived credentials.

### 12.2 Secret Rules

The Citadel SHALL enforce these rules:

1. No long-lived token may outlive the task that uses it.
2. No refresh token or root credential may enter a sandbox.
3. All task secrets MUST be injected into tmpfs only.
4. All task secrets MUST be tied to a lease ID stored in the state store.
5. Secret values MUST NOT be written to durable logs, disk artifacts, or worktree state.

### 12.3 Lease Lifecycle

Default behavior:

- initial TTL: 15 minutes
- renewal allowed only while heartbeat is healthy
- renewal starts at approximately 70 percent of TTL elapsed
- hard maximum lifetime: 2 hours
- hard revoke on normal exit, timeout, crash, OOM, signal kill, or heartbeat expiry

If lease revocation fails (broker unreachable, network partition, internal error), the execution daemon SHALL:

1. record the failed revocation in the state store with the lease ID and failure reason
2. emit a `secret.revocation_failed` audit event (§18.1)
3. schedule a background retry with exponential backoff (maximum 5 attempts, initial delay 5 seconds)
4. if all retries fail, the lease SHALL expire at its hard maximum lifetime — this is the safety net, not the expected path
5. the state store entry MUST persist with status `revocation_pending` until confirmed revocation or TTL expiry

### 12.4 Secret Profiles

Every task MUST reference a secret profile. Example:

```yaml
version: 1
name: forge-write
leases:
  - name: gitlab_task_token
    audience: gitlab
    capabilities: ["api", "write_repository"]
    ttl_seconds: 900
    renewable: true
    max_lifetime_seconds: 7200
mount:
  path: /run/citadel/secrets
  mode: tmpfs
```

### 12.5 Injection Path

Credential handling operates in two distinct phases with different trust boundaries:

**Phase 1 — Control-Plane Acquisition**: The secret broker authenticates to the upstream credential source (OpenBao, OIDC provider, forge API) using root or refresh credentials. These credentials MUST remain in control-plane memory only and MUST NOT be written to any sandbox-accessible path.

**Phase 2 — Sandbox Injection**: The broker writes only the resulting short-lived, task-scoped credential to sandbox tmpfs. The sandbox MUST NOT have network access to the upstream credential source and MUST NOT be able to request new credentials or extend its own leases.

The execution daemon SHALL register the lease revocation handler BEFORE requesting any lease from the broker (Phase 1). If the daemon process is killed between lease acquisition and handler registration, the lease becomes orphaned until TTL expiry — this ordering eliminates that window.

The secret broker SHALL:

1. register the revocation handler for this task's leases
2. obtain short-lived task-scoped credentials (Phase 1, control plane only)
3. write them into task tmpfs (Phase 2, sandbox injection)
4. update them in place if renewed
5. zeroize memory buffers where practical
6. revoke and unmount on teardown

## 13. Networking and DNS

### 13.1 Default Model

The Citadel SHALL use a default-deny network model.

The recommended KISS implementation is:

- the sandbox has no general outbound network
- the sandbox is allowed to connect only to a local policy egress proxy endpoint
- the proxy performs DNS resolution on behalf of the sandbox
- direct DNS from the sandbox is denied

### 13.2 Why This Model

This model keeps repo-authored hostname rules human-reviewable while avoiding the complexity and brittleness of giving each sandbox independent DNS with dynamic IP pinning.

### 13.3 Egress Profiles

Egress policy SHALL be authored by hostname and port in repo-governed YAML, then compiled into runtime proxy enforcement artifacts.

Example:

```yaml
version: 1
name: forge-and-packages
targets:
  - host: gitlab.example.com
    ports: [443]
    purpose: forge
  - host: registry.npmjs.org
    ports: [443]
    purpose: package-registry
  - host: pypi.org
    ports: [443]
    purpose: package-registry
  - host: files.pythonhosted.org
    ports: [443]
    purpose: package-registry
```

### 13.4 Enforcement

The policy egress proxy MUST:

- permit only declared host and port pairs
- resolve DNS using approved upstream resolvers controlled by the platform
- log destination host, port, task ID, bytes sent, bytes received, and decision result
- deny wildcard internet egress not present in the active profile

Direct sandbox access to:

- external DNS resolvers
- arbitrary TCP destinations
- arbitrary UDP destinations

MUST be blocked.

### 13.5 Optional Defense in Depth

Production deployments MAY add:

- nftables or ipset rules
- eBPF telemetry or enforcement
- byte rate limits
- TLS inspection only if organizational policy explicitly permits it

These controls are additive and SHALL not replace the authoritative repo-authored hostname policy.

## 14. Semantic Routing and Sub-Agent Orchestration

### 14.1 Router Role

The semantic router SHALL classify incoming work and propose:

- intent
- required agent topology
- runtime profile reference
- egress profile reference
- secret profile reference
- expected outputs
- timeout and resource hints

### 14.2 Router Constraints

The router MUST NOT:

- call the execution daemon directly
- inject raw runtime flags
- override policy files
- mint secrets
- create network rules dynamically at runtime

### 14.3 Recommended Handoff

The recommended handoff flow is:

1. Router emits `RoutingDecision`
2. Admission controller validates and normalizes it
3. Orchestrator creates `CanonicalTaskEnvelope`
4. Orchestrator signs envelope
5. Execution daemon runs only the signed envelope

This makes the model propose, policy approve, and the daemon execute.

### 14.4 Multi-Agent Tasks

The orchestrator MAY split work into sub-tasks such as:

- `implementer`
- `security-review`
- `test`
- `docs`

Each sub-task SHALL receive its own task envelope and MAY receive narrower profiles than the parent task.

### 14.5 Routing-to-Envelope Transformation

The orchestrator SHALL transform an admitted routing decision into a canonical task envelope using the following algorithm:

1. **Validate** the `RoutingDecision` against its JSON schema; reject if invalid
2. **Resolve profile references**: look up `runtime_profile_ref`, `egress_profile_ref`, `secret_profile_ref` in the policy repository; reject if any reference is undefined
3. **Apply admission rules** (see §9.2): evaluate admission policy against the decision and resolved profiles; the outcome is one of `approved`, `approved_with_downgrade`, `pending_approval`, or `denied`
4. **Handle outcome**:
   - `denied`: emit `task.denied` audit event with policy code, post forge comment if forge-linked, stop
   - `pending_approval`: persist the decision with `PENDING_APPROVAL` status, emit audit event, stop until approval arrives
   - `approved_with_downgrade`: apply downgrade (replace profile refs with safer alternatives), record downgrade actions
   - `approved`: proceed with original profiles
5. **Construct the `TaskEnvelope`**:
   - `task_id`: generate a new ULID
   - `request_id`: copy from routing decision
   - `router_decision_hash`: SHA-256 of the routing decision serialized as canonical JSON (RFC 8785)
   - `policy_version`: current Git commit ref of the policy repository
   - Copy `agent_topology`, resolved profile refs, `source`, `expected_outputs`, `timeout_seconds` from the admitted decision
   - Set `heartbeat_ttl_seconds` from the runtime profile (default 60)
   - Set `approval_mode` based on admission outcome
   - Set `admission_actions` to the list of downgrades applied (empty if none)
6. **Sign the envelope** per §8.2.1
7. **Persist** the signed envelope to the state store with status `ADMITTED`
8. **Emit** `task.admitted` or `task.downgraded` audit event
9. **Schedule** the task for execution by transitioning status to `SCHEDULED`

If any step fails, the orchestrator SHALL emit an audit event with the failure reason and set the task status to `FAILED`.

## 15. Forge Integration

### 15.1 Identity

Preferred order:

1. service account with short-lived workload-issued token
2. scoped PAT only where workload identity is unavailable

Tokens MUST be task-scoped and injected via tmpfs.

### 15.2 Allowed Operations

The forge profile SHALL define what a task may do, for example:

- read issue or MR metadata
- create task branch
- push to task branch only
- create or update MR
- comment on issue or MR
- trigger pipeline

Protected branch writes and merge operations MUST be denied by default.

### 15.3 Branch Strategy

Recommended branch format:

`citadel/<task-type>/<issue-or-request>/<timestamp>`

### 15.4 Human Review

The Citadel MUST rely on standard forge controls:

- protected branches
- CODEOWNERS
- required approvals
- required status checks

Agent-authored changes MUST NOT auto-merge into protected branches.

### 15.5 `glab` Usage

`glab` MAY be used inside the sandbox to perform forge-native workflows, provided that:

- the credential is task-scoped
- the config is stored only in tmpfs
- the token is revoked at task end
- operations outside the active forge profile are denied

## 16. Denials, Downgrades, and Approvals

### 16.1 Decision Types

Every admission decision SHALL be one of:

- `approved`
- `approved_with_downgrade`
- `pending_approval`
- `denied`

### 16.2 Hard Deny Conditions

The platform MUST hard deny:

- unapproved host mounts
- protected branch push attempts
- secret scope requests exceeding profile
- egress targets absent from the active egress profile
- unsigned or tampered task envelopes

### 16.3 Auto-Downgrade

The platform MAY auto-downgrade where a safer profile still satisfies intent, for example:

- write-capable task to read-only analysis
- forge-and-packages egress to forge-only
- broad secret profile to minimal forge-read

All downgrades MUST be recorded in the task envelope and audit log.

### 16.4 Approval Workflow

Privileged escalation beyond baseline policy SHALL enter `pending_approval`.

Approval MAY be satisfied by:

- designated platform approver via API or UI
- forge-based approval comment or label if integrated
- external policy decision service

### 16.5 Required Outputs

Every deny or downgrade SHALL emit:

1. a machine-readable policy code
2. a structured audit event
3. a forge comment or MR note when the task is forge-linked

Example policy codes:

- `EGRESS_HOST_NOT_ALLOWED`
- `SECRET_SCOPE_EXCEEDS_PROFILE`
- `FORGE_PUSH_PROTECTED_REF`
- `UNSIGNED_TASK_ENVELOPE`
- `HOST_MOUNT_NOT_ALLOWED`

## 17. State Management and Recovery

### 17.1 Authoritative Store

Production mode SHALL use Postgres as the authoritative state store.

### 17.2 Required Durable State

The state store MUST persist:

- `job_id`
- `task_id`
- `request_id`
- `correlation_id`
- router decision hash
- policy version
- runtime profile, egress profile, secret profile, forge profile
- sandbox ID and runtime class
- worktree path and overlay paths
- heartbeat timestamps and expiry deadline
- lease IDs and renewal metadata
- branch name, MR ID, and related forge note IDs
- artifact references
- final status, exit reason, and cleanup status

### 17.3 Heartbeat Model

Recommended defaults:

- daemon heartbeat interval: 15 seconds
- task considered stale after: 60 seconds without heartbeat
- janitor sweep interval: 30 seconds

### 17.4 Reap Policy

If heartbeat expiry is reached:

1. mark task as `stale`
2. revoke leases
3. terminate runtime
4. collect remaining logs if possible
5. clean worktree and overlay paths
6. mark cleanup result

### 17.5 Idempotency and Cleanup Resilience

All cleanup routines MUST be safe to run multiple times.

Cleanup MUST NOT depend solely on the cleanup controller being available. The system SHALL provide three independent cleanup layers:

1. **Container runtime cleanup**: The execution daemon SHALL configure sandbox containers with automatic destruction on exit (e.g., `--rm` or equivalent). This ensures the container is destroyed even if the control plane is unreachable.
2. **Daemon-level cleanup handlers**: The execution daemon SHALL register teardown handlers (§10.5 step 3) that revoke leases, unmount filesystems, and emit audit events on any exit path — normal completion, timeout, signal, or crash.
3. **Lease TTL expiry**: All leases have a hard maximum lifetime (§12.3). Even if both the daemon and cleanup controller fail, credentials expire within their TTL window.

The cleanup controller provides a fourth reconciliation layer: it scans for sandboxes in STOPPED state, confirms all leases are revoked, all mounts are removed, and transitions to CLEANED. This layer catches any resources that escaped the first three layers.

Re-running cleanup on a task in STOPPED state SHALL produce the same result regardless of which prior cleanup layers have already executed.

### 17.6 State Store Schema

The state store SHALL implement the following logical schema. Column types are given in Postgres notation; local engineering mode MAY use SQLite equivalents.

**tasks**

```sql
CREATE TABLE tasks (
  task_id         TEXT PRIMARY KEY,        -- ULID
  request_id      TEXT NOT NULL,
  correlation_id  TEXT NOT NULL,
  router_decision_hash TEXT NOT NULL,      -- sha256 of canonical JSON
  policy_version  TEXT NOT NULL,           -- git commit ref
  intent          TEXT NOT NULL,
  agent_topology  JSONB NOT NULL,          -- ["implementer", "test"]
  runtime_profile TEXT NOT NULL,
  egress_profile  TEXT NOT NULL,
  secret_profile  TEXT NOT NULL,
  forge_profile   TEXT NOT NULL,
  resource_class  TEXT NOT NULL,
  timeout_seconds INTEGER NOT NULL,
  source_repo     TEXT NOT NULL,
  source_ref      TEXT NOT NULL,
  source_sha      TEXT NOT NULL,
  approval_mode   TEXT NOT NULL DEFAULT 'auto',
  expected_outputs JSONB NOT NULL,
  admission_actions JSONB NOT NULL DEFAULT '[]',
  envelope_signature TEXT NOT NULL,        -- base64-encoded sig
  status          TEXT NOT NULL DEFAULT 'PENDING',
  tainted         BOOLEAN NOT NULL DEFAULT FALSE,
  exit_reason     TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

**sandboxes**

```sql
CREATE TABLE sandboxes (
  sandbox_id      TEXT PRIMARY KEY,        -- ULID
  task_id         TEXT NOT NULL REFERENCES tasks(task_id),
  runtime_class   TEXT NOT NULL,           -- firecracker | gvisor | rootless
  container_id    TEXT,                    -- runtime-specific container/VM ID
  state           TEXT NOT NULL DEFAULT 'PENDING',
  worktree_path   TEXT,
  overlay_upper   TEXT,
  overlay_work    TEXT,
  overlay_merged  TEXT,
  tmpfs_path      TEXT,
  last_heartbeat  TIMESTAMPTZ,
  heartbeat_expiry TIMESTAMPTZ,
  started_at      TIMESTAMPTZ,
  stopped_at      TIMESTAMPTZ,
  cleaned_at      TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

**leases**

```sql
CREATE TABLE leases (
  lease_id        TEXT PRIMARY KEY,
  task_id         TEXT NOT NULL REFERENCES tasks(task_id),
  secret_name     TEXT NOT NULL,
  audience        TEXT NOT NULL,
  ttl_seconds     INTEGER NOT NULL,
  max_lifetime_seconds INTEGER NOT NULL,
  issued_at       TIMESTAMPTZ NOT NULL,
  expires_at      TIMESTAMPTZ NOT NULL,
  last_renewed_at TIMESTAMPTZ,
  revoked_at      TIMESTAMPTZ,
  status          TEXT NOT NULL DEFAULT 'active'  -- active | renewed | revoked | expired
);
```

**routing_decisions**

```sql
CREATE TABLE routing_decisions (
  decision_id     TEXT PRIMARY KEY,        -- ULID
  request_id      TEXT NOT NULL,
  decision_hash   TEXT NOT NULL,           -- sha256 of canonical JSON
  intent          TEXT NOT NULL,
  confidence      REAL NOT NULL,
  raw_decision    JSONB NOT NULL,          -- full RoutingDecision JSON
  admission_outcome TEXT NOT NULL,         -- approved | approved_with_downgrade | denied | pending_approval
  admission_code  TEXT,                    -- policy code if denied/downgraded
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

**audit_events**

```sql
CREATE TABLE audit_events (
  event_id        TEXT PRIMARY KEY,        -- ULID
  event_type      TEXT NOT NULL,
  task_id         TEXT,
  correlation_id  TEXT NOT NULL,
  component       TEXT NOT NULL,           -- ingress | router | admission | orchestrator | daemon | broker | proxy | forge
  policy_version  TEXT,
  payload         JSONB NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

**forge_actions**

```sql
CREATE TABLE forge_actions (
  action_id       TEXT PRIMARY KEY,        -- ULID
  task_id         TEXT NOT NULL REFERENCES tasks(task_id),
  action_type     TEXT NOT NULL,           -- create_branch | push | create_mr | comment | trigger_pipeline
  branch_name     TEXT,
  mr_iid          INTEGER,
  note_id         INTEGER,
  status          TEXT NOT NULL DEFAULT 'pending',  -- pending | completed | failed | blocked_by_taint
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

State transitions in the `tasks.status` column SHALL follow the values: `PENDING`, `ADMITTED`, `SCHEDULED`, `PROVISIONING`, `RUNNING`, `DRAINING`, `COMPLETED`, `FAILED`, `REAPED`. State transitions in the `sandboxes.state` column SHALL follow §10.4.

## 18. Observability and Audit

### 18.1 Required Event Types

The platform SHALL emit structured events for:

- ingress accepted
- router decision created
- task admitted
- task downgraded
- task denied
- sandbox provisioned
- secret lease issued
- secret lease renewed
- egress allowed
- egress denied
- forge action attempted
- forge action completed
- heartbeat missed
- task reaped
- secret revocation failed
- cleanup completed

### 18.2 Log Rules

Logs MUST:

- be structured JSON
- include task ID and correlation ID
- redact secret values (see below)
- capture policy version and decision code where applicable

Secret redaction SHALL match at minimum:

- `Bearer` and `Token` authorization header values
- High-entropy strings matching common credential formats (base64 sequences of 40+ characters, hex sequences of 32+ characters)
- Private key headers (`-----BEGIN ... PRIVATE KEY-----`)
- Connection strings with embedded credentials (e.g., `postgres://user:pass@host`)

Sandbox stdout and stderr captured for audit MUST be stripped of terminal escape sequences (ANSI CSI, OSC, device control, charset switches) before storage. Raw terminal output contains control codes that corrupt structured logs, inflate storage, and can interfere with log processing pipelines.

### 18.3 Minimum Retention

Recommended minimum retention:

- audit events: 1 year
- task metadata: 90 days
- sandbox logs: 30 days
- ephemeral secrets: never retained

### 18.4 Audit Event Schema

Every audit event SHALL conform to the following base schema:

```json
{
  "event_id": "evt_01HV...",
  "event_type": "task.admitted",
  "timestamp": "2026-03-30T14:00:00.000Z",
  "task_id": "task_01HV...",
  "correlation_id": "corr_01HV...",
  "component": "admission",
  "policy_version": "git:abc1234",
  "payload": {}
}
```

Required base fields:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `event_id` | string (ULID) | MUST | Unique event identifier |
| `event_type` | string | MUST | Dotted event type (e.g., `task.admitted`, `egress.denied`) |
| `timestamp` | string (ISO 8601) | MUST | Event time in UTC |
| `task_id` | string | SHOULD | Associated task; MAY be null for ingress events before task creation |
| `correlation_id` | string | MUST | Request-scoped correlation identifier for tracing |
| `component` | string | MUST | Emitting component: `ingress`, `router`, `admission`, `orchestrator`, `daemon`, `broker`, `proxy`, `forge` |
| `policy_version` | string | SHOULD | Git ref of active policy at event time |
| `payload` | object | MUST | Event-type-specific data |

Event type naming convention: `<domain>.<action>` where domain is one of `ingress`, `router`, `task`, `sandbox`, `secret`, `egress`, `forge`, `cleanup`.

Payload schemas per event type:

- **`task.admitted`**: `{outcome, profile_set, admission_actions}`
- **`task.denied`**: `{outcome, policy_code, reason}`
- **`task.downgraded`**: `{outcome, original_profiles, effective_profiles, downgrade_type}`
- **`sandbox.provisioned`**: `{sandbox_id, runtime_class, worktree_path}`
- **`secret.lease_issued`**: `{lease_id, secret_name, audience, ttl_seconds}` — MUST NOT include secret values
- **`secret.lease_renewed`**: `{lease_id, new_expiry}`
- **`secret.lease_revoked`**: `{lease_id, reason}`
- **`egress.allowed`**: `{host, port, bytes_sent, bytes_received}`
- **`egress.denied`**: `{host, port, policy_code}`
- **`forge.action_attempted`**: `{action_type, branch_name, blocked_by_taint}`
- **`forge.action_completed`**: `{action_type, mr_iid, note_id}`
- **`sandbox.reaped`**: `{sandbox_id, reap_reason, leases_revoked}`
- **`secret.revocation_failed`**: `{lease_id, secret_name, failure_reason, retry_count, next_retry_at}`
- **`cleanup.completed`**: `{sandbox_id, artifacts_preserved}`

### 18.5 Behavioral Analysis

Structured audit events (§18.1) and operational metrics (§21) detect known failure modes. However, novel agent misbehavior — benchmark gaming, reward hacking, exploitation of approved endpoints, or unanticipated data exfiltration paths — may not trigger pre-defined rules.

The platform SHOULD support post-hoc behavioral analysis of agent execution traces using unsupervised methods. The recommended approach is:

1. **Summarize** raw audit event sequences into high-level behavioral descriptions, stripping task-specific context to enable cross-task comparison
2. **Embed** behavioral summaries into a shared vector space where semantically similar actions cluster
3. **Diff** population distributions across agent configurations, repositories, or time windows to surface behaviors that are statistically overrepresented in specific contexts

This approach surfaces anomalous patterns without requiring a priori knowledge of what to look for. Real-world examples of behaviors discoverable through this method include:

- agents exploiting unsquashed Git history to access original code instead of solving tasks (mitigated by §11 immutable source state, but detectable as an anomalous behavioral cluster)
- agents modifying test assertions rather than fixing code (detectable as overrepresented "edit test file" actions)
- agents using Git logs to access future patches (mitigated by worktree isolation, but the attempt is detectable)

Audit events SHOULD be exportable in a format compatible with trajectory analysis tools. The structured JSON event schema (§18.4) with behavioral summaries derived from event sequences provides the necessary input.

This analysis is complementary to, not a replacement for, the taint model (§19.3), output artifact scan (§19.4), and structural forge review gates (§15.4). It addresses the residual risks acknowledged in §19.5 where approved endpoints and legitimate operations may be combined in unanticipated ways.

### 18.6 Session Envelope Artifact

Point-in-time audit events (§18.1) record individual actions. For post-incident investigation and compliance review, a single consolidated artifact per task execution is also required.

The execution daemon SHALL produce a **session envelope** for each task execution containing:

- task ID, envelope signature, correlation ID
- start timestamp, end timestamp, exit code, exit reason
- ordered sequence of lifecycle state transitions (§10.4) with timestamps
- lease IDs issued and revoked (MUST NOT include secret values)
- egress connections attempted with outcomes (allowed/denied, host, port)
- forge actions attempted with outcomes (completed/failed/blocked_by_taint)
- redacted sandbox stdout/stderr summary (credential patterns replaced with `[REDACTED]`, terminal escape sequences stripped per §18.2)
- resource usage summary (CPU seconds, peak memory, bytes egressed)

The session envelope SHALL be persisted as a single JSON artifact in the state store (`session_envelopes` table) and MAY be attached to the forge MR as a governance artifact (§27.2). It provides a self-contained record of one task's full lifecycle without requiring operators to reconstruct it from individual audit events.

## 19. Security Requirements

### 19.1 Mandatory Controls

The production implementation MUST provide:

- hardware or equivalent strong runtime isolation for untrusted mutable tasks
- default-deny egress
- no direct sandbox DNS
- short-lived renewable leases with hard maximum lifetime
- immutable source base via worktree plus OverlayFS
- structural forge review gates
- signed canonical task envelopes
- durable task and cleanup state
- vulnerability scanning of container base images used for sandbox provisioning

Container base images MUST undergo vulnerability scanning before deployment. Images with unmitigated critical CVEs MUST NOT be used for production sandbox provisioning. Scan results MUST be persisted as audit artifacts and SHOULD be gated in CI pipelines.

### 19.2 Threats Explicitly Addressed

This design mitigates:

- prompt-driven exfiltration to arbitrary hosts
- hallucinated dependency fetches outside approved registries
- persistence of long-lived credentials in sandboxes
- uncontrolled writes to primary repository state
- direct router-to-runtime privilege escalation
- orphaned sandboxes after orchestrator failure

### 19.3 Taint Model

A task execution context MUST be considered **tainted** if the sandbox has read data from any external endpoint that is not the forge (e.g., a package registry or any non-forge egress target).

Once a task context is tainted:

- forge push operations MUST be automatically downgraded to forge-read (comment or MR note only) unless an explicit human approval overrides this
- the taint status MUST be recorded in the task envelope and the audit log
- the forge comment MUST indicate that the task read from external sources before proposing changes

This addresses the Willison trifecta: access to sensitive data plus exposure to untrusted external content plus forge write capability must not coexist without human review.

### 19.4 Output Artifact Scan

Before any patch or diff artifact is submitted to the forge, the execution daemon SHALL pass the artifact through a credential pattern scanner.

The scan MUST check for:

- high-entropy strings indicative of tokens or keys
- patterns matching common credential formats (API keys, private key headers, connection strings)

If the scan finds a match, the task SHALL be marked as `failed_output_scan`, the artifact SHALL be withheld from the forge, and a forge comment SHALL be posted indicating the failure without including the matched content.

The scan does not replace forge code review. It is a mechanical last-line safeguard against accidental credential exfiltration in agent-generated patches.

### 19.5 Residual Risks

Residual risks remain around:

- business-logic flaws in agent-generated code
- abuse of approved endpoints
- vulnerabilities inside allowed registries or forge services
- malicious content fetched from an approved host
- nested sandbox conflicts: if the agent runtime within the sandbox implements its own isolation mechanisms (e.g., bubblewrap, seccomp profiles), these may conflict with the Citadel sandbox's isolation. Nested sandboxing tools that require privileged capabilities (suid binaries, user namespaces) may be unavailable inside a hardened container. In this case, the agent runtime's built-in sandbox MAY be disabled when the Citadel sandbox provides equivalent or stronger isolation. The residual risk of unsandboxed agent execution within a sandboxed container MUST be documented in the deployment's security assessment.

These are reduced, not eliminated, by Citadel and still require test, review, and repository controls.

## 20. Workload Identity

### 20.1 Preferred Path — SPIFFE/SPIRE

For production deployments, the preferred identity model is SPIFFE (Secure Production Identity Framework for Everyone) with SPIRE as the runtime environment.

Under this model:

- each sandbox receives a SPIFFE Verifiable Identity Document (SVID) at boot time, scoped to the task ID
- the SVID is cryptographically attested by SPIRE using the sandbox runtime as the attestor
- the sandbox uses the SVID to authenticate to OpenBao via the JWT auth method
- OpenBao issues the task-scoped dynamic secrets based on the SVID claims
- the SVID expires at task completion, eliminating the need for a manual revocation call for forge credentials

This removes manual service account provisioning at the daemon layer and replaces it with runtime-attested identity. No static credentials exist in the control plane.

### 20.2 Compatibility Path — Service Account Tokens

Where SPIRE is not available, the execution daemon MAY use a service account token issued by the orchestrator and injected via tmpfs. All other requirements (task-scoped, short-lived, revoked on exit) continue to apply.

### 20.3 GitLab OIDC for Forge Credentials

For GitLab deployments, the forge adapter SHOULD use GitLab's OIDC workload identity endpoint to obtain a short-lived JWT scoped to the task's repository, branch, and permission set.

This replaces PAT-based forge credentials. The JWT is natively issued by GitLab and automatically expires. OpenBao remains the authority for all non-forge dynamic secrets (databases, cloud providers, etc.).

## 21. Platform Observability Metrics

In addition to structured audit events (see §18), the platform SHALL expose the following operational metrics:

- `tasks_admitted_total` — counter, labeled by profile combination
- `tasks_denied_total` — counter, labeled by policy code
- `tasks_downgraded_total` — counter, labeled by downgrade type
- `tasks_reaped_total` — counter, labeled by reap reason
- `leases_revoked_early_total` — counter
- `egress_denials_total` — counter, labeled by host and task
- `active_sandboxes` — gauge
- `ingress_rate_limited_total` — counter, labeled by repository

These metrics SHALL be exposed in a format compatible with Prometheus scraping. They enable operators to detect denial spikes, quota exhaustion, and platform anomalies without parsing audit logs.

If the `tasks_denied_total` rate for a repository exceeds a configurable threshold within a rolling window, the platform SHOULD emit an alert and MAY pause ingestion for that repository pending operator review.

## 22. Policy Testability

### 22.1 CLI Verification

The Citadel policy layer SHALL be testable without running a live control plane.

The platform SHALL provide a `citadel policy check` command that:

- accepts a `RoutingDecision` JSON on stdin
- evaluates the active admission and downgrade policies
- prints the outcome (`approved`, `approved_with_downgrade`, `pending_approval`, `denied`)
- prints the matched policy rule and the effective profile set

Example:

```
$ citadel policy check < routing-decision.json

outcome: approved_with_downgrade
downgrade_applied: egress forge-and-packages → forge-only
reason: EGRESS_DOWNGRADE_EXTERNAL_NOT_REQUIRED
effective_profiles:
  runtime: firecracker-default
  egress:  forge-only
  secrets: forge-read
  forge:   gitlab-service-account-standard
```

This allows operators to validate policy changes without a sandbox and enables CI to gate policy PRs with automated decision tests.

### 22.2 Policy Regression Tests

Every policy-as-code change MUST be accompanied by at least one test case covering:

- the intended approval path
- the intended denial path
- any downgrade rule introduced or modified

CI MUST run policy tests and MUST fail the pipeline if any test fails.

### 22.3 Preflight Validation

The Citadel CLI SHALL support a `citadel preflight` command that validates operational readiness without executing any task:

1. **Broker connectivity** — verify the secret broker (OpenBao) is reachable and the control-plane credentials are valid
2. **Forge connectivity** — verify the forge service account can authenticate and has the expected scope
3. **Container runtime** — verify the sandbox runtime (Podman, Firecracker) is available and responsive
4. **Policy integrity** — verify all policy files parse, all profile references resolve, and schema validation passes
5. **Egress proxy** — verify the proxy process is running and can load an egress profile

Preflight MUST be idempotent and side-effect-free. It MUST NOT mint credentials, create leases, or mutate any state. If a preflight check requires calling an upstream API that consumes state (e.g., an OAuth refresh that rotates a token), the preflight MUST skip that check and report it as `skipped: stateful validation not safe in preflight`.

Example:

```
$ citadel preflight

broker:     OK  (OpenBao v1.15.0, 3 active leases)
forge:      OK  (gitlab.example.com, service account scope: api, write_repository)
runtime:    OK  (Podman 5.0, rootless)
policy:     OK  (12 profiles, 6 rules, schema valid)
proxy:      OK  (mitmproxy 10.3, listening :8080)
```

### 22.4 Dry-Run Admission

The admission controller SHALL support a dry-run mode accessible via `citadel policy check --dry-run` that:

- evaluates a routing decision against current policy
- returns the full admission outcome (admit/deny/downgrade) with matched rules and effective profile set
- MUST NOT create a task envelope, persist state, or emit audit events
- MUST NOT request credentials or provision resources

This extends the `citadel policy check` command (§22.1) by making the non-mutation guarantee explicit. Dry-run mode is intended for CI validation, operator debugging, and integration testing.

## 23. Operational Defaults

Unless policy overrides them, the following defaults SHOULD be used:

- runtime profile: `firecracker-default`
- egress profile: `forge-only`
- secret profile: `forge-read`
- task timeout: 30 minutes
- initial lease TTL: 15 minutes
- max lease lifetime: 2 hours
- heartbeat interval: 15 seconds
- stale threshold: 60 seconds
- no auto-merge
- taint tracking: enabled by default
- output artifact scan: enabled by default
- ingress rate limit: 10 tasks per repository per minute (configurable)

## 24. Reference Workflows

### 24.1 Issue-to-MR Flow

1. Issue webhook triggers ingress (rate limit checked)
2. Router emits routing decision
3. Admission approves or downgrades; forge comment posts proposed task summary
4. Orchestrator creates signed task envelope
5. Execution daemon provisions sandbox, SVID or service account injected via tmpfs
6. Task edits overlay workspace and runs tests
7. Egress proxy enforces allowlist; taint flag set if non-forge endpoint accessed
8. Output artifact scan runs before forge submission
9. Forge token in tmpfs allows branch push and MR creation (blocked by taint model if triggered)
10. Task posts MR note with artifacts
11. Daemon revokes leases and destroys sandbox

### 24.2 Read-Only Security Audit

1. Request maps to `security-review`
2. Admission downgrades to `gvisor-readonly`
3. No write permission, no forge push, no package registry access
4. Output is report artifact and MR comment only

### 24.3 Tainted External-Read Task

1. Task is admitted with `forge-and-packages` egress profile
2. Task reads from an approved package registry — taint flag set
3. Subsequent forge push is automatically downgraded to forge-read (comment only)
4. MR comment states: "task read from external registry; forge push withheld pending manual review"
5. Human approver reviews the patch and manually triggers a new task with explicit approval

## 25. Implementation Guidance

Recommended implementation order:

1. Canonical task envelope and signature verification
2. Postgres-backed orchestrator state
3. Firecracker and worktree plus OverlayFS execution path
4. OpenBao lease broker with tmpfs injection
5. Policy egress proxy and hostname policy compiler
6. Forge profiles and short-lived `glab` workflow or GitLab OIDC JWT
7. Auto-downgrade and approval system, including taint model
8. Output artifact scan
9. `citadel policy check` CLI and policy regression test framework
10. Platform metrics and alerting
11. SPIFFE/SPIRE workload identity integration
12. Optional eBPF or advanced telemetry enhancements

## 26. Acceptance Criteria

The Citadel implementation SHALL be considered conformant when all of the following are true:

1. An untrusted mutable task can execute, patch code, and open an MR without receiving any credential that survives task teardown.
2. A sandbox cannot resolve or connect to an undeclared external host.
3. The base repository remains unchanged after task completion unless a patch is explicitly applied through the forge flow.
4. The execution daemon refuses an unsigned envelope.
5. A control-plane crash results in orphaned sandboxes being reaped after heartbeat expiry and all leases being revoked.
6. Every deny or downgrade produces a machine-readable code, audit event, and forge note when applicable.
7. A task that reads from a non-forge external endpoint cannot directly push to the forge without taint-triggered downgrade or explicit human approval.
8. An output patch containing a credential pattern is withheld from the forge and the task is marked failed.
9. The ingress adapter rejects task submissions exceeding the per-repository rate limit.
10. `citadel policy check` produces a correct outcome for a provided routing decision without a live control plane.

## 27. Target Integration Model

The Citadel is designed to wrap existing agent orchestration platforms — primarily GitLab's Duo Agent Platform (DAP) — in a zero-trust execution envelope. It is complementary, not competitive: GitLab provides agent orchestration, forge integration, code review, and CI/CD; Citadel provides the security layer.

### 27.1 Issue-to-MR Flow

The target end-to-end flow:

1. **Issue webhook** triggers a DAP flow or Citadel ingress adapter
2. **Citadel provisions a sandbox** on a GitLab Runner (Firecracker in production, Podman rootless in local mode)
3. **DAP agent executes inside the Citadel envelope** — the agent has access to the overlay workspace, task-scoped secrets, and policy-governed egress, but not to the base repository, the host, or arbitrary network destinations
4. **Citadel posts the MR** with the agent's patch, attaching a full governance artifact bundle
5. **Human reviews** the MR using standard forge controls (protected branches, CODEOWNERS, required approvals)
6. **Optionally**, the reviewer opens an interactive Citadel session via GitLab Workspaces to inspect, test, or extend the agent's work

### 27.2 Governance Artifact Bundle

Every Citadel-generated MR SHALL include a downloadable governance artifact bundle containing:

- **Signed task envelope** — the cryptographically signed task description that authorized execution
- **Admission decision** — approved, downgraded, or the full decision chain if escalated
- **Egress log** — every outbound request with host, port, bytes, and decision result
- **Secret lease lifecycle** — lease issue, renewal, and revocation timestamps (no secret values)
- **Taint status** — whether the task read from non-forge endpoints, and what downgrades were applied
- **Artifact scan result** — credential pattern scan outcome for the output patch
- **Behavioral summary** — high-level summary of agent actions suitable for unsupervised analysis
- **Sandbox state transitions** — full lifecycle from PENDING through CLEANED with timestamps

The bundle SHALL be stored as a CI artifact on the MR's pipeline. A summary comment SHALL be posted on the MR with key decisions (admission outcome, taint status, scan result, egress summary) and a link to the full bundle.

This artifact bundle serves as the compliance audit trail. Security teams can verify that every agent-generated change was executed within governed constraints, with cryptographic proof of the task description and policy version that authorized it.

### 27.3 Interactive Review via GitLab Workspaces

The Citadel SHALL support provisioning interactive review sessions through GitLab Workspaces:

1. From an open MR, a reviewer requests an interactive Citadel session
2. The Citadel orchestrator creates a GitLab Workspace via the Workspaces API, pre-configured with:
   - the task's overlay filesystem (base worktree + agent's changes as upperdir)
   - the same sandbox constraints as the autonomous agent (same egress profile, same secret scope, same runtime limits)
   - the governance artifacts and audit context from the original task
   - a connection to the MR for session logging
3. The reviewer connects via the GitLab WebIDE
4. The interactive session runs inside the **same Citadel sandbox constraints** as the autonomous agent — default-deny egress, tmpfs secrets, overlay filesystem, taint tracking
5. All actions in the interactive session are logged as audit events linked to the MR
6. On session end, any additional changes are captured as overlay deltas and can be pushed to the MR branch

This ensures that human review happens in the same governed environment as agent execution. The reviewer sees exactly what the agent saw, operates under the same constraints, and all review activity is part of the audit trail.

### 27.4 Runner Integration

The Citadel execution daemon SHALL run as a service on GitLab Runners:

- The daemon listens for signed task envelopes from the Citadel orchestrator
- Each task provisions a sandbox using the runner's available isolation runtime (Firecracker on Linux production runners, Podman rootless on macOS/development runners)
- The sandbox mounts the runner's Git clone as the worktree base for the OverlayFS lowerdir
- CI artifacts (governance bundle, logs, patches) are uploaded via the runner's artifact API
- The daemon heartbeats to the orchestrator; if the runner is preempted, standard reap and cleanup procedures apply

For DAP flow wrapping, the integration point is at the runner level: the DAP flow executor launches inside a Citadel sandbox instead of directly on the runner. The Citadel daemon intercepts the flow execution request, provisions the sandbox, and passes through the DAP agent's actions while enforcing Citadel's controls.

### 27.5 Relationship to GitLab DAP

The Citadel addresses security gaps in the current DAP architecture:

| DAP Limitation | Citadel Control |
|---|---|
| Process-level sandboxing (bwrap) | Hardware VM isolation (Firecracker) |
| Sandbox silently skipped if unavailable | Task does not execute without sandbox (fail-closed) |
| Session-scoped OAuth tokens | 15-minute lease-bound dynamic secrets |
| Mutable Git clone | Kernel-immutable source via OverlayFS |
| Binary governance (on/off) | Policy-as-code admission with approve/downgrade/deny |
| No taint tracking | Automatic forge write downgrade on external reads |
| Post-commit credential scanning | Pre-forge output artifact scan |
| No signed task descriptions | Ed25519-signed canonical task envelopes |

Citadel is positioned as the security envelope that enterprise customers require when deploying autonomous agents in production. It does not replace DAP's agent orchestration, model integration, or workflow definition capabilities.

## 28. Summary

The Citadel is specified as a layered control system rather than a prompt-centric agent wrapper. The router classifies, policy admits, the orchestrator signs, and the daemon executes inside a sandbox whose filesystem, identity, and network are explicitly constrained as code. This separation is the core architectural requirement that distinguishes Citadel from lighter agent container wrappers and makes it suitable for production asynchronous agent workflows.

The v0.3 additions close implementation gaps identified through spec analysis and external research: state store schemas, sandbox lifecycle state machines, envelope signing algorithms, admission rule specifications, and audit event schemas provide the concrete definitions needed for implementation. The behavioral analysis capability (§18.5), informed by Hodoscope research, addresses the open-ended threat landscape where pre-defined rules cannot anticipate every failure mode.

The v0.4 additions incorporate operational lessons from the FieldBox project, a deployed containerized agent harness that validated many of Citadel's architectural assumptions in practice. Key hardening: cleanup handler registration ordering (§10.5), two-phase credential model (§12.5), revocation failure handling (§12.3), three-layer cleanup resilience (§17.5), session envelope artifacts (§18.6), profile set composition (§9.0.1), preflight validation (§22.3), dry-run admission (§22.4), concrete log redaction patterns (§18.2), container image scanning (§19.1), and nested sandbox conflict documentation (§19.5). These changes move the spec from theoretically sound to operationally informed.

The target integration model (§27) positions Citadel as a complementary security envelope for GitLab's Duo Agent Platform, providing the zero-trust execution, governance artifact trail, and interactive review capabilities that enterprise deployments require. The end-to-end vision — issue to governed sandbox to MR with full audit bundle to interactive human review in the same constrained environment — represents a complete chain of custody for agent-generated code changes.

## Appendix A: MVP Implementation Choices

This appendix documents the technology choices for the initial Python prototype. These choices prioritize development velocity and macOS compatibility while preserving the security architecture's trust boundaries.

| Layer | MVP Choice | Production Target | Rationale |
|-------|-----------|-------------------|-----------|
| Language | Python 3.12+ | Go or Rust | Fastest iteration; port after architecture is proven |
| Container runtime | Podman rootless | Firecracker | Works on macOS; abstract `Sandbox` interface allows swap |
| Source overlay (macOS) | APFS clone (`cp -c`) + `chmod -R a-w` | OverlayFS | OverlayFS unavailable on macOS; APFS clone is CoW-native |
| Source overlay (Linux) | OverlayFS | OverlayFS | Direct implementation of spec |
| State store | SQLite via `aiosqlite` | Postgres via `asyncpg` | Zero-infra local dev; same schema targets both |
| Secret broker | `hvac` library + OpenBao dev server | `hvac` + OpenBao production cluster | Dev server for local testing; identical API surface |
| Egress proxy | mitmproxy (Python addon) | Envoy with ext_authz | Python-native; programmable CONNECT interception |
| Policy engine | Python rule functions + YAML config | OPA/Rego | Same decision semantics; simpler for prototype |
| Semantic router | Ollama + Llama 3 (local) | Ollama or dedicated inference endpoint | Real LLM routing from day one |
| Task ID format | ULID | ULID | Sortable, unique, no coordination needed |
| Signature | Ed25519 via PyNaCl | Ed25519 via PyNaCl or SPIFFE-issued | Identical algorithm; key distribution changes |
| Entry point | CLI (`citadel run`) | CLI + GitLab webhook adapter | No webhook infra needed for prototype |
| Audit sink | Structured JSON to file | Structured JSON to telemetry pipeline | Same schema; sink is swappable |

These choices are non-normative. The security architecture (envelope signing, default-deny egress, task-scoped secrets, immutable source, taint tracking) is fully implemented in the prototype; only the infrastructure substrate differs.
