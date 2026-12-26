from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

import httpx
from fastapi import HTTPException

from app.core.config import Settings

try:
    import jwt as pyjwt  # type: ignore[import-not-found]
    from jwt import PyJWKClient  # type: ignore[import-not-found]
except Exception:  # pragma: no cover - optional fallback for minimal local envs
    pyjwt = None
    PyJWKClient = None

_jwks_clients: dict[str, Any] = {}


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _decode_hs256_stdlib(token: str, secret: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=401, detail="Malformed access token")
    header_b64, payload_b64, signature_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        if header.get("alg") != "HS256":
            raise HTTPException(status_code=401, detail="Unsupported token signing algorithm")
        expected = hmac.new(
            secret.encode("utf-8"),
            f"{header_b64}.{payload_b64}".encode("ascii"),
            hashlib.sha256,
        ).digest()
        actual = _b64url_decode(signature_b64)
        if not hmac.compare_digest(expected, actual):
            raise HTTPException(status_code=401, detail="Invalid token signature")
        claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid access token") from exc

    now = time.time()
    exp = claims.get("exp")
    if isinstance(exp, (int, float)) and now >= exp:
        raise HTTPException(status_code=401, detail="Access token has expired")
    nbf = claims.get("nbf")
    if isinstance(nbf, (int, float)) and now < nbf:
        raise HTTPException(status_code=401, detail="Access token is not yet valid")
    return claims


def verify_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    """
    Strictly verify a Supabase Auth JWT access token:
    - HS256 via ORBYNIX_SUPABASE_JWT_SECRET (PyJWT when installed, stdlib HMAC fallback)
    - RS256/ES256 via Supabase JWKS endpoint when PyJWT[crypto] is installed
    Validates signature, expiration, and issuer/audience when configured.
    """
    if not token:
        raise HTTPException(status_code=401, detail="Authentication token is required")

    secret = settings.supabase_jwt_secret.get_secret_value() if settings.supabase_jwt_secret else None
    supabase_url = (settings.supabase_url or "").rstrip("/")
    expected_iss = f"{supabase_url}/auth/v1" if supabase_url else None

    claims: dict[str, Any]
    if pyjwt is not None:
        try:
            header = pyjwt.get_unverified_header(token)
            alg = str(header.get("alg", ""))
            decode_kwargs: dict[str, Any] = {
                "options": {"verify_aud": False, "verify_exp": True, "verify_nbf": True},
            }
            if alg == "HS256":
                if not secret:
                    raise HTTPException(status_code=503, detail="JWT verification secret is not configured")
                claims = pyjwt.decode(token, secret, algorithms=["HS256"], **decode_kwargs)
            elif alg in ("RS256", "ES256") and supabase_url and PyJWKClient is not None:
                jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
                client = _jwks_clients.get(jwks_url)
                if client is None:
                    client = PyJWKClient(jwks_url)
                    _jwks_clients[jwks_url] = client
                signing_key = client.get_signing_key_from_jwt(token)
                claims = pyjwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256", "ES256"],
                    **decode_kwargs,
                )
            else:
                raise HTTPException(status_code=401, detail="Unsupported token signing algorithm")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=401, detail="Invalid or expired access token") from exc
    else:
        if not secret:
            raise HTTPException(status_code=503, detail="JWT verification secret is not configured")
        claims = _decode_hs256_stdlib(token, secret)

    if expected_iss and claims.get("iss") and claims["iss"] != expected_iss:
        raise HTTPException(status_code=401, detail="Invalid token issuer")
    aud = claims.get("aud")
    if aud is not None:
        aud_values = [aud] if isinstance(aud, str) else list(aud)
        if "authenticated" not in aud_values and aud_values:
            raise HTTPException(status_code=401, detail="Invalid token audience")

    if not claims.get("sub"):
        raise HTTPException(status_code=401, detail="Access token missing subject")
    return claims


def _auth_headers(settings: Settings, bearer_token: str | None = None) -> dict[str, str]:
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise HTTPException(status_code=503, detail="Supabase Auth is not configured")
    key = settings.supabase_service_role_key.get_secret_value()
    return {
        "apikey": key,
        "Authorization": f"Bearer {bearer_token or key}",
        "Content-Type": "application/json",
    }


def supabase_auth_signup(
    settings: Settings,
    email: str,
    password: str,
    full_name: str,
) -> dict[str, Any]:
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users"  # type: ignore[union-attr]
    try:
        res = httpx.post(
            url,
            headers=_auth_headers(settings),
            json={
                "email": email.strip().lower(),
                "password": password,
                "email_confirm": True,
                "user_metadata": {"full_name": full_name.strip()},
            },
            timeout=12.0,
        )
        if res.status_code in (400, 409, 422):
            detail = "Account could not be created"
            try:
                body = res.json()
                detail = body.get("msg") or body.get("message") or detail
            except Exception:
                pass
            raise HTTPException(status_code=400, detail=detail)
        res.raise_for_status()
        return res.json()
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Auth service is unavailable") from exc


def supabase_auth_login(settings: Settings, email: str, password: str) -> dict[str, Any]:
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password"  # type: ignore[union-attr]
    try:
        res = httpx.post(
            url,
            headers=_auth_headers(settings),
            json={"email": email.strip().lower(), "password": password},
            timeout=12.0,
        )
        if res.status_code in (400, 401):
            raise HTTPException(status_code=401, detail="Invalid email or password")
        res.raise_for_status()
        return res.json()
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Auth service is unavailable") from exc


def supabase_auth_refresh(settings: Settings, refresh_token: str) -> dict[str, Any]:
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=refresh_token"  # type: ignore[union-attr]
    try:
        res = httpx.post(
            url,
            headers=_auth_headers(settings),
            json={"refresh_token": refresh_token},
            timeout=12.0,
        )
        if res.status_code in (400, 401):
            raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
        res.raise_for_status()
        return res.json()
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Auth service is unavailable") from exc


def supabase_auth_logout(settings: Settings, access_token: str) -> None:
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/logout"  # type: ignore[union-attr]
    try:
        httpx.post(url, headers=_auth_headers(settings, bearer_token=access_token), timeout=8.0)
    except httpx.HTTPError:
        # Best-effort upstream revocation
        pass


def supabase_auth_invite_user(
    settings: Settings,
    email: str,
    full_name: str,
    redirect_to: str | None = None,
) -> dict[str, Any]:
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/invite"  # type: ignore[union-attr]
    body: dict[str, Any] = {
        "email": email.strip().lower(),
        "data": {"full_name": full_name.strip()},
    }
    if redirect_to:
        body["redirect_to"] = redirect_to
    try:
        res = httpx.post(url, headers=_auth_headers(settings), json=body, timeout=12.0)
        if res.status_code in (400, 409, 422):
            detail = "Invitation could not be sent"
            try:
                err_body = res.json()
                detail = err_body.get("msg") or err_body.get("message") or detail
            except Exception:
                pass
            raise HTTPException(status_code=400, detail=detail)
        res.raise_for_status()
        return res.json()
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Auth service is unavailable") from exc


def supabase_auth_forgot_password(
    settings: Settings,
    email: str,
    redirect_to: str | None = None,
) -> None:
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/recover"  # type: ignore[union-attr]
    body: dict[str, Any] = {"email": email.strip().lower()}
    if redirect_to:
        body["redirect_to"] = redirect_to
    try:
        httpx.post(url, headers=_auth_headers(settings), json=body, timeout=12.0)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Auth service is unavailable") from exc


def supabase_auth_update_password(
    settings: Settings,
    access_token: str,
    new_password: str,
) -> None:
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"  # type: ignore[union-attr]
    try:
        res = httpx.put(
            url,
            headers=_auth_headers(settings, bearer_token=access_token),
            json={"password": new_password},
            timeout=12.0,
        )
        if res.status_code in (400, 401, 403, 422):
            raise HTTPException(status_code=400, detail="Reset link is invalid or expired")
        res.raise_for_status()
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Auth service is unavailable") from exc
