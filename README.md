# Paytm Rakshak

Payment verification platform for Paytm merchants (`src/rakshak_verify/` FastAPI backend + `frontend/` Next.js App Router UI + `modules/ai_gateway/` Gemini evidence extraction engine).

## Repository Layout

- `src/rakshak_verify/` — Python FastAPI backend, domain state machine, Paytm adapters, and `modules/ai_gateway/` (Gemini extraction).
- `frontend/` — Next.js 15 App Router + TypeScript frontend with HttpOnly cookie BFF routes (`/api/auth/*`, `/api/verify*`, `/api/notifications*`).
- `contracts/rakshak-verify-api.yaml` — OpenAPI contract.
- `tests/` — Backend unit and integration tests.

## Quick Start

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

### 2. Backend & AI Extraction Tests

```bash
# Set PYTHONPATH=src and run AI extraction unit tests (offline via httpx.MockTransport)
PYTHONPATH=src python -m pytest tests/unit/ai -v
```

Server-side AI environment variables (never expose to browser):
- `GEMINI_API_KEY` — Required for live Gemini extraction calls.
- `GEMINI_MODEL` — Default `gemini-2.5-flash`.
- `GEMINI_TIMEOUT_SECONDS` — Default `15.0`.
- `GEMINI_MAX_RETRIES` — Default `2`.

## Current Integration Notes

- **Security boundary:** AI extraction (`ExtractionOutcome`) is strictly untrusted supporting evidence and never sets `VERIFIED`. Only backend provider reconciliation may issue `VERIFIED`.
- **Shield & Resolve:** Deferred until the end-to-end Verify workflow passes integration tests.
