import json
from unittest import IsolatedAsyncioTestCase

import httpx

from .test_auth import ACCOUNT_ID, api
from .test_catalog_api import AUTHORIZATION, FORECAST_ID, auth_only


MANUAL_SNAPSHOT = {
    "source": "manual",
    "player_name": "Alex Example",
    "snapshot_date": "2025-08-31",
    "snapshot_value_eur": 1250000.50,
    "snapshot_details": {
        "club_name": "Example FC",
        "competition": "Example League",
        "position": "Forward",
        "age": 22,
        "nationality": "Tunisian",
        "appearances": 18,
        "minutes_played": 1260,
        "goals": 7,
        "assists": 3,
        "yellow_cards": 2,
        "red_cards": 0,
        "previous_market_value": 1000000,
    },
}


class ManualForecastTests(IsolatedAsyncioTestCase):
    async def test_manual_snapshot_persists_owned_model_forecast(self) -> None:
        expected = {
            **MANUAL_SNAPSHOT,
            "player_id": None,
            "id": FORECAST_ID,
            "forecast_date": "2026-02-28",
            "predicted_value_eur": round(1250000.50 * 1.1),
            "model_version": "test-stub-v1",
        }

        def supabase(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/auth/v1/user":
                return auth_only(request)
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url.path, "/rest/v1/predictions")
            row = json.loads(request.content)
            self.assertEqual(row.pop("owner_id"), ACCOUNT_ID)
            self.assertEqual({"id": FORECAST_ID, **row}, expected)
            return httpx.Response(201, json=[{"id": FORECAST_ID, **row}])

        async with api(supabase) as client:
            response = await client.post(
                "/api/predictions", json=MANUAL_SNAPSHOT, headers=AUTHORIZATION
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), expected)

    async def test_invalid_manual_snapshot_returns_field_errors_without_persisting(self) -> None:
        cases = (
            ({"snapshot_date": "2025-02-29"}, "snapshot_date"),
            ({"snapshot_date": "2025-08-31T00:00:00Z"}, "snapshot_date"),
            ({"snapshot_date": "9999-07-01"}, "snapshot_date"),
            ({"snapshot_value_eur": -1}, "snapshot_value_eur"),
            ({"snapshot_value_eur": "1250000"}, "snapshot_value_eur"),
            ({"snapshot_value_eur": True}, "snapshot_value_eur"),
            ({"snapshot_details": {"age": 0}}, "age"),
            ({"snapshot_details": {"goals": -1}}, "goals"),
            ({"snapshot_details": {"previous_market_value": -1}}, "previous_market_value"),
            ({"player_id": "4188", "snapshot_value_eur": -1}, "snapshot_value_eur"),
        )
        async with api(auth_only) as client:
            for overrides, field in cases:
                with self.subTest(overrides=overrides):
                    response = await client.post(
                        "/api/predictions",
                        json={**MANUAL_SNAPSHOT, **overrides},
                        headers=AUTHORIZATION,
                    )
                    self.assertEqual(response.status_code, 422)
                    self.assertTrue(
                        any(error["loc"][-1] == field for error in response.json()["detail"])
                    )

            missing_date = {key: value for key, value in MANUAL_SNAPSHOT.items() if key != "snapshot_date"}
            response = await client.post(
                "/api/predictions", json=missing_date, headers=AUTHORIZATION
            )
            self.assertEqual(response.status_code, 422)
            self.assertTrue(
                any(error["loc"][-1] == "snapshot_date" for error in response.json()["detail"])
            )

    async def test_manual_forecast_requires_authentication(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            self.fail("Unauthenticated request reached Supabase")

        async with api(supabase) as client:
            response = await client.post("/api/predictions", json=MANUAL_SNAPSHOT)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
