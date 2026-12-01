# AgentHub Progress

## Status summary

- **Current phase:** Phase 1 — Project Foundation complete; Phase 2 is next
- **Current task:** Task 008 — Workspace Tenancy and RBAC
- **Project state:** Phase 1 authenticated multi-tenant backend deliverable implemented and verified
- **Application state:** FastAPI, PostgreSQL persistence, authentication, workspace tenancy, invitations, membership management, and RBAC are implemented
- **Last updated:** 2026-12-01

Only confirmed work is recorded as complete. Planned features are not evidence of implementation.

## Confirmed completed setup

| Item | Status | Evidence |
| --- | --- | --- |
| GitHub repository created by the developer | Complete | Reported by the developer. |
| Local Git repository initialized | Complete | Git metadata is present and the repository reports a valid branch and commit. |
| Personal GitHub SSH authentication verified | Complete | Reported by the developer. |
| Python 3.12.13 available | Complete | Reported by the developer. |
| `uv` available | Complete | Reported by the developer. |
| Docker Engine installed and running | Complete | Docker Engine 28.1.1 was reached through the `default` context on 2026-11-27. |
| Docker group membership configured | Complete | Reported by the developer. |
| Repository branch setup | Complete | Reported by the developer. Current inspected branch: `feat/project-foundation`. |

## Pending engineering tasks

- Add type checking when the backend foundation expands beyond the initial API.
- Begin the approved Phase 2 advanced RAG vertical slice.

## Module status

### Application and platform modules

| Module | Planned phase | Status | Evidence |
| --- | --- | --- | --- |
| Next.js frontend | 7 | Not started | No frontend application exists. |
| FastAPI backend foundation | 1 | Complete | Python 3.12 uv project, typed settings, application factory, versioned routing, liveness endpoint, global exception handling, structured logging, correlation IDs, CORS, OpenAPI documentation, tests, and Ruff checks verified in Tasks 002–004. |
| Authentication | 1 | Complete | Registration, login, access JWTs, hashed rotating refresh tokens, reuse detection, logout, session revocation, protected dependencies, and PostgreSQL concurrency tests pass. |
| Users | 1 | Complete | Global user identity, registration, normalized unique email lookup, `GET /users/me`, sessions, and workspace memberships are implemented. |
| Workspaces/organizations | 1 | Complete | Transactional creation with owner membership, authorized listing/details, updates, owner-only deletion, stateless switching, and validated header context pass PostgreSQL integration coverage. |
| Memberships and RBAC | 1 | Complete | OWNER, ADMIN, and MEMBER permissions; hashed invitations; transactional acceptance; member listing/removal; role updates; owner protection; and tenant-isolation denials are implemented and verified. |
| PostgreSQL persistence | 1 | Complete | Healthy local PostgreSQL 16 container, async SQLAlchemy engine/sessions, Alembic baseline, readiness endpoint, rollback behavior, and integration tests verified. |
| Redis caching and job coordination | 1–2 | Not started | No configuration or implementation exists. |
| Qdrant vector storage | 2 | Not started | No configuration or implementation exists. |
| Document storage | 2 | Not started | No implementation exists. |
| Documents and versioning | 2 | Not started | No implementation exists. |
| Document ingestion | 2 | Not started | No implementation exists. |
| Retrieval and Advanced RAG | 2 | Not started | No implementation exists. |
| Conversations and memory | 4 | Not started | No implementation exists. |
| Agent orchestration | 4 | Not started | No implementation exists. |
| MCP integrations | 3 | Not started | No implementation exists. |
| Ticket management | 3–4 | Not started | No implementation exists. |
| Human approvals | 4 | Not started | No implementation exists. |
| AI evaluations | 5 | Not started | No implementation exists. |
| Audit logs | 6 | Not started | No implementation exists. |
| Security and guardrails | 1–6 | Not started | No implementation exists. |
| Background processing/Celery | 2 | Not started | No implementation exists. |
| Synthetic enterprise dataset | 2 | Not started | No dataset exists. |
| Automated backend tests | 1–8 | In progress | Thirty-six tests pass: 31 deterministic tests and 5 PostgreSQL integration tests, including authentication concurrency, migration round-trip, workspace isolation, invitation, switching, and RBAC coverage. |
| Frontend/Playwright tests | 7–8 | Not started | No test suite exists. |
| Dockerized local application | 1–8 | In progress | PostgreSQL is configured in Compose; the API and later infrastructure services are not containerized. |
| CI/CD | 8 | Not started | No workflow exists. |
| Public demo deployment | 8 | Not started | No deployment has been performed. |

### Specialized agent modules

| Module | Planned phase | Status | Evidence |
| --- | --- | --- | --- |
| Supervisor Agent | 4 | Not started | No implementation exists. |
| Knowledge Agent | 4 | Not started | No implementation exists. |
| Research Agent | 4 | Not started | No implementation exists. |
| Developer Agent | 4 | Not started | No implementation exists. |
| Action Agent | 4 | Not started | No implementation exists. |
| Verification Agent/workflow | 4 | Not started | No implementation exists. |

## Blockers and unverified prerequisites

- The active `desktop-linux` Docker context is offline. The system Docker Engine and PostgreSQL container are reachable through the `default` context.
- No other blocker has been confirmed.

## Task 008 — Workspace Tenancy and RBAC

### Implemented

- Added UUID-backed Workspace, WorkspaceMember, and Invitation ORM models with explicit bidirectional relationships and module ownership.
- Added PostgreSQL enums for OWNER, ADMIN, MEMBER and invitation state, plus an Alembic migration with explicit foreign-key deletion behavior.
- Enforced globally unique canonical workspace slugs, unique workspace membership, a database-level single-owner constraint, normalized invitation emails, unique hashed tokens, and one pending invitation per workspace/email.
- Made workspace creation and owner membership creation one transaction.
- Added authenticated workspace creation, authorized listing and details, OWNER/ADMIN updates, and OWNER-only deletion.
- Added stateless workspace switching and an `X-Workspace-ID` dependency that resolves only an authenticated current membership; non-members receive the same not-found response regardless of workspace existence.
- Added invitation creation with random one-time token delivery and SHA-256-only persistence, email-bound acceptance with row locking, expiry checks, and transactional membership creation.
- Added member listing, bounded member removal, owner-only role updates, and safeguards preventing owner invitation, demotion, removal, or unsupported ownership transfer.
- Implemented explicit OWNER, ADMIN, and MEMBER permission dependencies. Admins can manage settings and ordinary members but cannot grant elevated roles; members have authorized read access and may leave without administering others.
- Added two ephemeral fictional PostgreSQL test tenants, Acme Research Lab and Globex Legal Office, to prove list/detail/header-context isolation and prevent unauthorized switching.
- Documented all workspace, invitation, membership, switching, and role endpoints and their security contract.
- Marked the Phase 1 deliverable complete because the authenticated multi-tenant backend now passes its required lifecycle, authorization, and persistence verification.

### Verification evidence

Commands were run from `apps/backend` with a writable temporary uv cache. PostgreSQL tests used the existing dedicated local `agenthub_test` database.

| Command or check | Actual result |
| --- | --- |
| `uv run ruff check .` | Passed: all checks passed. |
| `uv run ruff format --check .` | Passed after formatting the new files. |
| `uv run python -m compileall -q app tests` | Passed. |
| `uv run alembic check` | Passed: no new upgrade operations detected. |
| `uv run pytest -v` | Passed: 36 tests, including 5 PostgreSQL integration tests. |
| Migration round trip | Passed: `base → head → base → head`, ending at `f4c3b2a19087`. |
| Cross-workspace access | Globex identity received HTTP 404 for Acme detail, header context, and switch attempts. |
| Unauthorized role changes | MEMBER and ADMIN elevation attempts received HTTP 403; owner demotion/removal and ADMIN workspace deletion were denied. |
| Invitation security | Raw invitation token was absent from persistence; its SHA-256 digest matched, and a different authenticated email could not accept it. |

The full HTTP suite was run outside the managed filesystem sandbox because the recorded AnyIO/TestClient sandbox limitation remains. One upstream Starlette TestClient deprecation warning and existing short local JWT fixture warnings remain; no dependency was changed for this phase.

### Remaining work

- No Phase 1 workspace/RBAC implementation remains pending.
- Workspace UI and browser-level switching remain intentionally scheduled for Phase 7.
- Phase 2 document, Qdrant, ingestion, retrieval, and advanced RAG work remains pending.
- All 31 AI learning objectives remain pending because this phase implemented application security and tenancy foundations rather than an AI capability's full verification criteria.

## Task 007 — Authentication and Session Security

### Implemented

- Added UUID-backed User, Session, and RefreshToken ORM models and an Alembic migration with explicit constraints, indexes, and foreign-key deletion behavior.
- Added validated registration, login, refresh, logout, token, and public user schemas.
- Added normalized user repository lookups and database-enforced duplicate email protection.
- Added Argon2id password hashing and verification through `pwdlib`.
- Added short-lived signed JWT access tokens carrying user and session identifiers.
- Added opaque refresh tokens with SHA-256-only database storage, transactional row-locked rotation, replacement lineage, and reuse detection.
- Revoked the entire token family/session after refresh-token reuse and during logout.
- Defined access-token revocation behavior: each protected request validates the backing session, so session revocation invalidates its access tokens immediately without a token deny-list.
- Added a reusable current-user dependency, `GET /api/v1/users/me`, and a minimal protected-route contract.
- Added focused HTTP, security, lifecycle, migration, revoked/expired token, and simultaneous-refresh tests.

### Verification evidence

Commands were run from `apps/backend` with a writable temporary uv cache. PostgreSQL tests used the dedicated local `agenthub_test` database.

| Command or check | Actual result |
| --- | --- |
| `uv run pytest -m 'not integration' -q` | Passed: 28 tests passed. |
| `uv run pytest -m integration -v` | Passed: 4 tests passed, including concurrent refresh and migration round trip. |
| `uv run alembic upgrade head` | Passed against the dedicated test database. |
| Concurrent refresh | Exactly one rotation succeeded; the replay was detected and revoked the session. |
| Refresh-token storage | Tests and model contract verify only a 64-character SHA-256 digest is persisted. |

### Remaining work

- Authentication UI is intentionally deferred to Phase 7.
- Workspace membership, tenant isolation, and RBAC remain required for the Phase 1 deliverable.
- The upstream Starlette TestClient deprecation warning remains; no unrelated dependency migration was introduced.
- No Git commit was created automatically. Suggested commit: `feat(auth): add secure session authentication`.

## Task 006 — Async Persistence Infrastructure

### Implemented

- Added and locked SQLAlchemy with asyncio support, asyncpg, and Alembic.
- Added required, secret-typed `AGENTHUB_DATABASE_URL` configuration.
- Configured an asynchronous engine with connection pre-ping and hidden SQL parameters.
- Configured an async session factory with explicit transaction ownership and retained state after commits.
- Added a request-scoped FastAPI database dependency that rolls back failed work and never commits implicitly.
- Added the shared SQLAlchemy declarative base and central model import registry for Alembic discovery.
- Initialized Alembic with an async migration environment that shares application settings and ORM metadata.
- Generated and applied an intentionally empty persistence baseline revision; business tables remain owned by future modules.
- Added `GET /api/v1/ready`, which executes `SELECT 1` and reports readiness only when PostgreSQL is reachable.
- Added tests for secret handling, readiness behavior, real database connectivity, failure rollback, and migration upgrade/downgrade.
- Documented configuration, endpoints, migration commands, and integration test usage.

### Verification evidence

| Command or check | Actual result |
| --- | --- |
| PostgreSQL container health | Healthy; `pg_isready` reported the database accepts connections. |
| Full backend test suite | Passed: 21 tests, including real readiness/connectivity and `base → head → base → head` migration verification; 1 existing upstream Starlette deprecation warning. |
| Transaction rollback | Passed: exception path awaited `AsyncSession.rollback()` exactly once. |
| `uv run alembic upgrade head` | Passed against the development database. |
| `uv run alembic current` | `3333e5fee530 (head)`. |
| `uv run alembic check` | Passed: no new upgrade operations detected. |
| `uv run ruff check .` | Passed after formatting generated Alembic files. |

### Remaining work

- Implement the first business-owned ORM models and migrations with authentication and workspace modules.
- Add tenant-isolation and authorization tests when tenant-owned persistence is introduced.
- The upstream Starlette TestClient deprecation warning remains; unrelated dependency changes were not introduced.

## Task 005 — Local PostgreSQL Infrastructure

### Implemented

- Added a root Compose configuration with a PostgreSQL 16 Alpine service.
- Bound the database to loopback only, with configurable host port `5432`.
- Required database name, user, and password through root environment variables rather than embedding credentials in Compose.
- Added a root `.env.example` with local-development variable names and a replaceable sample password.
- Added a Docker-managed named volume so database files survive container replacement.
- Added a `pg_isready` health check with startup grace period, interval, timeout, and bounded retries.
- Documented startup, status, shutdown, Docker context selection, and destructive volume removal behavior.

### Verification evidence

| Command or check | Actual result |
| --- | --- |
| `docker --context default version` | Client and server reached successfully; Docker Engine 28.1.1. |
| `docker --context default run --rm hello-world` | Passed; the Engine pulled and executed a disposable container successfully. |
| `docker compose version` | Docker Compose v2.24.6-desktop.1 is installed. |
| Active Docker context | `desktop-linux`; its Docker Desktop daemon is not running. |
| Default Docker context | Reachable system engine; one unrelated `formio-ce` container was running. |
| Host port `5432` check | `ss` reported no listening socket; the default PostgreSQL port is available. |
| `docker --context default compose --env-file .env.example config` | Passed; service, loopback port, health check, and named volume resolved successfully. |

### Remaining work

- PostgreSQL startup and backend persistence integration were subsequently completed and verified in Task 006.
- Authentication, tenant-aware workspaces, RBAC, and the remaining Phase 1 deliverable are still pending.

## Task 004 — Foundation API Hardening

### Implemented

- Configured standard-library JSON logging with UTC timestamps, severity, logger name, message, request fields, correlation IDs, and exception information.
- Added request middleware that accepts valid UUID correlation IDs, generates replacements for missing or invalid values, returns `X-Correlation-ID` on every HTTP response, and logs request completion and duration.
- Preserved correlation context and CORS processing for unexpected HTTP 500 responses through an application exception boundary.
- Configured settings-driven CORS with an explicit local Next.js development origin, credential support, all methods, and all request headers.
- Rejected insecure configuration that combines credentialed CORS with a wildcard origin.
- Extended the consistent API error envelope with the request correlation ID.
- Documented all prefixed environment variables and corrected earlier unprefixed fixture and README examples.
- Added six tests for correlation propagation, invalid-ID replacement, allowed and rejected CORS preflights, JSON log structure, and unsafe wildcard CORS configuration.

### Verification evidence

Commands were run from `apps/backend` with `UV_CACHE_DIR` set to a temporary writable directory.

| Command or check | Actual result |
| --- | --- |
| `uv run ruff check .` | Passed: `All checks passed!` |
| `uv run ruff format --check .` | Passed: 18 files already formatted. |
| `uv run pytest -v` | Passed outside the managed filesystem sandbox: 16 tests passed with 1 upstream Starlette deprecation warning. |
| CORS behavior | Configured origin accepted; unconfigured origin rejected; credentialed wildcard configuration rejected. |
| Correlation behavior | Valid UUID preserved; invalid ID replaced; response header, error body, and structured logs share the request ID. |

The managed filesystem sandbox restriction on FastAPI TestClient remains unchanged, so the full suite was run outside it. No external service, Docker container, API key, network API, or new dependency was used.

### Remaining work

- The Phase 1 deliverable remains incomplete; authentication, tenant-aware workspaces, RBAC, persistence, and local infrastructure are pending.
- The upstream Starlette TestClient deprecation warning remains; dependency changes were not introduced for this task.
- All 31 core AI learning objectives remain pending because these capabilities are backend foundation work.

## Task 003 — Global Exception Handling

### Implemented

- Added a typed, consistent JSON error envelope for API failures.
- Added global handlers for HTTP errors, request validation failures, and unexpected exceptions.
- Preserved HTTP status codes and headers while normalizing framework HTTP errors.
- Included structured validation details for invalid requests.
- Logged unexpected exceptions while returning a fixed HTTP 500 response that does not expose internal exception details.
- Registered the handlers through the existing application factory so every application instance uses the same contract.
- Added three deterministic tests covering 404 normalization, validation errors, and safe unexpected-error responses and logging.
- Corrected the existing environment override test to use the configured `AGENTHUB_` prefix.

### Verification evidence

Commands were run from `apps/backend` with `UV_CACHE_DIR` set to a temporary writable directory.

| Command or check | Actual result |
| --- | --- |
| `uv run ruff check .` | Passed: `All checks passed!` |
| `uv run ruff format --check .` | Passed: 15 files already formatted. |
| `uv run pytest -v` | Passed outside the managed filesystem sandbox: 10 tests passed with 1 upstream Starlette deprecation warning. |
| Unexpected exception response | Verified HTTP 500 with a stable public message and no internal exception text. |

The managed filesystem sandbox again prevented FastAPI TestClient's AnyIO portal from completing. The full suite passed outside that sandbox. No external service, Docker container, API key, or network API was used.

### Remaining work

- The Phase 1 deliverable remains incomplete; authentication, tenant-aware workspaces, RBAC, persistence, and local infrastructure are pending.
- The upstream Starlette TestClient deprecation warning remains; dependency changes were not introduced for this task.
- All 31 core AI learning objectives remain pending because global exception handling is backend foundation work rather than practical implementation of those objectives.

## Task 002 — Monorepo and FastAPI Foundation

### Implemented

- Established top-level boundaries for backend, future frontend, MCP servers, datasets, infrastructure, scripts, documentation, and workflows.
- Initialized `apps/backend` as an independent Python 3.12 uv project with a project-local virtual environment and lockfile.
- Added FastAPI, Uvicorn with standard extras, and Pydantic Settings as runtime dependencies.
- Added Pytest, HTTPX, and Ruff in the development dependency group.
- Implemented typed settings, validated application environments, optional `.env` loading, and a replaceable cached settings provider.
- Implemented the FastAPI application factory, version 1 router, typed liveness response, and `GET /api/v1/health`.
- Added seven deterministic tests covering health status and schema, configuration propagation and overrides, OpenAPI, 404 behavior, and invalid environment rejection.
- Added Ruff and Pytest configuration.
- Added root and backend usage documentation, ADR-001, and the FastAPI foundation learning note.

### Verification evidence

Commands were run from `apps/backend` unless noted otherwise.

| Command or check | Actual result |
| --- | --- |
| `uv sync --locked` | Passed; lockfile resolved and 30 packages installed in the project `.venv`. |
| `uv run python --version` | `Python 3.12.13` |
| `uv run ruff check .` | Passed: `All checks passed!` |
| `uv run ruff format --check .` | Passed: 13 files already formatted. |
| `uv run pytest -v` | Passed outside the managed filesystem sandbox: 7 tests passed with 1 upstream Starlette deprecation warning. |
| `GET /api/v1/health` | HTTP 200 with `{"status":"healthy","service":"AgentHub API","version":"0.1.0"}`. |
| `GET /docs` | HTTP 200. |
| `GET /redoc` | HTTP 200. |
| `GET /openapi.json` | HTTP 200 and contains `/api/v1/health`. |
| Temporary Uvicorn process | Stopped after endpoint verification. |

The managed filesystem sandbox prevented AnyIO's TestClient portal and loopback HTTP connections from waking. The same tests and endpoint checks passed outside that sandbox. No external service, Docker container, API key, or network API was used by the tests.

### Remaining work and next task

- The Phase 1 deliverable is not complete; authentication, tenant-aware workspaces, RBAC, persistence, and local infrastructure remain pending.
- All 31 core AI learning objectives remain pending because this task implemented backend engineering foundations only.
- Next planned implementation: an explicitly approved Phase 1 persistence/infrastructure task covering PostgreSQL, SQLAlchemy, and Alembic. No database work was performed in Task 002.

## Task 001 documentation verification evidence

- Repository inspection: completed on branch `feat/project-foundation`.
- Roadmap verification: all eight ordered phase headings are present.
- Learning tracker verification: all 31 numbered core AI objective rows are present and marked `Pending`.
- Ignore verification: `.env` and `.env.local` are ignored; `.env.example` is not ignored.
- Whitespace verification: `git diff --check` passed.
- Scope verification: `README.md` and `docs/MASTER_SPEC.md` were not modified.
- Application implementation verification: not applicable; no application code was created in this task.
