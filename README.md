# Paytm Rakshak

Payment verification platform for Paytm merchants (`src/rakshak_verify/` FastAPI backend + `frontend/` Next.js App Router UI + `modules/ai_gateway/` Gemini evidence extraction engine).

## Repository Layout

- `src/rakshak_verify/` — Python FastAPI backend, domain state machine, Paytm adapters, and `modules/ai_gateway/` (Gemini extraction).
- `frontend/` — Next.js 15 App Router + TypeScript frontend with HttpOnly cookie BFF routes (`/api/auth/*`, `/api/verify*`, `/api/notifications*`).
- `contracts/rakshak-verify.openapi.json` — generated OpenAPI contract for the implemented API.
- `docs/api/verify-workflow.md` — JWT contract, persistence, reconciliation, and webhooks.
- `tests/` — Backend unit and integration tests.

## Quick Start

On Windows, run `start.bat` to start the backend and frontend. The launcher uses npm and creates a local `.env` with a random JWT secret if needed. With Docker Desktop running, it starts and migrates the bundled development database. For a custom database, apply migrations using the backend setup below.

### 1. Frontend (`frontend/`)

```bash
cd frontend
cp .env.example .env.local
pnpm install
pnpm dev
```

- App runs at `http://localhost:3000`.
- `BACKEND_API_URL` in `frontend/.env.local` defaults to `http://localhost:8000`.
- Checks: `pnpm typecheck`, `pnpm lint`, `pnpm test`, `pnpm build`.

### 2. Backend (Python 3.11+ and PostgreSQL)

Install the package, copy `.env.example` to `.env`, and set `DATABASE_URL` and a unique random `JWT_SECRET_KEY` of at least 32 characters. Configure `NEXT_PUBLIC_AUTH_MODE=backend` in the frontend environment.

```bash
python -m pip install -e ".[dev]"
python -m alembic upgrade head
python -m rakshak_verify.provision --merchant-name "My merchant" --username admin
python -m uvicorn rakshak_verify.main:app --reload
```

The provisioning command prompts for the initial administrator password. Sign in with that account in the frontend. Public registration is disabled; tenant administrators can provision further users through the authenticated registration API.

Development defaults to the mock payment adapter. Order IDs beginning with `VERIFIED_`, `MISMATCH_`, `PENDING_`, `NOT_FOUND_`, or `UNAVAILABLE_` exercise those outcomes and remain visibly simulated. Production/staging require live mode with Paytm MID, key, and internal merchant ID mapping. Gemini can be unconfigured; the UI reports extraction unavailability while the provider lookup remains independent.

```bash
python -m pytest -q
python scripts/export_openapi.py
```

Set `VERIFY_TEST_DATABASE_URL` to an isolated PostgreSQL database to include the migration/concurrency integration checks. See the [audit completion report](docs/development/verify-audit-completion.md) for validation and live-provider release checks.

Server-side AI environment variables (never expose to browser):
- `GEMINI_API_KEY` — Required for live Gemini extraction calls.
- `GEMINI_MODEL` — Default `gemini-2.5-flash`.
- `GEMINI_TIMEOUT_SECONDS` — Default `15.0`.
- `GEMINI_MAX_RETRIES` — Default `2`.

## Current Integration Notes

- **Security boundary:** AI extraction (`ExtractionOutcome`) is strictly untrusted supporting evidence and never sets `VERIFIED`. Only backend provider reconciliation may issue `VERIFIED`.
- **Shield & Resolve:** Authenticated analysis and grievance workflows support actual inputs and explicit development mock data. See [workflow contracts](docs/api/shield-resolve.md).
