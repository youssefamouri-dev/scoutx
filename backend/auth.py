import re
from dataclasses import dataclass, field
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ValidationError


@dataclass(frozen=True)
class SupabaseSession:
    account_id: UUID
    access_token: str = field(repr=False)


class SupabaseUser(BaseModel):
    id: UUID


bearer = HTTPBearer(auto_error=False)


def user_headers(publishable_key: str, access_token: str) -> dict[str, str]:
    return {"apikey": publishable_key, "Authorization": f"Bearer {access_token}"}


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="A valid Supabase session is required",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def verify_session(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> SupabaseSession:
    if credentials is None or not re.fullmatch(
        r"[A-Za-z0-9._~+/-]+=*", credentials.credentials
    ):
        raise unauthorized()

    client: httpx.AsyncClient = request.app.state.supabase_http
    publishable_key: str = request.app.state.settings.supabase_publishable_key
    try:
        response = await client.get(
            "auth/v1/user", headers=user_headers(publishable_key, credentials.credentials)
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=503, detail="Supabase Auth is unavailable"
        ) from None

    if response.status_code in (400, 401, 403, 404):
        raise unauthorized()
    if response.status_code != 200:
        raise HTTPException(status_code=503, detail="Supabase Auth is unavailable")

    try:
        user = SupabaseUser.model_validate_json(response.content)
    except ValidationError:
        raise HTTPException(
            status_code=502, detail="Invalid Supabase Auth response"
        ) from None

    return SupabaseSession(account_id=user.id, access_token=credentials.credentials)


VerifiedSession = Annotated[SupabaseSession, Depends(verify_session)]
