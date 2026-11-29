import json
from unittest import IsolatedAsyncioTestCase
from uuid import UUID

import httpx
from pydantic import SecretStr

from backend.auth import SupabaseSession
from backend.supabase import insert_forecast, read_rows

from .test_auth import ACCOUNT_ID, PUBLISHABLE_KEY, SECRET_KEY, SUPABASE_URL


class SupabaseDataTests(IsolatedAsyncioTestCase):
    async def test_private_collection_and_forecast_reads_use_account_token(self) -> None:
        session = SupabaseSession(UUID(ACCOUNT_ID), "valid-token")

        def supabase(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.headers["apikey"], PUBLISHABLE_KEY)
            self.assertEqual(request.headers["Authorization"], "Bearer valid-token")
            rows = {
                "/rest/v1/collections": [{"id": "collection-id"}],
                "/rest/v1/predictions": [{"id": "forecast-id"}],
            }
            return httpx.Response(200, json=rows[request.url.path])

        async with httpx.AsyncClient(
            base_url=SUPABASE_URL, transport=httpx.MockTransport(supabase)
        ) as client:
            collections = await read_rows(client, PUBLISHABLE_KEY, session, "collections")
            forecasts = await read_rows(client, PUBLISHABLE_KEY, session, "predictions")

        self.assertEqual(collections, [{"id": "collection-id"}])
        self.assertEqual(forecasts, [{"id": "forecast-id"}])

    async def test_forecast_insert_uses_server_key_and_verified_owner(self) -> None:
        session = SupabaseSession(UUID(ACCOUNT_ID), "valid-token")

        def supabase(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url.path, "/rest/v1/predictions")
            self.assertEqual(request.headers["apikey"], SECRET_KEY)
            self.assertNotIn("Authorization", request.headers)
            self.assertEqual(request.headers["Prefer"], "return=representation")
            row = json.loads(request.content)
            self.assertEqual(row, {"source": "manual", "owner_id": ACCOUNT_ID})
            return httpx.Response(201, json=[{"id": "forecast-id", **row}])

        async with httpx.AsyncClient(
            base_url=SUPABASE_URL, transport=httpx.MockTransport(supabase)
        ) as client:
            forecast = await insert_forecast(
                client,
                SecretStr(SECRET_KEY),
                session,
                {"source": "manual", "owner_id": "other", "id": "client-chosen-id"},
            )

        self.assertEqual(
            forecast, {"id": "forecast-id", "source": "manual", "owner_id": ACCOUNT_ID}
        )
