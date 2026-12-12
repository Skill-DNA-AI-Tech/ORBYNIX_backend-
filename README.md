# ORBYNIX Backend

A clean, runnable FastAPI starter for ORBYNIX – AI Business Operating System. It uses deterministic in-memory demo data and does not require a database, external service, or secret to run.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
cp .env.example .env
uvicorn app.main:app --reload
```

Interactive API documentation is available at `http://localhost:8000/docs`.

## Render deployment

For a Render Python service using Poetry, use `poetry install` as the build command and `poetry run uvicorn app.main:app --host 0.0.0.0 --port $PORT` as the start command. The Poetry package configuration explicitly includes the `app` package, so the project installs successfully during deployment.

## Endpoints

- `GET /health` – service health and version.
- `GET /api/v1/overview` – demo KPIs and current focus.
- `GET /api/v1/customers` – demo customer collection.
- `GET /api/v1/tasks` – demo task collection.
- `GET /api/v1/me` – demo authenticated-user shape.

All API errors use `{ "error": { "code", "message", "request_id", "details" } }`. Every response carries an `X-Request-ID`; callers may provide one or the server generates it.

## Tenant and authorization boundary

The current `get_tenant_context` dependency intentionally returns the configured demo tenant (`ORBYNIX_DEMO_TENANT_ID`). It ignores client-provided tenant headers and query parameters, so a client cannot select or impersonate a tenant. The response marks this explicitly with `is_demo: true` and `source: "demo"`.

This is not production authorization. The dependency is the replacement boundary for validating a bearer token/session, resolving the authenticated subject, checking tenant membership, and passing a server-derived tenant context into services. Do not expose the demo dependency in a production deployment.

## Production migration path

1. Add PostgreSQL and SQLAlchemy/SQLModel repositories behind the current service functions; remove the demo collections without changing route contracts.
2. Add an identity provider (OIDC/OAuth2 or the chosen auth service), validate JWTs at the dependency boundary, and map subject-to-tenant membership in PostgreSQL.
3. Enable PostgreSQL row-level security (RLS) on every tenant-owned table. Set a transaction-local tenant claim after authentication and enforce policies in the database, rather than trusting request parameters.
4. Add migrations, connection pooling, secret management, structured logging, rate limits, and integration tests against a disposable PostgreSQL instance.
5. Replace `allow_origins` defaults with an explicit production allowlist and disable debug responses.

## Tests

```bash
pytest
```

The tests cover health, request IDs, overview metrics, and the non-trust of client tenant IDs.
