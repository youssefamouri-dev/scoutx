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
        # Serving catalog = latest phase4_features row (route a), not latest valuation.
        self.assertEqual(player["snapshot_date"], "2025-12-09")
        self.assertEqual(player["snapshot_details"]["position"], "Attack")
        self.assertEqual(player["snapshot_details"]["age"], 25)

    async def test_no_matching_name_returns_empty_list(self) -> None:
        async with api(auth_only) as client:
            response = await client.get(
                "/api/players", params={"q": "not a catalog player"}, headers=AUTHORIZATION
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    async def test_search_ignores_unusable_rows_and_players_without_a_snapshot(self) -> None:
        header = (
            "player_id,snapshot_date,target_date,days_between,snapshot_value_eur,target_value_eur,"
            "position,sub_position,foot,height_in_cm,age,previous_market_value,"
            "days_since_previous_valuation,valuation_count_365d,value_change_from_previous,"
            "goals_180d,assists_180d,minutes_played_180d,yellow_cards_180d,red_cards_180d,"
            "appearances_180d,goals_365d,assists_365d,minutes_played_365d,yellow_cards_365d,"
            "red_cards_365d,appearances_365d,appearance_data_available,is_starting_180d,"
            "is_substitute_180d,is_captain_180d,is_starting_365d,is_substitute_365d,"
            "is_captain_365d,lineup_data_available,previous_transfer_count,"
            "days_since_last_transfer,last_transfer_fee"
        )

        def row(player_id, snapshot, value, position="Midfield"):
            fields = [""] * 38
            fields[0], fields[1], fields[4], fields[6] = player_id, snapshot, value, position
            fields[2], fields[5] = "2025-12-01", "110000"
            return ",".join(fields)

        with TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "players.csv").write_text(
                "player_id,name\n7,Alex Example\n8,Alex Example\n", encoding="utf-8"
            )
            phase4 = data / "phase4_features.csv"
            phase4.write_text(
                header + "\n"
                + row("7", "2025-01-01", "80000") + "\n"
                + row("7", "2025-06-01", "100000") + "\n"
                + row("7", "2025-07-01", "-1") + "\n"
                + row("9", "2025-06-01", "100000") + "\n",
                encoding="utf-8",
            )
            with (
                patch("backend.catalog.DATA_DIR", data),
                patch("backend.serving_catalog.PHASE4_CSV", phase4),
            ):
                async with api(auth_only) as client:
                    response = await client.get(
                        "/api/players", params={"q": "Alex Example"}, headers=AUTHORIZATION
                    )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{
            "player_id": "7",
            "player_name": "Alex Example",
            "snapshot_date": "2025-06-01",
            "snapshot_details": {"position": "Midfield"},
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
        self.assertEqual(forecast["snapshot_date"], "2025-12-12")
        details = forecast["snapshot_details"]
        self.assertEqual(details["age"], 18)
        self.assertEqual(details["position"], "Attack")
        self.assertEqual(forecast["model_version"], "test-stub-v1")
        self.assertEqual(forecast["predicted_value_eur"], round(forecast["snapshot_value_eur"] * 1.1))

    async def test_selected_player_persists_owned_model_forecast(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/auth/v1/user":
                return auth_only(request)
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url.path, "/rest/v1/predictions")
            row = json.loads(request.content)
            self.assertEqual(row["owner_id"], ACCOUNT_ID)
            self.assertEqual(row["snapshot_date"], "2025-12-09")
            self.assertEqual(row["forecast_date"], "2026-06-09")
            self.assertEqual(row["snapshot_value_eur"], 200000000)
            self.assertEqual(row["predicted_value_eur"], 220000000)
            return httpx.Response(201, json=[{"id": FORECAST_ID, **row}])

        async with api(supabase) as client:
            response = await client.post(
                "/api/predictions", json={"player_id": 418560}, headers=AUTHORIZATION
            )

        self.assertEqual(response.status_code, 201)
        forecast = response.json()
        self.assertEqual(forecast["id"], FORECAST_ID)
        self.assertEqual(forecast["source"], "catalog")
        self.assertEqual(forecast["model_version"], "test-stub-v1")
        self.assertEqual(forecast["player_id"], "418560")
        self.assertEqual(forecast["player_name"], "Erling Haaland")
        self.assertIn("position", forecast["snapshot_details"])
        self.assertEqual(forecast["snapshot_date"], "2025-12-09")
        self.assertEqual(forecast["forecast_date"], "2026-06-09")
        self.assertEqual(forecast["snapshot_value_eur"], 200000000)
        self.assertEqual(forecast["predicted_value_eur"], 220000000)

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
