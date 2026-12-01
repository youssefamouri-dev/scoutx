import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

from .test_auth import ACCOUNT_ID, api


AUTHORIZATION = {"Authorization": "Bearer valid-token"}
FORECAST_ID = "e23f885c-4897-47ff-84ca-a7d41a15838f"


def auth_only(request: httpx.Request) -> httpx.Response:
    if request.url.path != "/auth/v1/user":
        raise AssertionError(f"Unexpected Supabase request: {request.url.path}")
    return httpx.Response(200, json={"id": ACCOUNT_ID})


class PlayerSearchTests(IsolatedAsyncioTestCase):
    async def test_search_returns_latest_player_snapshot_with_catalog_details(self) -> None:
        async with api(auth_only) as client:
            response = await client.get(
                "/api/players", params={"q": "  hAaLaNd  "}, headers=AUTHORIZATION
            )

        self.assertEqual(response.status_code, 200)
        player = next(row for row in response.json() if row["player_id"] == "418560")
        self.assertEqual(player["player_name"], "Erling Haaland")
        self.assertEqual(player["snapshot_date"], "2026-06-03")
        self.assertEqual(player["snapshot_details"]["club_name"], "Manchester City")
        self.assertEqual(player["snapshot_details"]["position"], "Attack")

    async def test_no_matching_name_returns_empty_list(self) -> None:
        async with api(auth_only) as client:
            response = await client.get(
                "/api/players", params={"q": "not a catalog player"}, headers=AUTHORIZATION
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    async def test_search_ignores_unusable_valuations_and_players_without_a_snapshot(self) -> None:
        with TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "players.csv").write_text(
                "player_id,name,position\n7,Alex Example,Midfield\n8,Alex Example,Defender\n",
                encoding="utf-8",
            )
            (data / "player_valuations.csv").write_text(
                "player_id,date,market_value_in_eur,current_club_name\n"
                "7,2025-06-01,100000,Snapshot Club\n"
                "7,2025-07-01,,Later Club\n"
                "7,2025-08-01,-1,Later Club\n"
                "7,2025-02-30,500000,Later Club\n"
                "7,2025-01-01,80000,Previous Club\n"
                "8,,80000,Other Club\n"
                "9,2025-06-01,80000,Other Club\n",
                encoding="utf-8",
            )
            with patch("backend.catalog.DATA_DIR", data):
                async with api(auth_only) as client:
                    response = await client.get(
                        "/api/players", params={"q": "Alex Example"}, headers=AUTHORIZATION
                    )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{
            "player_id": "7",
            "player_name": "Alex Example",
            "snapshot_date": "2025-06-01",
            "snapshot_details": {"club_name": "Snapshot Club", "position": "Midfield"},
        }])


class CatalogForecastTests(IsolatedAsyncioTestCase):
    async def test_yamal_forecast_includes_age_and_domestic_competition_at_snapshot(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/auth/v1/user":
                return auth_only(request)
            self.assertEqual(request.url.path, "/rest/v1/predictions")
            return httpx.Response(201, json=[{"id": FORECAST_ID, **json.loads(request.content)}])

        async with api(supabase) as client:
            response = await client.post(
                "/api/predictions", json={"player_id": "937958"}, headers=AUTHORIZATION
            )

        self.assertEqual(response.status_code, 201)
        forecast = response.json()
        self.assertEqual(forecast["snapshot_date"], "2026-06-05")
        details = forecast["snapshot_details"]
        self.assertEqual(details["age"], 18)
        self.assertEqual(details["competition"], "La Liga")
        self.assertNotIn("goals", details)

    async def test_selected_player_persists_owned_baseline_forecast_with_month_end_rollover(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/auth/v1/user":
                return auth_only(request)
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url.path, "/rest/v1/predictions")
            row = json.loads(request.content)
            self.assertEqual(row["owner_id"], ACCOUNT_ID)
            self.assertEqual(row["snapshot_date"], "2022-05-31")
            self.assertEqual(row["forecast_date"], "2022-11-30")
            self.assertEqual(row["snapshot_value_eur"], 300000)
            self.assertEqual(row["predicted_value_eur"], 300000)
            return httpx.Response(201, json=[{"id": FORECAST_ID, **row}])

        async with api(supabase) as client:
            response = await client.post(
                "/api/predictions", json={"player_id": 4188}, headers=AUTHORIZATION
            )

        self.assertEqual(response.status_code, 201)
        forecast = response.json()
        self.assertEqual(forecast["id"], FORECAST_ID)
        self.assertEqual(forecast["source"], "catalog")
        self.assertEqual(forecast["model_version"], "baseline-v1")
        self.assertEqual(forecast["player_id"], "4188")
        self.assertEqual(forecast["player_name"], "Ricardo Quaresma")
        self.assertIn("position", forecast["snapshot_details"])
        self.assertEqual(forecast["snapshot_date"], "2022-05-31")
        self.assertEqual(forecast["forecast_date"], "2022-11-30")
        self.assertEqual(forecast["snapshot_value_eur"], 300000)
        self.assertEqual(forecast["predicted_value_eur"], 300000)

    async def test_unknown_player_cannot_generate_forecast(self) -> None:
        async with api(auth_only) as client:
            response = await client.post(
                "/api/predictions", json={"player_id": "unknown"}, headers=AUTHORIZATION
            )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Player snapshot not found"})

    async def test_catalog_endpoints_require_authentication(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            self.fail("Unauthenticated request reached Supabase")

        async with api(supabase) as client:
            search = await client.get("/api/players", params={"q": "Haaland"})
            forecast = await client.post("/api/predictions", json={"player_id": "418560"})

        for response in (search, forecast):
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
