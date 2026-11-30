import json
from unittest import IsolatedAsyncioTestCase
from uuid import uuid4

import httpx

from .test_auth import ACCOUNT_ID, PUBLISHABLE_KEY, api
from .test_catalog_api import AUTHORIZATION, FORECAST_ID


COLLECTIONS = "/api/collections"
OTHER_ACCOUNT = "51932d4b-832a-48f7-b71a-82656178f737"
OTHER_AUTHORIZATION = {"Authorization": "Bearer other-token"}
MISSING_ID = "00000000-0000-0000-0000-000000000000"
CREATED_AT = "2026-11-30T08:00:00Z"
FORECAST = {
    "id": FORECAST_ID,
    "source": "catalog",
    "player_id": "4188",
    "player_name": "Ricardo Quaresma",
    "snapshot_details": {"position": "Attack"},
    "snapshot_date": "2022-05-31",
    "forecast_date": "2022-11-30",
    "snapshot_value_eur": 300000,
    "predicted_value_eur": 300000,
    "model_version": "baseline-v1",
}


class CollectionApiTests(IsolatedAsyncioTestCase):
    async def test_owner_can_create_list_and_open_an_empty_private_collection(self) -> None:
        storage = CollectionStorage()
        async with api(storage) as client:
            created = await client.post(
                COLLECTIONS, headers=AUTHORIZATION, json={"name": " Shortlist "}
            )
            self.assertEqual(created.status_code, 201)
            collection = created.json()
            self.assertEqual(collection["name"], "Shortlist")
            self.assertNotIn("owner_id", collection)
            listed = await client.get(COLLECTIONS, headers=AUTHORIZATION)
            self.assertEqual(listed.status_code, 200)
            self.assertEqual(listed.json(), [collection])
            opened = await client.get(f"{COLLECTIONS}/{collection['id']}", headers=AUTHORIZATION)
            self.assertEqual(opened.status_code, 200)
            self.assertEqual(opened.json(), {**collection, "forecasts": []})

    async def test_only_the_owner_can_rename_or_delete_a_private_collection(self) -> None:
        async with api(CollectionStorage()) as client:
            created = await client.post(COLLECTIONS, headers=AUTHORIZATION, json={"name": "Draft"})
            path = f"{COLLECTIONS}/{created.json()['id']}"

            listed = await client.get(COLLECTIONS, headers=OTHER_AUTHORIZATION)
            self.assertEqual(listed.json(), [])
            for method in ("GET", "PATCH", "DELETE"):
                body = {"name": "Edited by outsider"} if method == "PATCH" else None
                denied = await client.request(method, path, headers=OTHER_AUTHORIZATION, json=body)
                self.assertEqual(denied.status_code, 404)

            renamed = await client.patch(path, headers=AUTHORIZATION, json={"name": " Targets "})
            self.assertEqual(renamed.status_code, 200)
            self.assertEqual(renamed.json(), {**created.json(), "name": "Targets"})
            opened = await client.get(path, headers=AUTHORIZATION)
            self.assertEqual(opened.json()["name"], "Targets")
            deleted = await client.delete(path, headers=AUTHORIZATION)
            self.assertEqual((deleted.status_code, deleted.content), (204, b""))
            for method in ("GET", "PATCH", "DELETE"):
                body = {"name": "Missing"} if method == "PATCH" else None
                missing = await client.request(method, path, headers=AUTHORIZATION, json=body)
                self.assertEqual(missing.status_code, 404)

    async def test_repeated_saves_create_one_link_and_removal_preserves_the_forecast(self) -> None:
        async with api(CollectionStorage()) as client:
            paths = []
            for name in ("Shortlist", "Watchlist"):
                created = await client.post(
                    COLLECTIONS, headers=AUTHORIZATION, json={"name": name}
                )
                paths.append(f"{COLLECTIONS}/{created.json()['id']}")
            shortlist, watchlist = paths
            save_body = {"prediction_id": FORECAST_ID}
            for path in (shortlist, shortlist, watchlist):
                saved = await client.post(f"{path}/items", headers=AUTHORIZATION, json=save_body)
                self.assertEqual((saved.status_code, saved.content), (204, b""))

            opened = await client.get(shortlist, headers=AUTHORIZATION)
            self.assertEqual(opened.json()["forecasts"], [FORECAST])
            item_path = f"{shortlist}/items/{FORECAST_ID}"
            removed = await client.delete(item_path, headers=AUTHORIZATION)
            self.assertEqual((removed.status_code, removed.content), (204, b""))
            missing = await client.delete(item_path, headers=AUTHORIZATION)
            self.assertEqual(missing.status_code, 404)
            emptied = await client.get(shortlist, headers=AUTHORIZATION)
            self.assertEqual(emptied.json()["forecasts"], [])
            other = await client.get(watchlist, headers=AUTHORIZATION)
            self.assertEqual(other.json()["forecasts"], [FORECAST])

            restored = await client.post(f"{shortlist}/items", headers=AUTHORIZATION, json=save_body)
            self.assertEqual(restored.status_code, 204)
            deleted = await client.delete(shortlist, headers=AUTHORIZATION)
            self.assertEqual(deleted.status_code, 204)
            other = await client.get(watchlist, headers=AUTHORIZATION)
            self.assertEqual(other.json()["forecasts"], [FORECAST])
            deleted = await client.delete(watchlist, headers=AUTHORIZATION)
            self.assertEqual(deleted.status_code, 204)
            new_collection = await client.post(
                COLLECTIONS, headers=AUTHORIZATION, json={"name": "New shortlist"}
            )
            resaved = await client.post(
                f"{COLLECTIONS}/{new_collection.json()['id']}/items",
                headers=AUTHORIZATION, json=save_body,
            )
            self.assertEqual(resaved.status_code, 204)

    async def test_another_account_cannot_save_or_remove_a_forecast_link(self) -> None:
        async with api(CollectionStorage()) as client:
            owned = await client.post(COLLECTIONS, headers=AUTHORIZATION, json={"name": "Mine"})
            other = await client.post(
                COLLECTIONS, headers=OTHER_AUTHORIZATION, json={"name": "Theirs"}
            )
            own_path = f"{COLLECTIONS}/{owned.json()['id']}"
            other_path = f"{COLLECTIONS}/{other.json()['id']}"
            save_body = {"prediction_id": FORECAST_ID}
            saved = await client.post(f"{own_path}/items", headers=AUTHORIZATION, json=save_body)
            self.assertEqual(saved.status_code, 204)
            for path in (own_path, other_path):
                # Covers both a foreign duplicate and a foreign forecast in one's own collection.
                denied = await client.post(
                    f"{path}/items", headers=OTHER_AUTHORIZATION, json=save_body
                )
                self.assertEqual(denied.status_code, 404)
            denied = await client.delete(
                f"{own_path}/items/{FORECAST_ID}", headers=OTHER_AUTHORIZATION
            )
            self.assertEqual(denied.status_code, 404)
            for path, body in (
                (own_path, {"prediction_id": MISSING_ID}),
                (f"{COLLECTIONS}/{MISSING_ID}", save_body),
            ):
                missing = await client.post(f"{path}/items", headers=AUTHORIZATION, json=body)
                self.assertEqual(missing.status_code, 404)
            opened = await client.get(own_path, headers=AUTHORIZATION)
            self.assertEqual(opened.json()["forecasts"], [FORECAST])

    async def test_private_collection_endpoints_require_authentication(self) -> None:
        def supabase(request: httpx.Request) -> httpx.Response:
            self.fail(f"Unauthenticated request reached Supabase: {request.url}")

        path = f"{COLLECTIONS}/{MISSING_ID}"
        async with api(supabase) as client:
            for method, url, body in (
                ("GET", COLLECTIONS, None),
                ("POST", COLLECTIONS, {"name": "Shortlist"}),
                ("GET", path, None),
                ("PATCH", path, {"name": "New name"}),
                ("DELETE", path, None),
                ("POST", f"{path}/items", {"prediction_id": FORECAST_ID}),
                ("DELETE", f"{path}/items/{FORECAST_ID}", None),
            ):
                response = await client.request(method, url, json=body)
                self.assertEqual(response.status_code, 401)

    async def test_manual_forecast_snapshot_keeps_nullable_metadata_and_fractional_values(self) -> None:
        forecast = {
            **FORECAST, "source": "manual", "player_id": None, "player_name": None,
            "snapshot_details": {"age": 20.5}, "predicted_value_eur": 300001.25,
        }
        async with api(CollectionStorage(forecast)) as client:
            created = await client.post(COLLECTIONS, headers=AUTHORIZATION, json={"name": "Manual"})
            path = f"{COLLECTIONS}/{created.json()['id']}"
            saved = await client.post(
                f"{path}/items", headers=AUTHORIZATION, json={"prediction_id": FORECAST_ID}
            )
            self.assertEqual(saved.status_code, 204)
            opened = await client.get(path, headers=AUTHORIZATION)
            self.assertEqual(opened.json()["forecasts"], [forecast])

    async def test_private_collection_reads_include_rows_past_the_storage_page_limit(self) -> None:
        storage = CollectionStorage()
        forecast_ids = [FORECAST_ID, str(uuid4()), str(uuid4())]
        for forecast_id in forecast_ids[1:]:
            storage.forecasts[forecast_id] = {**FORECAST, "id": forecast_id, "owner_id": ACCOUNT_ID}

        async with api(storage) as client:
            collections = []
            for name in ("Shortlist", "Watchlist", "Summer targets"):
                created = await client.post(
                    COLLECTIONS, headers=AUTHORIZATION, json={"name": name}
                )
                collections.append(created.json()["id"])
            listed = await client.get(COLLECTIONS, headers=AUTHORIZATION)
            self.assertCountEqual([row["id"] for row in listed.json()], collections)

            path = f"{COLLECTIONS}/{collections[0]}"
            for forecast_id in forecast_ids:
                saved = await client.post(
                    f"{path}/items", headers=AUTHORIZATION, json={"prediction_id": forecast_id}
                )
                self.assertEqual(saved.status_code, 204)
            opened = await client.get(path, headers=AUTHORIZATION)
            self.assertCountEqual(
                [row["id"] for row in opened.json()["forecasts"]], forecast_ids
            )


class CollectionStorage:
    """In-memory stand-in for the Supabase HTTP boundary's grants and ownership rules."""

    def __init__(self, forecast: dict[str, object] | None = None) -> None:
        self.collections: dict[str, dict[str, str]] = {}
        self.forecasts = {FORECAST_ID: {**(FORECAST if forecast is None else forecast), "owner_id": ACCOUNT_ID}}
        self.items: set[tuple[str, str]] = set()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == PUBLISHABLE_KEY
        owner = {
            AUTHORIZATION["Authorization"]: ACCOUNT_ID,
            OTHER_AUTHORIZATION["Authorization"]: OTHER_ACCOUNT,
        }[request.headers["Authorization"]]
        if request.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": owner})
        if request.method in {"POST", "PATCH", "DELETE"}:
            assert "return=representation" in request.headers["Prefer"].split(",")
        if request.url.path == "/rest/v1/predictions":
            assert request.method == "GET"
            return httpx.Response(200, json=[
                forecast for key, forecast in self.forecasts.items()
                if forecast["owner_id"] == owner and request.url.params["id"] == f"eq.{key}"
            ])
        if request.url.path == "/rest/v1/collection_items":
            return self.handle_items(request, owner)
        assert request.url.path == "/rest/v1/collections"
        if request.method == "POST":
            body = json.loads(request.content)
            assert body.keys() == {"name"}
            collection_id = str(uuid4())
            row = {
                "id": collection_id, "owner_id": owner, "created_at": CREATED_AT,
                "name": body["name"],
            }
            self.collections[collection_id] = row
            return httpx.Response(201, json=[row])
        rows = [
            row
            for row in self.collections.values()
            if row["owner_id"] == owner
            and request.url.params.get("id", f"eq.{row['id']}") == f"eq.{row['id']}"
        ]
        if request.method == "PATCH":
            body = json.loads(request.content)
            assert body.keys() == {"name"}
            for row in rows:
                row["name"] = body["name"]
        if request.method == "DELETE":
            for row in rows:
                del self.collections[row["id"]]
                self.items = {link for link in self.items if link[0] != row["id"]}
        assert request.method in {"GET", "PATCH", "DELETE"}
        offset = int(request.url.params.get("offset", "0"))
        rows = rows[offset:offset + 2]
        if "collection_items(" in request.url.params["select"]:
            item_offset = int(request.url.params.get("collection_items.offset", "0"))
            return httpx.Response(200, json=[
                {
                    **row,
                    "collection_items": [
                        {"predictions": self.forecasts[forecast]}
                        for collection, forecast in sorted(self.items) if collection == row["id"]
                    ][item_offset:item_offset + 2],
                }
                for row in rows
            ])
        return httpx.Response(200, json=rows)

    def handle_items(self, request: httpx.Request, owner: str) -> httpx.Response:
        if request.method == "POST":
            body = json.loads(request.content)
            collection, forecast = body["collection_id"], body["prediction_id"]
            link = (collection, forecast)
            if link in self.items and "resolution=ignore-duplicates" in request.headers["Prefer"]:
                return httpx.Response(201, json=[])
            if (
                self.collections.get(collection, {}).get("owner_id") != owner
                or self.forecasts.get(forecast, {}).get("owner_id") != owner
            ):
                return httpx.Response(409, json={"code": "23503"})
            if link in self.items:
                return httpx.Response(409, json={"code": "23505"})
            self.items.add(link)
            return httpx.Response(201, json=[body])

        assert request.method == "DELETE"
        rows = [
            {"collection_id": collection, "prediction_id": forecast}
            for collection, forecast in self.items
            if self.collections[collection]["owner_id"] == owner
            and request.url.params["collection_id"] == f"eq.{collection}"
            and request.url.params["prediction_id"] == f"eq.{forecast}"
        ]
        for row in rows:
            self.items.remove((row["collection_id"], row["prediction_id"]))
        return httpx.Response(200, json=rows)
