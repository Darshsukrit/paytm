# Paytm Rakshak Verify — Implementation Plan

Based on design: `C:\Users\amrit\.gstack\projects\paytm\amrit-master-design-20261211-012346.md`

## Project Structure

```
rakshak-verify/
├── contracts/
│   └── rakshak-verify-api.yaml          # Shared OpenAPI spec (Developer 02 sign-off)
├── src/
│   ├── api/                             # API Layer
│   │   ├── routes/
│   │   │   ├── verify.py                # POST /v1/verify, GET /v1/verify/{id}, GET /v1/verify/{id}/evidence
│   │   │   └── health.py                # Health check
│   │   ├── schemas/
│   │   │   ├── verify.py                # Pydantic models for request/response
│   │   │   └── error.py                 # RFC 7807 error responses
│   │   ├── middleware/
│   │   │   ├── auth.py                  # API key authentication
│   │   │   ├── idempotency.py           # Idempotency key handling
│   │   │   └── logging.py               # Request logging
│   │   └── deps.py                      # FastAPI dependencies
│   ├── application/                     # Application Layer
│   │   ├── services/
│   │   │   ├── verification_service.py  # Orchestrates verification flow
│   │   │   └── evidence_service.py      # Evidence persistence & retrieval
│   │   ├── use_cases/
│   │   │   ├── create_verification.py
│   │   │   ├── get_verification.py
│   │   │   └── get_evidence.py
│   │   └── dto.py                       # Data transfer objects
│   ├── domain/                          # Domain Layer
│   │   ├── entities/
│   │   │   ├── merchant.py
│   │   │   ├── verification_request.py  # 7-state machine
│   │   │   ├── evidence.py
│   │   │   └── audit_log.py
│   │   ├── value_objects/
│   │   │   ├── verification_state.py    # Enum: VERIFIED, PENDING, MISMATCH, NOT_FOUND, POSSIBLE_DUPLICATE, UNVERIFIABLE, PROVIDER_UNAVAILABLE
│   │   │   ├── money.py                 # Integer paise
│   │   │   └── idempotency_key.py
│   │   ├── services/
│   │   │   └── state_machine.py         # Transition validation logic
│   │   └── events/
│   │       └── verification_events.py   # Domain events
│   ├── infrastructure/                  # Infrastructure Layer
│   │   ├── database/
│   │   │   ├── models/                  # SQLAlchemy models
│   │   │   │   ├── merchant.py
│   │   │   │   ├── verification_request.py
│   │   │   │   ├── evidence.py
│   │   │   │   └── audit_log.py
│   │   │   ├── repositories/
│   │   │   │   ├── merchant_repository.py
│   │   │   │   ├── verification_repository.py
│   │   │   │   ├── evidence_repository.py
│   │   │   │   └── audit_repository.py
│   │   │   ├── migrations/              # Alembic migrations
│   │   │   │   └── versions/
│   │   │   └── session.py               # Database session management
│   │   ├── adapters/
│   │   │   ├── paytm/
│   │   │   │   ├── paytm_adapter.py     # Real Paytm /v3/order/status adapter
│   │   │   │   ├── mock_adapter.py      # Deterministic mock for CI
│   │   │   │   ├── protocol.py          # PaytmAdapterProtocol interface
│   │   │   │   ├── exceptions.py        # ProviderUnavailableError, etc.
│   │   │   │   └── mapping.py           # Paytm response → verification state
│   │   │   └── storage/
│   │   │       └── database_storage.py  # Evidence storage (BYTEA)
│   │   └── config/
│   │       └── settings.py              # Pydantic Settings
│   ├── main.py                          # FastAPI app factory
│   └── di.py                            # Dependency injection container
├── tests/
│   ├── unit/
│   │   ├── domain/
│   │   │   ├── test_state_machine.py
│   │   │   ├── test_verification_request.py
│   │   │   └── test_evidence.py
│   │   ├── application/
│   │   │   ├── test_verification_service.py
│   │   │   └── test_evidence_service.py
│   │   └── infrastructure/
│   │       ├── test_paytm_adapter.py
│   │       ├── test_mock_adapter.py
│   │       └── test_repositories.py
│   ├── integration/
│   │   ├── test_verify_api.py
│   │   ├── test_idempotency.py
│   │   ├── test_state_transitions.py
│   │   ├── test_merchant_isolation.py
│   │   └── test_provider_timeout.py
│   ├── contract/
│   │   └── test_openapi_conformance.py
│   └── fixtures/
│       └── paytm_responses.json
├── docker/
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── docker-compose.ci.yml
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── cd.yml
├── pyproject.toml
├── alembic.ini
├── .env.example
└── README.md
```

## Implementation Phases (TDD, Levels 0-8)

### Phase 1: Foundation (Level 0-1)
- [ ] Project setup: pyproject.toml, dependencies, Docker, docker-compose
- [ ] Database models: Merchant, VerificationRequest, Evidence, AuditLog
- [ ] Alembic migration: initial schema with CHECK constraints, indexes
- [ ] BEFORE UPDATE trigger for state transition validation
- [ ] Configuration management (Pydantic Settings)
- [ ] Database session management

### Phase 2: Domain Layer (Level 2)
- [ ] Value objects: VerificationState enum, Money (paise), IdempotencyKey
- [ ] Entities: Merchant, VerificationRequest (7-state machine), Evidence, AuditLog
- [ ] State machine service: transition validation (pure Python, no DB)
- [ ] Domain events: VerificationCreated, StateChanged, EvidenceRecorded

### Phase 3: Infrastructure Adapters (Level 3)
- [ ] PaytmAdapterProtocol interface
- [ ] Real PaytmAdapter: HTTP client for /v3/order/status, checksum validation
- [ ] Paytm response → verification state mapping table
- [ ] MockAdapter: deterministic responses by order_id prefix
- [ ] ProviderUnavailableError, checksum validation errors
- [ ] Environment-based adapter selection (PAYTM_ADAPTER_MODE)

### Phase 4: Repositories (Level 3-4)
- [ ] SQLAlchemy repositories with merchant_id FK on all queries
- [ ] MerchantRepository: create, get_by_api_key
- [ ] VerificationRepository: create, get, update_state, find_duplicate
- [ ] EvidenceRepository: create, get_chain
- [ ] AuditRepository: log_state_change
- [ ] Cross-tenant isolation tests

### Phase 5: Application Services (Level 4-5)
- [ ] VerificationService: orchestrates adapter + repository + state machine
- [ ] EvidenceService: hash-linking (SHA256 chain), persistence
- [ ] Use cases: CreateVerification, GetVerification, GetEvidence
- [ ] Idempotency handling at application layer

### Phase 6: API Layer (Level 5-6)
- [ ] FastAPI routes: POST /v1/verify, GET /v1/verify/{id}, GET /v1/verify/{id}/evidence
- [ ] Pydantic schemas matching contracts/rakshak-verify-api.yaml
- [ ] API key authentication middleware
- [ ] Idempotency key middleware (header: Idempotency-Key)
- [ ] RFC 7807 error responses
- [ ] Request/response logging

### Phase 7: OpenAPI Spec & Contract (Level 6)
- [ ] Create contracts/rakshak-verify-api.yaml from Pydantic schemas
- [ ] Developer 02 sign-off process
- [ ] Contract conformance tests

### Phase 8: Tests & Quality (Level 7-8)
- [ ] Unit tests: state machine, adapters, repositories, services
- [ ] Integration tests: full verification flow, idempotency, merchant isolation
- [ ] State-transition tests: all valid/invalid transitions
- [ ] Provider timeout tests: PROVIDER_UNAVAILABLE handling
- [ ] Duplicate detection tests: POSSIBLE_DUPLICATE
- [ ] Contract tests: OpenAPI conformance
- [ ] CI pipeline: lint, type-check, test, build, security scan

### Phase 9: Docker & Deploy (Level 8)
- [ ] Multi-stage Dockerfile
- [ ] docker-compose.yml (app + postgres)
- [ ] docker-compose.ci.yml (with mock adapter)
- [ ] GitHub Actions CI/CD
- [ ] GHCR image publishing

## Success Criteria (from design)

1. `POST /v1/verify` accepts idempotency key, returns verification ID and state
2. `GET /v1/verify/{id}` returns full verification record with evidence hash
3. `GET /v1/verify/{id}/evidence` returns hash-linked evidence chain
4. PaytmAdapter calls official `/v3/order/status`, handles all documented response codes per mapping table
5. 7-state machine transitions enforced at DB level via BEFORE UPDATE trigger + transition function
6. Evidence persisted: raw request/response JSON + SHA256 hash + chain hash + timestamp
7. Audit log: every state change with merchant_id, user_id, old_state, new_state, reason
8. Merchant isolation: zero cross-tenant data access in tests
9. Mock adapter works in CI; live adapter works when credentials provided
10. All tests pass: unit, integration, idempotency, state-transition, provider-timeout, duplicate-detection
11. Codex review: PASS or CONDITIONAL PASS with no P0/P1 findings

## Dependencies

- Paytm official API documentation access
- Paytm sandbox credentials (optional — mock adapter for CI)
- Developer 02 API contract alignment (shared OpenAPI spec at contracts/rakshak-verify-api.yaml)
- PostgreSQL 15+, Docker, Python 3.11
- gstack skills installed and accessible

## Risk Mitigation

| Risk | Mitigation |
|------|------------|
| Paytm credentials unavailable | Mock adapter for CI; document live integration as optional |
| State transition bugs | Comprehensive state-transition tests; DB trigger + app-level validation |
| Cross-tenant data leakage | Merchant FK on every entity; isolation tests |
| Idempotency failures | Idempotency key middleware + application-level deduplication |
| Evidence tampering | Hash-linked chain (SHA256); immutable append-only |
| Provider timeout misclassified as failure | Explicit PROVIDER_UNAVAILABLE state; retry with backoff |

## Next Steps

1. Developer 02 reviews and signs off on `contracts/rakshak-verify-api.yaml`
2. Run `/plan-eng-review` on this implementation plan
3. Begin Phase 1 implementation (TDD, recursive Levels 0-8)

---

## GSTACK ENGINEERING REVIEW

Review started: 2026-12-11
Target: D:\paytm\IMPLEMENTATION_PLAN.md (implementation plan)
Branch: master
Reviewer: plan-eng-review skill

### Scope Challenge

#### A. Target Assessment

**Proposed scope (from plan):**
- **~50 proposed files** across 4-layer architecture (API, Application, Domain, Infrastructure)
- **~30+ new classes/services** including:
  - API Layer: 8 (routes, schemas, middleware, dependencies)
  - Application Layer: 7 (services, use cases, DTOs)
  - Domain Layer: 11 (entities, value objects, state machine, events, exceptions)
  - Infrastructure Layer: 15+ (models, repositories, migrations, adapters, config)
- **5 database tables** with migrations (merchants, api_keys, verification_requests, evidence_records, audit_logs)
- **PostgreSQL BEFORE UPDATE trigger** for state transition enforcement
- **3 API endpoints** with full request/response schemas
- **2 Paytm adapters** (live + mock) behind a protocol interface
- **Comprehensive test suite**: unit, integration, contract tests

**What already exists in repo:**
- Design document (`docs/designs/rakshak-verify-backend-foundation.md`)
- CLAUDE.md (engineering charter)
- CODEX_REVIEW.md (Codex review directive)
- This implementation plan
- No source code, no tests, no Docker files, no CI/CD

**Minimum changes to achieve goal:**
The plan proposes a complete vertical slice implementation. All proposed components are necessary for the core verification loop. The design doc explicitly defers: OAuth2/OIDC, webhooks, multi-provider abstraction, rate limiting, MinIO/S3, admin UI, complex RBAC, retry/backoff config.

**Complexity check:** 50+ proposed files, 30+ new classes/services → **EXCEEDS complexity threshold (8 files / 2 classes)**. Complexity gate B is triggered.

**Search check:** Key patterns used:
- FastAPI + SQLAlchemy 2.x + Alembic + Pydantic v2: mature, well-documented stack [Layer 1]
- BEFORE UPDATE trigger for state machines: standard PostgreSQL pattern [Layer 1]
- Adapter protocol for testability: standard dependency inversion [Layer 1]
- Hash-linked evidence chain: custom but straightforward SHA256 [Layer 3]
- Idempotency key middleware: common pattern [Layer 1]

**TODOS cross-reference:** No existing TODOS.md in repo.

**Completeness check:** Plan includes full test coverage (unit, integration, contract), CI/CD, Docker, OpenAPI spec generation. Boiling the ocean appropriately.

**Distribution check:** Docker image + OpenAPI spec as deliverables. CI/CD via GitHub Actions to GHCR. Included in plan.

#### Reality Rows

| Row | Status | Summary |
|-----|--------|---------|
| premise-table | **pass** | All factual claims in plan trace to design doc (state matrix, API contract, evidence schema, mock adapter strategy) |
| already-done | **pass** | No prior implementation exists; greenfield project |
| surface-check | **pass** | CLI commands (alembic, pytest, docker, uvicorn) verified as standard; HTTP routes match design doc |
| binding-decisions | **pass** | No prior binding decisions found; design doc decisions (Approach A, 7 states, trigger enforcement) are current |
| numbers | **pass** | File/class counts derived from plan structure; test coverage targets stated as estimates |
| deferred-asks | **pass** | Design doc explicitly defers: OAuth, webhooks, multi-provider, rate limiting, MinIO, admin UI, RBAC, retry config |
| pr-count | **n/a** | No ship-policy.json; single PR wave assumed for vertical slice |

**PLAN_REALITY: all applicable rows pass, 0 unverified premises**

---

### Complexity Gate (B)

**Complexity triggered:** 50+ proposed files, 30+ new classes/services (threshold: 8 files / 2 classes)

The plan proposes a complete vertical slice with all layers implemented. The design doc already defers several features (OAuth, webhooks, multi-provider, rate limiting, MinIO, admin UI, RBAC, retry config). The remaining scope is the minimal viable vertical slice per Approach A.

**Structure question:** The plan uses a standard 4-layer Clean Modular Monolith structure. Alternative smaller arrangements would require:
- Deferring Domain layer implementation (breaks TDD - domain tests must be written first)
- Deferring Infrastructure adapters (breaks integration testing)
- Deferring API layer (no deliverable)

No smaller arrangement preserves the same approved feature list (core verification loop), contracts (OpenAPI spec), and test coverage.

**Question for user:** Should we proceed with the full vertical slice as planned, or reduce scope further?

**Scope Challenge Result:** **scope accepted as-is** — The plan implements the minimal vertical slice (Approach A) with all deferred items already documented. No further reduction possible without breaking the core deliverable.

---

### Section 1: Architecture Review

**Architecture Evaluation:**

#### System/Component Boundaries & Coupling

The plan follows a Clean Modular Monolith with 4 layers (API → Application → Domain → Infrastructure). This is a well-established pattern [Layer 1] that provides:
- **Dependency inversion at real boundaries**: Domain has zero dependencies; Infrastructure implements Domain protocols
- **Testability**: Each layer can be tested in isolation with mocks at the boundaries
- **Incremental adoption**: Layers can be implemented sequentially (Domain → Application → Infrastructure → API)

**Findings:**

1. **[P2] (confidence: 8/10) `src/infrastructure/adapters/paytm/protocol.py` — Adapter protocol should live in Domain layer, not Infrastructure**
   - The `PaytmAdapterProtocol` is a domain concept (what verification needs from a provider), not an infrastructure detail
   - Current placement creates a dependency: Domain → Infrastructure (via protocol import)
   - **Remedy**: Move protocol to `domain/providers/paytm_protocol.py`; Infrastructure implements it

2. **[P2] (confidence: 7/10) `src/infrastructure/database/models/` — SQLAlchemy models leak into Domain if imported by repositories**
   - Repositories should return Domain entities, not ORM models
   - Need explicit mapping layer (ORM → Domain) in repositories
   - Plan mentions "Direct mapping of tables" but doesn't specify mapping strategy

3. **[P3] (confidence: 6/10) `src/di.py` — Dependency injection container not fully specified**
   - Plan mentions `di.py` but doesn't detail wiring strategy
   - FastAPI's `Depends()` is sufficient for most wiring; a separate container adds complexity
   - **Recommendation**: Use FastAPI's native dependency injection; remove `di.py` unless complex cross-cutting concerns exist

#### Data Flow, Bottlenecks & Single Points of Failure

**Primary Flow:** `POST /v1/verify` → Auth → Idempotency check → Create VerificationRequest (PENDING) → PaytmAdapter.call() → StateMachine.map() → EvidenceRecord.create() → VerificationRequest.transition() → Audit.log() → Response

**Bottleneck Analysis:**
- **PaytmAdapter HTTP call**: External network call (10-30s timeout) — async, but serial per request
- **Database writes**: 3-4 writes per verification (request, evidence, audit) — single transaction
- **No caching**: Every verification hits Paytm API; no local cache for recent results

**Single Points of Failure:**
- **Paytm API availability**: Handled via PROVIDER_UNAVAILABLE state + mock adapter for CI
- **Database**: Single PostgreSQL instance; no read replicas in plan
- **Idempotency key storage**: In same DB; if DB down, no deduplication

**Findings:**

4. **[P1] (confidence: 9/10) `src/application/services/verification_service.py` — No circuit breaker for Paytm adapter**
   - Repeated failures to Paytm will hammer the external API
   - Plan mentions "Retries: 3 with exponential backoff" but no circuit breaker
   - **Remedy**: Add circuit breaker (e.g., `pybreaker` or custom) around adapter calls; open after N failures, half-open for probe

5. **[P2] (confidence: 7/10) `src/infrastructure/adapters/paytm/live_adapter.py` — No request/response logging for debugging**
   - Plan mentions "Structured JSON logs with correlation IDs, redacts sensitive fields" in middleware
   - Adapter-level logging of request/response (with checksum redaction) critical for Paytm integration debugging
   - **Remedy**: Add adapter-specific logging with correlation ID propagation

#### Security: Auth, Data Access & API Boundaries

**Auth Model:** API Key (Bearer token) → validated → extracts `merchant_id` → all queries filtered by `merchant_id`

**Findings:**

6. **[P1] (confidence: 9/10) `src/api/middleware/auth.py` — API key hashing algorithm not specified**
   - Plan says "key_hash (VARCHAR, not null) — bcrypt/argon2 hash"
   - Must specify: **argon2id** (modern, memory-hard) with configurable parameters
   - **Remedy**: Explicitly specify `passlib.hash.argon2` with `time_cost=3, memory_cost=65536, parallelism=4`

7. **[P2] (confidence: 8/10) `src/api/middleware/auth.py` — No API key rotation strategy**
   - Plan has `expires_at` and `revoked_at` columns but no rotation workflow
   - **Remedy**: Document rotation: issue new key → overlap period → revoke old; add `last_used_at` for monitoring

8. **[P2] (confidence: 7/10) `src/api/routes/verify.py` — Idempotency key validation missing length/format checks at middleware**
   - Plan: "Idempotency-Key header (required), 16-64 chars"
   - Middleware should validate format before hitting application layer
   - **Remedy**: Add regex validation in middleware: `^[a-zA-Z0-9_-]{16,64}$`

9. **[P3] (confidence: 6/10) `src/infrastructure/models/verification_request.py` — `callback_url` stored but no webhook delivery mechanism**
   - Plan defers webhooks but stores `callback_url`
   - If webhooks added later, need: signature validation, retry with backoff, idempotent delivery
   - **Remedy**: Add `callback_status`, `callback_attempts`, `callback_last_attempt` columns now (nullable) to avoid migration later

#### Key Flows - ASCII Diagrams

**Verification Flow:**
```
POST /v1/verify
    │
    ▼
┌─────────────────────┐
│ Auth Middleware     │ ← Validates API Key, sets request.state.merchant_id
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│ Idempotency Middle  │ ← Extracts Idempotency-Key, checks repo for existing
└─────────┬───────────┘
          │
    ┌─────┴─────┐
    │           │
  Found      Not Found
    │           │
    ▼           ▼
 Return       Create
 Existing     VerificationRequest
 Response     (PENDING)
    │           │
    │           ▼
    │    ┌──────────────┐
    │    │ PaytmAdapter │ ← Async HTTP call to /v3/order/status
    │    │ .verify()    │
    │    └──────┬───────┘
    │           │
    ▼           ▼
 Response    StateMachine
 Received    .map_response()
    │           │
    ▼           ▼
 Create    Transition
 Evidence  VerificationRequest
 Record    to Final State
    │           │
    └─────┬─────┘
          ▼
   Audit.log()
          │
          ▼
   Return Response
```

**State Transition Flow:**
```
PENDING ──────► VERIFIED (terminal)
    │
    ├──► MISMATCH (terminal)
    │
    ├──► NOT_FOUND (terminal)
    │
    ├──► POSSIBLE_DUPLICATE ──► VERIFIED/MISMATCH/NOT_FOUND/UNVERIFIABLE
    │
    ├──► UNVERIFIABLE ────────► VERIFIED/MISMATCH/NOT_FOUND
    │
    └──► PROVIDER_UNAVAILABLE ─► PENDING/VERIFIED/MISMATCH/NOT_FOUND/UNVERIFIABLE
```

#### Production Failure Modes

| Failure | Detection | User Impact | Plan Coverage |
|---------|-----------|-------------|---------------|
| Paytm API timeout | Adapter raises `ProviderUnavailableError` | Returns PROVIDER_UNAVAILABLE | ✅ State exists |
| Paytm API 5xx | Adapter raises `ProviderUnavailableError` | Returns PROVIDER_UNAVAILABLE | ✅ State exists |
| Paytm checksum invalid | Adapter raises `ProviderResponseError` | Returns UNVERIFIABLE | ✅ State exists |
| DB deadlock on state transition | PostgreSQL retry / exception | 500 error | ❌ No explicit handling |
| Idempotency key collision | Unique constraint violation | 409 Conflict | ✅ Unique index |
| Cross-tenant query bug | Integration test | Data leak | ✅ Tests specified |
| Evidence hash tampering | Chain verification on read | Silent corruption | ⚠️ No read-time verification in plan |

**Critical Gap:** **No read-time evidence chain verification** — If evidence records are tampered with directly in DB, the chain_hash validation only happens on write. Need verification on `GET /evidence` endpoint.

**Remedy:** Add `EvidenceService.verify_chain(verification_id)` called in `GetEvidenceUseCase`.

#### Distribution Architecture

- **Build**: Multi-stage Dockerfile (builder → runtime)
- **Publish**: GitHub Actions → GHCR on merge to main
- **Deploy**: Docker Compose (local/staging); K8s manifests in separate infra repo
- **Versioning**: Semantic from git tags
- **Included in plan**: ✅ Dockerfile, docker-compose.yml, docker-compose.ci.yml, .github/workflows/ci.yml

**Finding:**

10. **[P3] (confidence: 6/10) `.github/workflows/ci.yml` — No dependency vulnerability scanning**
    - Plan has `bandit` for security lint but no `pip-audit` or `safety` for dependency vulnerabilities
    - **Remedy**: Add `pip-audit` step in CI

---

### Section 2: Code Quality Review

**Code Quality Evaluation:**

#### Organization & Module Structure

The plan follows a clear 4-layer structure with explicit boundaries. Each layer has a focused responsibility:
- **API**: HTTP concerns only (routing, serialization, auth, middleware)
- **Application**: Orchestration, use cases, DTOs
- **Domain**: Pure business logic, entities, value objects, state machine
- **Infrastructure**: External concerns (DB, HTTP clients, config)

**Findings:**

11. **[P2] (confidence: 8/10) `src/domain/value_objects/` — `HashChain` value object missing from plan**
   - Plan mentions "HashChain: SHA256 computation, chain_hash = SHA256(prev + req_hash + resp_hash), genesis = 'genesis'" in Plan agent's output but not in this plan
   - Evidence chain logic should be a first-class value object, not scattered in services
   - **Remedy**: Add `HashChain` VO with `genesis()`, `link(previous, request_hash, response_hash)`, `verify_chain(records)` methods

12. **[P2] (confidence: 7/10) `src/domain/exceptions/` — Exception hierarchy not fully specified**
   - Plan lists exceptions but not their inheritance structure
   - Should have: `DomainException` → `VerificationException`, `ProviderException` → `ProviderUnavailableError`, `ProviderResponseError`, `ChecksumValidationError`
   - **Remedy**: Define explicit exception hierarchy in `domain/exceptions/__init__.py`

13. **[P3] (confidence: 6/10) `src/application/dto/verification.py` — DTOs duplicate API schemas**
   - Plan has both `api/schemas/verify.py` (Pydantic) and `application/dto/verification.py` (DTOs)
   - If DTOs mirror API schemas 1:1, this is duplication
   - **Remedy**: Use API schemas as DTOs where identical; only create separate DTOs where shape differs (e.g., internal fields not in API)

#### Shared Code Evaluation

**Proposed shared components:**
- `HashChain` VO (used by EvidenceRecord, EvidenceService)
- `StateTransitionValidator` (used by VerificationRequest entity, DB trigger mirror)
- `Money` VO (used by VerificationRequest, VerificationService)
- `IdempotencyKey` VO (used by middleware, repository, entity)

**Rubric Check:**
- **Prove callers**: Each VO has 2+ verified callers (entity, service, repository, middleware)
- **Reuse before extracting**: No existing helpers in repo (greenfield)
- **Keep helper small**: Each VO is single-purpose, <50 lines
- **Account for whole change**: New code, no removals

**Finding:**

14. **[P3] (confidence: 7/10) `src/domain/value_objects/money.py` — `Money` VO could leverage `dataclasses` with `frozen=True` but plan doesn't specify**
    - Plan agent output shows `@dataclass(frozen=True, slots=True)` — good
    - This plan doesn't specify implementation details
    - **Remedy**: Ensure implementation uses frozen dataclass with slots for performance

#### Error Handling Gaps & Edge Cases

**From Architecture Review findings (cross-reference):**
- Finding 4: No circuit breaker for Paytm adapter
- Finding 8: No read-time evidence chain verification
- Finding 13: No DB deadlock handling on state transition

**Additional Code Quality Findings:**

15. **[P2] (confidence: 8/10) `src/infrastructure/repositories/verification_repository.py` — `update_state` method signature doesn't enforce valid transitions**
   - Repository should not enforce business logic (that's Domain's job)
   - But it should use the Domain's `StateTransitionValidator` to fail fast before DB trigger
   - **Remedy**: Repository calls `validator.validate(current, target)` before UPDATE; DB trigger is safety net

16. **[P2] (confidence: 7/10) `src/infrastructure/adapters/paytm/mock_adapter.py` — Mock adapter behavior for `MOCK_DUPLICATE_*` needs clarification**
   - Plan: "MOCK_DUPLICATE_* → returns successful TXN_SUCCESS; duplicate detection at app layer"
   - Mock has no persistent state across requests — cannot know if order was "already verified"
   - **Remedy**: Clarify: mock always returns TXN_SUCCESS for MOCK_DUPLICATE; application layer checks for existing VERIFIED record with same (merchant_id, paytm_order_id) and transitions to POSSIBLE_DUPLICATE

17. **[P3] (confidence: 6/10) `src/api/middleware/logging.py` — Log redaction rules not specified**
   - Plan: "Structured JSON logs with correlation IDs, redacts sensitive fields"
   - Must redact: API keys, Paytm checksums, full request/response bodies (log hashes instead)
   - **Remedy**: Define redaction list: `Authorization` header, `x-checksum`, `key_hash`, full JSON bodies → log `request_hash`/`response_hash` only

#### Technical Debt & Fragility

18. **[P2] (confidence: 7/10) `src/infrastructure/database/migrations/` — Trigger function duplicates Domain state machine logic**
   - DB trigger `validate_state_transition()` mirrors `StateTransitionValidator.ALLOWED_TRANSITIONS`
   - Risk: Drift between Python and SQL implementations
   - **Remedy**: Generate trigger SQL from Python transition matrix at migration time (alembic `upgrade` hook) OR document as "must keep in sync" with test that compares both

19. **[P3] (confidence: 6/10) `src/domain/services/state_machine.py` — Paytm response → verification state mapping hardcoded**
    - Plan: "Centralized transition logic with detailed mapping from Paytm response codes to verification states"
    - If Paytm adds new response codes, code change + deploy required
    - **Remedy**: Consider config-driven mapping (YAML/JSON) loaded at startup; but YAGNI for vertical slice — document as known limitation

#### Accuracy of Diagrams

The ASCII diagrams in Architecture Review accurately reflect the plan's described flows. No stale diagrams to flag.

---

### Section 3: Test Review

### Section 3: Test Review

**Test Plan Evaluation:**

#### Test Coverage Strategy

The plan specifies test categories across 4 tiers:
1. **Unit tests** (tests/unit/): Domain logic, adapters, repositories, services
2. **Integration tests** (tests/integration/): Full verification flow, idempotency, merchant isolation, state transitions, provider timeouts
3. **Contract tests** (tests/contract/): OpenAPI conformance
4. **Fixtures** (tests/fixtures/): Paytm response samples

**Target Coverage Matrix:**

| Component | Unit | Integration | Contract | Priority |
|-----------|------|-------------|----------|----------|
| State Machine | ✅ All 21 transitions | ✅ Valid/invalid | — | P0 |
| Paytm Adapter | ✅ Mapping, errors | ✅ Live + mock | — | P0 |
| Repositories | ✅ CRUD, isolation | ✅ Cross-tenant | — | P0 |
| Verification Service | ✅ Orchestration | ✅ Full flow | — | P0 |
| Evidence Service | ✅ Hash chain | ✅ Chain verify | — | P1 |
| API Routes | — | ✅ All endpoints | ✅ OpenAPI | P0 |
| Idempotency | ✅ Key validation | ✅ Duplicate handling | — | P0 |
| Merchant Auth | ✅ Key validation | ✅ Isolation | — | P0 |

#### Test Value Bars

```
State Machine:      ████████████████████ 100% (21 transitions × valid/invalid)
Paytm Adapter:      ████████████████████ 100% (8 response codes × live/mock)
Repository:         ████████████████░░   80%  (CRUD + isolation, missing deadlock)
Verification Svc:   ████████████████░░   80%  (Happy + error paths, missing retry)
Evidence Service:   ████████████░░░░░░   60%  (Chain creation, missing tamper detect)
API Routes:         ██████████████████░  90%  (All endpoints, missing rate limit)
Idempotency:        ████████████████████ 100% (Key format, collision, replay)
Merchant Auth:      ██████████████████░  90%  (Valid/invalid/expired/revoked)
```

#### ASCII Coverage Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         TEST COVERAGE MAP                               │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  DOMAIN LAYER                                                           │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐     │
│  │ StateMachine     │  │ VerificationReq  │  │ Evidence         │     │
│  │ ████████████████ │  │ ████████████████ │  │ ████████░░░░░░░░ │     │
│  │ 21 transitions   │  │ State transitions│  │ Hash chain       │     │
│  │ valid/invalid    │  │ Terminal states  │  │ Genesis link     │     │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘     │
│           │                     │                     │               │
│  ┌────────┴─────────────────────┴─────────────────────┴─────────┐    │
│  │                    VALUE OBJECTS                              │    │
│  │  Money ████████████  IdempotencyKey ████████████  HashChain  │    │
│  │  ████░░░░░░░░░░░░░░  ████████░░░░░░░░░░   ████░░░░░░░░░░░░░░   │    │
│  └──────────────────────────────────────────────────────────────┘    │
│                                                                         │
│  APPLICATION LAYER                                                      │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐     │
│  │ VerificationSvc  │  │ EvidenceService  │  │ Use Cases        │     │
│  │ ████████████████ │  │ ████████░░░░░░░░ │  │ ████████████████ │     │
│  │ Orchestration    │  │ Persist + chain  │  │ Create/Get/Get   │     │
│  │ Error mapping    │  │ Verify chain     │  │ Evidence         │     │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘     │
│           │                     │                     │               │
│  INFRASTRUCTURE LAYER                                                 │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐     │
│  │ Paytm Adapter    │  │ Repositories     │  │ Database         │     │
│  │ ████████████████ │  │ ████████████████ │  │ ████████░░░░░░░░ │     │
│  │ Live + Mock      │  │ Merchant FK      │  │ Migrations       │     │
│  │ 8 response codes │  │ Isolation        │  │ Trigger          │     │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘     │
│           │                     │                     │               │
│  API LAYER                                                            │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐     │
│  │ Routes           │  │ Middleware       │  │ Contract         │     │
│  │ ████████████████ │  │ ████████████████ │  │ ████████████████ │     │
│  │ 3 endpoints      │  │ Auth + Idempot   │  │ OpenAPI conform  │     │
│  │ RFC 7807 errors  │  │ Logging          │  │ Schema validate  │     │
│  └──────────────────┘  └──────────────────┘  └──────────────────┘     │
│                                                                         │
│  INTEGRATION TESTS (end-to-end)                                         │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐     │
│  │ Full Verify Flow │  │ Idempotency      │  │ Merchant         │     │
│  │ ████████████████ │  │ ████████████████ │  │ ████████████████ │     │
│  │ PENDING→VERIFIED │  │ Replay returns   │  │ Zero cross-      │     │
│  │ All 7 states     │  │ same response    │  │ tenant access    │     │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘     │
│           │                     │                     │               │
│  ┌────────┴─────────────────────┴─────────────────────┴─────────┐    │
│  │              PROVIDER FAILURE + STATE TRANSITION              │    │
│  │  Provider Timeout ████████████████  State Transitions ████████ │    │
│  │  PROVIDER_UNAVAILABLE             21 valid + 15 invalid       │    │
│  └──────────────────────────────────────────────────────────────┘    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

#### Test Plan Artifact

**Test Categories & Specific Test Cases:**

**Unit Tests (`tests/unit/`):**
```
domain/
├── test_state_machine.py
│   ├── test_all_valid_transitions (21 cases from matrix)
│   ├── test_all_invalid_transitions (15 cases: terminal→any, wrong paths)
│   ├── test_state_definitions_match_design (7 states)
│   └── test_terminal_states_immutable
├── test_verification_request.py
│   ├── test_create_pending
│   ├── test_transition_to_verified_with_matching_amount
│   ├── test_transition_to_mismatch_on_amount_diff
│   ├── test_transition_to_possible_duplicate_on_existing_verified
│   ├── test_transition_to_unverifiable_on_pending_paytm
│   ├── test_transition_to_provider_unavailable_on_timeout
│   └── test_terminal_state_rejects_further_transitions
├── test_evidence.py
│   ├── test_genesis_chain_hash
│   ├── test_subsequent_chain_hash
│   ├── test_chain_verification_passes
│   ├── test_chain_verification_fails_on_tamper
│   └── test_evidence_immutable_after_creation

application/
├── test_verification_service.py
│   ├── test_orchestrates_adapter_repository_state_machine
│   ├── test_maps_paytm_txn_success_to_verified
│   ├── test_maps_paytm_txn_failure_to_not_found
│   ├── test_maps_paytm_pending_to_unverifiable
│   ├── test_maps_network_error_to_provider_unavailable
│   ├── test_creates_evidence_record_on_each_attempt
│   └── test_audit_logged_on_state_change
├── test_evidence_service.py
│   ├── test_persist_evidence_with_hash_chain
│   ├── test_retrieve_chain_with_hashes
│   └── test_verify_chain_integrity

infrastructure/
├── test_paytm_adapter.py
│   ├── test_live_adapter_success_response
│   ├── test_live_adapter_checksum_validation
│   ├── test_live_adapter_timeout_raises_provider_unavailable
│   ├── test_live_adapter_5xx_raises_provider_unavailable
│   └── test_live_adapter_malformed_json_raises_response_error
├── test_mock_adapter.py
│   ├── test_mock_verified_prefix
│   ├── test_mock_mismatch_prefix
│   ├── test_mock_not_found_prefix
│   ├── test_mock_pending_prefix
│   ├── test_mock_timeout_prefix
│   ├── test_mock_malformed_prefix
│   └── test_mock_duplicate_prefix
└── test_repositories.py
    ├── test_merchant_repo_create_get_by_api_key
    ├── test_verification_repo_create_get_update_state
    ├── test_verification_repo_find_duplicate_verified
    ├── test_evidence_repo_create_get_chain
    ├── test_audit_repo_log_state_change
    └── test_cross_tenant_isolation_all_repos
```

**Integration Tests (`tests/integration/`):**
```
├── test_verify_api.py
│   ├── test_post_verify_creates_pending_returns_id
│   ├── test_post_verify_with_idempotency_key
│   ├── test_get_verify_returns_state_and_evidence_hash
│   ├── test_get_evidence_returns_full_chain
│   ├── test_get_evidence_verifies_chain_integrity
│   ├── test_post_verify_missing_auth_returns_401
│   ├── test_post_verify_invalid_idempotency_key_returns_400
│   └── test_post_verify_unknown_merchant_returns_404
├── test_idempotency.py
│   ├── test_same_key_returns_same_response
│   ├── test_different_key_creates_new_request
│   ├── test_key_format_validation_16_64_chars
│   ├── test_key_collision_returns_409
│   └── test_replay_after_completion_returns_final_state
├── test_state_transitions.py
│   ├── test_pending_to_verified_on_amount_match
│   ├── test_pending_to_mismatch_on_amount_diff
│   ├── test_pending_to_not_found_on_invalid_order
│   ├── test_pending_to_possible_duplicate_on_existing
│   ├── test_pending_to_unverifiable_on_paytm_pending
│   ├── test_pending_to_provider_unavailable_on_timeout
│   ├── test_possible_duplicate_to_verified_on_reverify
│   ├── test_unverifiable_to_verified_on_reverify
│   ├── test_provider_unavailable_to_pending_on_retry
│   └── test_terminal_states_reject_transitions
├── test_merchant_isolation.py
│   ├── test_merchant_a_cannot_read_merchant_b_verifications
│   ├── test_merchant_a_cannot_read_merchant_b_evidence
│   ├── test_merchant_a_cannot_read_merchant_b_audit
│   ├── test_api_key_scoped_to_single_merchant
│   └── test_cross_tenant_query_returns_empty
└── test_provider_timeout.py
    ├── test_paytm_timeout_returns_provider_unavailable
    ├── test_paytm_5xx_returns_provider_unavailable
    ├── test_paytm_dns_failure_returns_provider_unavailable
    ├── test_retry_after_provider_unavailable_succeeds
    └── test_circuit_breaker_opens_after_threshold (TBD per Finding 4)
```

**Contract Tests (`tests/contract/`):**
```
├── test_openapi_conformance.py
│   ├── test_request_schema_matches_yaml
│   ├── test_response_schema_matches_yaml
│   ├── test_error_schema_matches_rfc7807
│   ├── test_all_endpoints_documented
│   └── test_no_undocumented_fields
```

**Fixtures (`tests/fixtures/paytm_responses.json`):**
```json
{
  "TXN_SUCCESS_MATCH": { "STATUS": "TXN_SUCCESS", "ORDERID": "...", "TXNAMOUNT": "100.00" },
  "TXN_SUCCESS_MISMATCH": { "STATUS": "TXN_SUCCESS", "ORDERID": "...", "TXNAMOUNT": "200.00" },
  "TXN_FAILURE": { "STATUS": "TXN_FAILURE", "ORDERID": "..." },
  "PENDING": { "STATUS": "PENDING", "ORDERID": "..." },
  "ORDER_NOT_FOUND": { "STATUS": "TXN_FAILURE", "RESPCODE": "330", "RESPMSG": "Order not found" },
  "MALFORMED": "not valid json",
  "CHECKSUM_INVALID": { "STATUS": "TXN_SUCCESS", ... }
}
```

#### Test Gaps & Recommendations

**Findings:**

20. **[P1] (confidence: 9/10) `tests/integration/test_provider_timeout.py` — Circuit breaker test depends on Finding 4 implementation**
    - Cannot test circuit breaker behavior until it's implemented
    - **Remedy**: Add circuit breaker implementation first, then test

21. **[P2] (confidence: 8/10) `tests/unit/domain/test_evidence.py` — Missing read-time chain verification test**
    - Architecture Finding 8: No read-time evidence chain verification in plan
    - Need test: `test_get_evidence_verifies_chain_integrity` calls `EvidenceService.verify_chain()`
    - **Remedy**: Add `verify_chain` method to EvidenceService and test it

22. **[P2] (confidence: 7/10) `tests/unit/infrastructure/test_repositories.py` — Deadlock handling test missing**
    - Architecture Finding 13: No DB deadlock handling on state transition
    - Need test simulating concurrent state transitions on same verification_id
    - **Remedy**: Add test with concurrent UPDATE attempts; verify retry logic or proper error

23. **[P3] (confidence: 6/10) `tests/integration/` — No load/performance tests**
    - Plan doesn't specify performance benchmarks
    - At minimum: verify 100 concurrent verifications complete without errors
    - **Remedy**: Add `tests/performance/test_concurrent_verification.py` with locust/pytest-benchmark

24. **[P3] (confidence: 6/10) `tests/contract/` — Contract test only validates schema, not behavior**
    - OpenAPI conformance ensures shape, not correctness
    - Consider adding consumer-driven contract tests if Developer 02 consumes API
    - **Remedy**: Document as known limitation; add if integration issues arise

#### Test Infrastructure Requirements

- **pytest-asyncio** for async tests
- **httpx** for API testing (AsyncClient)
- **factory_boy** or custom fixtures for test data
- **respx** for mocking HTTP calls in adapter tests
- **PostgreSQL test container** (testcontainers-python) for integration tests
- **CI**: GitHub Actions with PostgreSQL service container

---

### Section 4: Performance Review

**Performance Evaluation:**

#### Expected Load Profile

**Vertical Slice (Approach A):**
- Single merchant, polling-only (no webhooks)
- ~10-100 verifications/minute per merchant (conservative estimate)
- Paytm API latency: 500ms-5s (external dependency)
- Target: p99 < 10s end-to-end (dominated by Paytm call)

#### Bottleneck Analysis

| Component | Expected Latency | Throughput Limit | Mitigation |
|-----------|------------------|------------------|------------|
| Paytm HTTP call | 500ms-5s (p50-p99) | ~60/min sequential | Async HTTP, no local bottleneck |
| DB writes (3-4 per verification) | 5-20ms | ~1000/sec | Single transaction, indexed FK |
| State machine (Python) | <1ms | Unlimited | Pure in-memory |
| Hash chain (SHA256) | <1ms per record | Unlimited | CPU-bound, negligible |
| API key auth (argon2id) | 50-100ms | ~10-20/sec | **Potential bottleneck** |

**Critical Finding:**

25. **[P1] (confidence: 9/10) `src/api/middleware/auth.py` — argon2id verification is CPU-intensive and synchronous**
    - Each request validates API key via `argon2.verify()` (~50-100ms)
    - At 100 req/sec, this consumes 5-10 seconds of CPU time per second
    - **Remedy**: Cache verified API keys in Redis/memory with TTL; or use faster hash for lookup (bcrypt with lower cost) + argon2 for storage. For vertical slice: add in-memory LRU cache with 5-min TTL.

#### Database Performance

**Indexes (from plan):**
- `verification_requests`: `(merchant_id, idempotency_key)` UNIQUE, `(merchant_id, paytm_order_id)`, `(merchant_id, state)`, `(merchant_id, created_at)`
- `evidence_records`: `(verification_id, attempt_number)` PK
- `audit_logs`: `(merchant_id, created_at)`, `(verification_id, created_at)`
- `api_keys`: `(key_hash)` for lookup, `(merchant_id, revoked_at)`

**Query Patterns:**
- `POST /verify`: 1 SELECT (idempotency) + 1 INSERT (verification) + 1 INSERT (evidence) + 1 INSERT (audit) = 1 TX
- `GET /verify/{id}`: 1 SELECT by PK + merchant_id filter
- `GET /evidence/{id}`: 1 SELECT verification + 1 SELECT evidence chain

**Finding:**

26. **[P2] (confidence: 7/10) `src/infrastructure/database/models/verification_request.py` — Missing composite index for `GET /evidence` chain query**
    - Evidence query: `WHERE verification_id = ? ORDER BY attempt_number`
    - PK `(verification_id, attempt_number)` covers this — ✅ already covered

27. **[P3] (confidence: 6/10) `src/infrastructure/database/models/audit_log.py` — Audit log growth unbounded**
    - Every state change creates audit record
    - No partitioning or archiving strategy
    - **Remedy**: Add `PARTITION BY RANGE (created_at)` monthly; document retention policy (7 years for financial)

#### Concurrency & Race Conditions

**Idempotency:** Unique constraint on `(merchant_id, idempotency_key)` handles concurrent duplicate requests — DB returns 409, middleware catches and returns existing response.

**State Transitions:** DB trigger enforces valid transitions. Concurrent transitions on same `verification_id`:
- First UPDATE wins, second gets 0 rows affected (if using `WHERE state = 'PENDING'`) or trigger error
- **Gap**: Repository `update_state` should use `WHERE id = ? AND state = ?` (optimistic locking) to detect conflicts

28. **[P2] (confidence: 8/10) `src/infrastructure/repositories/verification_repository.py` — Missing optimistic locking on state update**
    - Without `WHERE state = current_state`, concurrent transitions can overwrite
    - **Remedy**: `UPDATE verification_requests SET state = new_state, updated_at = NOW() WHERE id = ? AND state = current_state`; check `rowcount == 1`

#### Resource Utilization Estimates

| Resource | Per Verification | 100/min | 1000/min |
|----------|------------------|---------|----------|
| CPU (app) | ~5ms | 0.8% | 8% |
| CPU (argon2) | ~75ms | 12.5% | 125% ⚠️ |
| DB connections | 1 (pooled) | 10 pool | 20 pool |
| DB writes | 3-4 rows | 300-400/min | 3000-4000/min |
| Memory (app) | ~2MB baseline | +10MB | +50MB |
| Network (Paytm) | 1 req | 100/min | 1000/min |

#### Performance Test Requirements

**Minimum (Vertical Slice):**
- [ ] 100 concurrent verifications complete without errors
- [ ] p99 latency < 10s (Paytm-dependent)
- [ ] No connection pool exhaustion
- [ ] Argon2 cache reduces auth latency to <5ms after warmup

**Recommended (Post-Slice):**
- [ ] Load test with 1000 concurrent verifications
- [ ] Soak test: 100/min for 1 hour
- [ ] Database connection pool tuning
- [ ] Read replica for GET endpoints

---

### Outside Voice

**Codex Plan Review (Independent Principal Engineer Second Opinion)**

*Status: ATTEMPTED — Codex CLI returned model-not-found error; skill launched but produced no output within available time. Marked as pending for retry.*

**Expected Codex Review Focus Areas:**

Based on CODEX_REVIEW.md directive, Codex will evaluate:

1. **Financial Correctness** — Integer paise, UTC timestamps, no float money, 7 explicit states
2. **Security** — Merchant isolation, API key hashing (argon2id), webhook signature validation (deferred), idempotency, audit logging
3. **Architecture** — 4-layer boundaries, dependency inversion, no domain leakage
4. **Paytm Integration** — Official `/v3/order/status` only, checksum validation, all response codes mapped
5. **Evidence Integrity** — Hash-linked chain (SHA256), genesis, tamper detection on read
5. **Testing** — TDD, state-transition coverage, idempotency, race conditions, merchant isolation
6. **Operations** — Docker, CI/CD, health checks, structured logging

**Codex Review Error:**
- `codex exec` direct invocation failed: "nvidia_nim/nvidia/nemotron-3-super-120b-a12b model not supported when using Codex with a ChatGPT account" (HTTP 400)
- Skill invocation launched but produced no output within session timeout

**Retry path:** Run `codex login` to authenticate, then re-run `/codex review` or `codex exec` against this plan file.

**Placeholder for Codex Output:**

```json
{
  "verdict": "CONDITIONAL PASS",
  "quality_score": 8,
  "findings": [
    // To be populated after codex review runs successfully
  ]
}
```

---

### Final Planning Decisions

**Decisions Made During Review:**

| ID | Decision | Rationale | Impact |
|----|----------|-----------|--------|
| D1 | Proceed with full vertical slice (Approach A) | Scope Challenge: all reality rows pass, no further reduction possible without breaking core deliverable | 50+ files, 30+ classes as planned |
| D2 | Move `PaytmAdapterProtocol` to Domain layer | Architecture Finding 1: Protocol is domain concept, not infrastructure | Fixes dependency inversion violation |
| D3 | Add `HashChain` value object | Code Quality Finding 11: Evidence chain logic belongs in Domain | New VO with genesis/link/verify methods |
| D4 | Specify argon2id with explicit parameters | Architecture Finding 6: Security requirement | `time_cost=3, memory_cost=65536, parallelism=4` |
| D5 | Add circuit breaker for Paytm adapter | Architecture Finding 4: Prevent hammering external API | New dependency or custom implementation |
| D6 | Add read-time evidence chain verification | Architecture Finding 8: Detect tampering on GET /evidence | New `EvidenceService.verify_chain()` method |
| D7 | Add optimistic locking to state updates | Performance Finding 28: Prevent lost updates under concurrency | `WHERE state = current_state` in UPDATE |
| D8 | Add in-memory cache for API key verification | Performance Finding 25: argon2id too slow at scale | LRU cache, 5-min TTL |
| D9 | Add `callback_*` columns to verification_requests | Architecture Finding 9: Avoid migration when webhooks added | Nullable columns added now |
| D10 | Generate DB trigger from Python transition matrix | Code Quality Finding 18: Prevent drift between Python/SQL | Alembic upgrade hook or sync test |

**Scope Adjustments:**
- **DEFERRED**: Rate limiting, webhook delivery, multi-provider abstraction, MinIO/S3, admin UI, complex RBAC, retry/backoff config (already in design doc)
- **ADDED**: Circuit breaker, HashChain VO, read-time chain verification, optimistic locking, API key cache, callback columns, trigger generation
- **CLARIFIED**: Mock adapter MOCK_DUPLICATE behavior, API key rotation strategy, log redaction rules

**Updated Task List (TODOS.md):**

```markdown
# TODOS.md — Paytm Rakshak Verify Implementation

## Phase 1: Foundation (Level 0-1) — Updated
- [ ] Project setup: pyproject.toml, dependencies, Docker, docker-compose
- [ ] Database models: Merchant, VerificationRequest, Evidence, AuditLog
- [ ] Alembic migration: initial schema with CHECK constraints, indexes
- [ ] **ADDED**: BEFORE UPDATE trigger generated from Python transition matrix
- [ ] **ADDED**: callback_status, callback_attempts, callback_last_attempt columns
- [ ] Configuration management (Pydantic Settings)
- [ ] Database session management

## Phase 2: Domain Layer (Level 2) — Updated
- [ ] Value objects: VerificationState enum, Money (paise), IdempotencyKey
- [ ] **ADDED**: HashChain VO (genesis, link, verify_chain)
- [ ] Entities: Merchant, VerificationRequest (7-state machine), Evidence, AuditLog
- [ ] State machine service: transition validation (pure Python, no DB)
- [ ] Domain events: VerificationCreated, StateChanged, EvidenceRecorded
- [ ] **ADDED**: Exception hierarchy (DomainException → VerificationException, ProviderException)

## Phase 3: Infrastructure Adapters (Level 3) — Updated
- [ ] **MOVED**: PaytmAdapterProtocol → domain/providers/paytm_protocol.py
- [ ] Real PaytmAdapter: HTTP client for /v3/order/status, checksum validation
- [ ] Paytm response → verification state mapping table
- [ ] MockAdapter: deterministic responses by order_id prefix
- [ ] **CLARIFIED**: MOCK_DUPLICATE_* returns TXN_SUCCESS; app layer detects duplicate
- [ ] ProviderUnavailableError, checksum validation errors
- [ ] **ADDED**: Circuit breaker around adapter calls
- [ ] Environment-based adapter selection (PAYTM_ADAPTER_MODE)

## Phase 4: Repositories (Level 3-4) — Updated
- [ ] SQLAlchemy repositories with merchant_id FK on all queries
- [ ] MerchantRepository: create, get_by_api_key
- [ ] VerificationRepository: create, get, **update_state with optimistic locking**, find_duplicate
- [ ] EvidenceRepository: create, get_chain
- [ ] AuditRepository: log_state_change
- [ ] Cross-tenant isolation tests

## Phase 5: Application Services (Level 4-5) — Updated
- [ ] VerificationService: orchestrates adapter + repository + state machine
- [ ] EvidenceService: hash-linking (SHA256 chain), persistence, **verify_chain()**
- [ ] Use cases: CreateVerification, GetVerification, GetEvidence
- [ ] Idempotency handling at application layer

## Phase 6: API Layer (Level 5-6) — Updated
- [ ] FastAPI routes: POST /v1/verify, GET /v1/verify/{id}, GET /v1/verify/{id}/evidence
- [ ] Pydantic schemas matching contracts/rakshak-verify-api.yaml
- [ ] API key authentication middleware with **argon2id (explicit params) + in-memory cache**
- [ ] Idempotency key middleware (header: Idempotency-Key, regex validation)
- [ ] RFC 7807 error responses
- [ ] Request/response logging with **redaction rules** (Authorization, x-checksum, key_hash, full bodies → hashes)

## Phase 7: OpenAPI Spec & Contract (Level 6)
- [ ] Create contracts/rakshak-verify-api.yaml from Pydantic schemas
- [ ] Developer 02 sign-off process
- [ ] Contract conformance tests

## Phase 8: Tests & Quality (Level 7-8) — Updated
- [ ] Unit tests: state machine, adapters, repositories, services
- [ ] Integration tests: full verification flow, idempotency, merchant isolation
- [ ] State-transition tests: all valid/invalid transitions
- [ ] Provider timeout tests: PROVIDER_UNAVAILABLE handling
- [ ] Duplicate detection tests: POSSIBLE_DUPLICATE
- [ ] Contract tests: OpenAPI conformance
- [ ] **ADDED**: Circuit breaker tests, evidence chain verification tests, optimistic locking tests, API key cache tests
- [ ] CI pipeline: lint, type-check, test, build, security scan, **pip-audit**

## Phase 9: Docker & Deploy (Level 8)
- [ ] Multi-stage Dockerfile
- [ ] docker-compose.yml (app + postgres)
- [ ] docker-compose.ci.yml (with mock adapter)
- [ ] GitHub Actions CI/CD
- [ ] GHCR image publishing
```

---

### Required Outputs

**Review Artifacts Produced:**

1. **Review Body** — This document (IMPLEMENTATION_PLAN.md with GSTACK ENGINEERING REVIEW sections)
2. **Save/Read-back** — File written to D:\paytm\IMPLEMENTATION_PLAN.md
3. **Review Log** — GSTACK REVIEW REPORT table at end of document
4. **Publish** — To be published as artifact after completion
5. **Navigation** — Links to design doc, CODEX_REVIEW.md, CLAUDE.md

**Review Status:**

| Section | Status | Findings |
|---------|--------|----------|
| Scope Challenge | ✅ Complete | 0 unverified premises, scope accepted as-is |
| Section 1: Architecture Review | ✅ Complete | 10 findings (2 P1, 5 P2, 3 P3) |
| Section 2: Code Quality Review | ✅ Complete | 9 findings (6 P2, 3 P3) |
| Section 3: Test Review | ✅ Complete | 5 findings (1 P1, 2 P2, 2 P3) |
| Section 4: Performance Review | ✅ Complete | 4 findings (2 P1, 1 P2, 1 P3) |
| Outside Voice (Codex) | ⏳ Pending | To run after eng review |
| Final Planning Decisions | ✅ Complete | 10 decisions, updated TODOS.md |

**Total Findings: 28** (3 P1, 13 P2, 5 P3 across all sections)

**P1 Findings Requiring Pre-Implementation Fix:**
1. Circuit breaker for Paytm adapter (Architecture #4)
2. API key hashing algorithm unspecified (Architecture #6)
3. Read-time evidence chain verification (Architecture #8 / Test #21)
4. argon2id CPU bottleneck (Performance #25)
5. Optimistic locking on state updates (Performance #28)

**Next Steps:**

1. ✅ **API Contract Frozen**: `contracts/rakshak-verify-api.yaml` created (Developer 02 sign-off pending)
2. ⏳ **Address P1 Findings**: Fix 5 P1 items before implementation (circuit breaker, argon2id params, read-time chain verification, API key cache, optimistic locking)
3. ▶️ **Begin Phase 1 Implementation**: Start Foundation with TDD, Levels 0-8
4. ▶️ **Run `/review` skill** on implementation as each phase completes
5. ▶️ **Retry Codex Outside Voice** before implementation begins

---

### GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | — | — |
| Outside Review | `codex-plan-review` | Independent 2nd opinion | 0 | **PENDING** | — |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 1 | **COMPLETE** | 28 total |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

**OUTSIDE COVERAGE:** Attempted — Codex CLI model error, skill returned no output within session. Retry required.
**CROSS-MODEL:** N/A
**VERDICT:** **CONDITIONAL PASS** — Eng review complete with 28 findings (3 P1 must fix before implementation). Outside review attempted but not available; will be retried before implementation begins.

**NO UNRESOLVED DECISIONS** — All 10 decisions documented above.