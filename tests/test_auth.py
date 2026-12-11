from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx
import numpy as np

from backend.main import app
from backend.model_predict import ALL_FEATURES

_CATEGORICAL = ["position", "sub_position", "foot", "snapshot_year_period"]


class _StubModel:
    """Deterministic stand-in: predicts 1.1x the snapshot value."""

    def predict(self, frame):
        return np.asarray(frame["snapshot_value_eur"], dtype=float) * 1.1


STUB_BUNDLE = {
    "model": _StubModel(),
    "feature_columns": ALL_FEATURES,
    "numeric_features": [c for c in ALL_FEATURES if c not in _CATEGORICAL],
    "categorical_features": _CATEGORICAL,
    "model_version": "test-stub-v1",
}


ACCOUNT_ID = "5b4f7e62-eebe-4a55-a2e1-a3e674d84ccd"
PUBLISHABLE_KEY = "sb_publishable_test"
SECRET_KEY = "sb_secret_test"
SUPABASE_URL = "https://scoutx.supabase.co"


@asynccontextmanager
async def api(
    handler: Callable[[httpx.Request], httpx.Response],
) -> AsyncIterator[httpx.AsyncClient]:
    client = httpx.AsyncClient(
        base_url="http://testserver", transport=httpx.ASGITransport(app=app)
    )
    upstream_client = partial(httpx.AsyncClient, transport=httpx.MockTransport(handler))
    with (
        patch.dict(
            "os.environ",
            SUPABASE_URL=SUPABASE_URL,
            SUPABASE_PUBLISHABLE_KEY=PUBLISHABLE_KEY,
            SUPABASE_SECRET_KEY=SECRET_KEY,
        ),
        patch("httpx.AsyncClient", side_effect=upstream_client),
        patch("backend.main.load_model_bundle", return_value=STUB_BUNDLE),
    ):
        async with app.router.lifespan_context(app), client:
            yield client


class ProtectedSessionTests(IsolatedAsyncioTestCase):
    async def test_ordinary_account_gets_supabase_verified_id(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url), f"{SUPABASE_URL}/auth/v1/user")
            self.assertEqual(request.headers["apikey"], PUBLISHABLE_KEY)
            self.assertEqual(request.headers["Authorization"], "Bearer valid-token")
            return httpx.Response(
                200, json={"id": ACCOUNT_ID, "role": "authenticated"}
            )

        async with api(supabase) as client:
            response = await client.get(
                "/api/session",
                headers={"Authorization": "Bearer valid-token", "X-User-ID": "other"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"account_id": ACCOUNT_ID})

    async def test_missing_or_malformed_credentials_return_401(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            self.fail("Malformed credentials reached Supabase")

        async with api(supabase) as client:
            for headers in (
                {},
                {"Authorization": "Basic abc"},
                {"Authorization": "Bearer"},
                {"Authorization": "Bearer invalid token"},
            ):
                with self.subTest(headers=headers):
                    response = await client.get("/api/session", headers=headers)
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    async def test_supabase_rejection_returns_401_for_invalid_or_expired_tokens(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            statuses = {"Bearer invalid-token": 403, "Bearer expired-token": 401}
            return httpx.Response(statuses[request.headers["Authorization"]])

        async with api(supabase) as client:
            for token in ("invalid-token", "expired-token"):
                with self.subTest(token=token):
                    authorization = {"Authorization": f"Bearer {token}"}
                    response = await client.get("/api/session", headers=authorization)
                    self.assertEqual(response.status_code, 401)

    async def test_supabase_outage_fails_closed(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectTimeout("Unavailable")

        async with api(supabase) as client:
            response = await client.get(
                "/api/session", headers={"Authorization": "Bearer valid-token"}
            )

        self.assertEqual(response.status_code, 503)

    async def test_supabase_response_must_include_a_valid_account_id(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"id": "not-an-account-id"})

        async with api(supabase) as client:
            response = await client.get(
                "/api/session", headers={"Authorization": "Bearer valid-token"}
            )

        self.assertEqual(response.status_code, 502)

    async def test_health_stays_public(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            self.fail("Health contacted Supabase")

        async with api(supabase) as client:
            response = await client.get("/api/health")

        self.assertEqual(response.status_code, 200)
