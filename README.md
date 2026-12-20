# ORBYNIX Backend

A FastAPI backend for ORBYNIX – AI Business Operating System. Production data is stored in Supabase and accessed server-side through the Supabase REST API.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
cp .env.example .env
# Set ORBYNIX_SUPABASE_SERVICE_ROLE_KEY and ORBYNIX_TENANT_ID in .env first.
uvicorn app.main:app --reload
```

Interactive API documentation is available at `http://localhost:8000/docs`.

## Render deployment

For a Render Python service using Poetry, use `poetry install` as the build command and `poetry run uvicorn app.main:app --host 0.0.0.0 --port $PORT` as the start command. The Poetry package configuration explicitly includes the `app` package, so the project installs successfully during deployment.

## Endpoints

- `GET /health` – service health and version.
- `GET /api/v1/overview` – live KPIs and focus items from Supabase.
- `GET /api/v1/customers` – tenant-scoped customer collection from Supabase.
- `GET /api/v1/tasks` – tenant-scoped task collection from Supabase.
- `GET /api/v1/me` – configured workspace member from Supabase.

All API errors use `{ "error": { "code", "message", "request_id", "details" } }`. Every response carries an `X-Request-ID`; callers may provide one or the server generates it.

## Production data and security

Apply the Supabase migration `create_orbynix_production_workspace` before starting the API. It creates `tenants`, `customers`, `tasks`, and `workspace_members`, seeds the initial ORBYNIX workspace content, adds tenant indexes, and enables RLS. Configure `ORBYNIX_SUPABASE_URL`, `ORBYNIX_SUPABASE_SERVICE_ROLE_KEY`, and `ORBYNIX_TENANT_ID` in Render. The service role key is backend-only and must never be exposed as a `NEXT_PUBLIC_*` or `VITE_*` variable.

The API uses the server-configured tenant ID and ignores client tenant headers/query parameters. Full user JWT validation and membership resolution should be added before exposing multiple tenants; the current production boundary is intentionally single-tenant and server-controlled rather than demo-backed.

## Tests

```bash
pytest
```

The tests cover health, request IDs, overview metrics, and the non-trust of client tenant IDs.
