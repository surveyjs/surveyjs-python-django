"""Work with Records: GET /api/orders, POST /api/orders/query and /count, the writes of records-edit, and (demo only)
X-Demo-Fail, Start over and a visitor's own copy of the orders. The reference's RecordsTest and RecordsSandboxTest.

Each TestCase test runs in a transaction that is rolled back, sqlite_sequence included: every test starts from the
seeded orders, and the next new id is 241."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from asgiref.sync import async_to_sync
from django.conf import settings
from django.test import TestCase, override_settings

from examples.models import Order
from examples.tests.helpers import ApiClient, SandboxTestCase, asgi_client, drop_sandbox_aliases

READ = {"skip": 0, "take": 10, "filter": None, "sort": []}
SEEDED: list[dict[str, Any]] = json.loads((settings.BASE_DIR / "shared/seed/orders.json").read_text(encoding="utf-8"))

SHAPE = "Expected { skip, take, filter, sort }"
RANGE = "skip must be 0 or more and take 1 to 100"
FILTER = "The filter is not valid"


class RecordsTests(TestCase):
    def setUp(self) -> None:
        self.api = ApiClient(self.client)

    def json(self, response: Any) -> Any:
        return json.loads(response.content)

    def orders(self) -> list[dict[str, Any]]:
        return self.json(self.api.get("/api/orders"))

    def by_id(self, id: int) -> dict[str, Any] | None:
        return next((order for order in self.orders() if order["id"] == id), None)

    def error(self, response: Any, status: int, text: str) -> None:
        self.assertEqual((response.status_code, self.json(response)), (status, {"error": text}))

    def query(self, body: Any, **kwargs: Any) -> Any:
        return self.api.post("/api/orders/query", json_body=body, **kwargs)

    def query_ids(self, tree: Any, sort: list[dict[str, Any]] | None = None) -> list[int]:
        page = self.json(self.query({**READ, "take": 100, "filter": tree, "sort": sort or []}))
        self.assertLessEqual(page["total"], 100)
        return [order["id"] for order in page["records"]]

    # records-load

    def test_get_returns_every_order_in_key_order_as_seeded(self) -> None:
        response = self.api.get("/api/orders")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.json(response), SEEDED)   # the same values: priority is true or false
        self.assertEqual(len(self.json(response)), 240)

    # records-query

    def test_query_returns_one_page_and_the_total(self) -> None:
        page = self.json(self.query({**READ, "skip": 10}))
        self.assertEqual(page["total"], 240)
        self.assertEqual([order["id"] for order in page["records"]], list(range(11, 21)))
        self.assertEqual(page["records"][0], SEEDED[10])

    def test_query_filters_with_a_tree_and_sorts_with_the_key_last(self) -> None:
        tree = {"and": [{"field": "country", "op": "equal", "value": "germany"}, {"field": "priority", "op": "equal", "value": True}]}
        page = self.json(self.query({**READ, "take": 100, "filter": tree, "sort": [{"field": "amount", "direction": "desc"}]}))
        expected = [o["id"] for o in sorted((o for o in SEEDED if o["country"] == "Germany" and o["priority"]),
                                            key=lambda o: (-o["amount"], o["id"]))]
        self.assertTrue(expected)
        self.assertEqual([order["id"] for order in page["records"]], expected)
        self.assertEqual(page["total"], len(expected))

    def test_a_quote_in_a_value_is_a_value(self) -> None:
        page = self.json(self.query({**READ, "take": 100, "filter": {"field": "customer", "op": "contains", "value": "O'Brien"}}))
        expected = sum(1 for o in SEEDED if o["customer"] == "Liam O'Brien")
        self.assertGreater(expected, 0)
        self.assertEqual(page["total"], expected)
        self.assertEqual({order["customer"] for order in page["records"]}, {"Liam O'Brien"})

    def test_negations_keep_the_rows_whose_field_is_null(self) -> None:
        """The two-valued rule: ~Q alone would drop them, as SQL's NOT (NULL = 'new') is NULL, not true."""
        nulls = {o["id"] for o in SEEDED if o["status"] is None}
        self.assertTrue(nulls)
        expected = [o["id"] for o in SEEDED if o["status"] != "new"]
        for tree in ({"field": "status", "op": "notequal", "value": "new"},
                     {"not": {"field": "status", "op": "equal", "value": "new"}}):
            ids = [order["id"] for page in (0, 100, 200)
                   for order in self.json(self.query({**READ, "skip": page, "take": 100, "filter": tree}))["records"]]
            self.assertEqual(ids, expected, tree)
            self.assertLessEqual(nulls, set(ids))
        self.assertEqual(self.query_ids({"not": {"field": "status", "op": "notequal", "value": "new"}}),
                         [o["id"] for o in SEEDED if o["status"] == "new"][:100])

    def test_a_value_is_coerced_to_its_fields_type(self) -> None:
        eleven = self.query_ids({"field": "quantity", "op": "equal", "value": 11})
        self.assertTrue(eleven)
        self.assertEqual(self.query_ids({"field": "quantity", "op": "equal", "value": " 11 "}), eleven)
        self.assertEqual(self.query_ids({"field": "quantity", "op": "equal", "value": 10.5}), [])   # not 10: no rounding
        urgent = [o["id"] for o in SEEDED if o["priority"]]
        self.assertTrue(urgent)
        self.assertEqual(self.query_ids({"field": "priority", "op": "equal", "value": "TRUE"}), urgent)
        self.error(self.query({**READ, "filter": {"field": "priority", "op": "equal", "value": "yes"}}), 400, FILTER)
        self.error(self.query({**READ, "filter": {"field": "ordered_on", "op": "less", "value": "2026-02-30"}}), 400, FILTER)

    def test_percent_and_underscore_are_taken_literally(self) -> None:
        for text in ("100%", "_"):
            expected = [o["id"] for o in SEEDED if o["product"] and text in o["product"].lower()]
            self.assertTrue(expected, text)
            self.assertEqual(self.query_ids({"field": "product", "op": "contains", "value": text}), expected)

    def test_text_compares_trimmed_and_in_lower_case_unicode_included(self) -> None:
        expected = [o["id"] for o in SEEDED if (o["country"] or "").strip().lower() == "germany"]
        self.assertEqual(self.query_ids({"field": "country", "op": "equal", "value": "  GERMANY "}), expected)
        accented = [o["id"] for o in SEEDED if "é" in (o["customer"] or "").lower()]
        self.assertTrue(accented)
        self.assertEqual(self.query_ids({"field": "customer", "op": "contains", "value": "É"}), accented)   # examples/db.py's lower()

    def test_empty_values_sort_last_in_both_directions(self) -> None:
        empty = {o["id"] for o in SEEDED if not o["status"]}
        self.assertTrue(empty)
        for direction in ("asc", "desc"):
            page = self.json(self.query({**READ, "skip": 240 - len(empty), "take": 100,
                                         "sort": [{"field": "status", "direction": direction}]}))
            self.assertEqual({order["id"] for order in page["records"]}, empty, direction)

    def test_count_returns_the_total_a_filter_matches(self) -> None:
        expected = sum(1 for o in SEEDED if o["status"] is None)
        count = lambda body: self.json(self.api.post("/api/orders/count", json_body=body))
        self.assertEqual(count({"filter": {"field": "status", "op": "empty"}}), {"total": expected})
        self.assertEqual(count({"filter": None}), {"total": 240})

    def test_query_refuses_a_body_it_does_not_expect(self) -> None:
        for name, body, text in [
            ("not an object", [1, 2], SHAPE),
            ("a missing key", {"skip": 0, "take": 10, "filter": None}, SHAPE),
            ("an extra key", {**READ, "search": "x"}, SHAPE),
            ("sort is not a list", {**READ, "sort": "amount"}, SHAPE),
            ("a sort item without a field", {**READ, "sort": [{"direction": "asc"}]}, SHAPE),
            ("a sort direction", {**READ, "sort": [{"field": "amount", "direction": "up"}]}, SHAPE),
            ("skip below 0", {**READ, "skip": -1}, RANGE),
            ("take 0", {**READ, "take": 0}, RANGE),
            ("take over 100", {**READ, "take": 101}, RANGE),
            ("take as text", {**READ, "take": "10"}, RANGE),
            ("take as a boolean", {**READ, "take": True}, RANGE),
            ("an unknown operator", {**READ, "filter": {"field": "amount", "op": "like", "value": 1}}, FILTER),
            ("expression text", {**READ, "filter": "{amount} > 1"}, FILTER),
            ("a value of the wrong type", {**READ, "filter": {"field": "amount", "op": "greater", "value": "a lot"}}, FILTER),
            ("a group of one", {**READ, "filter": {"and": [{"const": True}]}}, FILTER),
            ("an unknown filter field", {**READ, "filter": {"field": "secret", "op": "equal", "value": 1}}, "Unknown field: secret"),
            ("an unknown sort field", {**READ, "sort": [{"field": "secret"}]}, "Unknown field: secret"),
        ]:
            with self.subTest(name):
                self.error(self.query(body), 400, text)

    def test_a_body_that_is_not_json_gets_the_endpoints_own_error(self) -> None:
        """As the reference's json_decode: not the app's usual "The request body is not valid JSON"."""
        self.error(self.api.post("/api/orders/query", body=b"skip=0"), 400, SHAPE)
        self.error(self.api.post("/api/orders/count", body=b"skip=0"), 400, "Expected { filter }")
        self.error(self.api.post("/api/orders", body=b"skip=0"), 422, "Expected an order: a JSON object")
        self.error(self.api.request("PATCH", "/api/orders/1", body=b"skip=0"), 422, "Expected an order: a JSON object")
        self.assertEqual(self.orders(), SEEDED)

    def test_a_missing_or_null_direction_sorts_ascending(self) -> None:
        for item in ({"field": "amount"}, {"field": "amount", "direction": None}):
            amounts = [order["amount"] for order in self.json(self.query({**READ, "sort": [item]}))["records"]]
            self.assertEqual(amounts, sorted(amounts))

    def test_count_refuses_a_body_it_does_not_expect(self) -> None:
        count = lambda body: self.api.post("/api/orders/count", json_body=body)
        self.error(count(READ), 400, "Expected { filter }")
        self.error(count({"filter": {"field": "secret", "op": "empty"}}), 400, "Unknown field: secret")
        self.error(count({"filter": {"nope": []}}), 400, FILTER)

    # records-edit

    def test_insert_then_update_round_trip(self) -> None:
        response = self.api.post("/api/orders", json_body={"id": 7, "customer": "Zoë Laurent", "amount": 12.5})
        self.assertEqual(response.status_code, 201)
        stored = self.json(response)
        self.assertEqual(stored, {"id": 241, "customer": "Zoë Laurent", "country": None, "product": None, "quantity": None,
                                  "amount": 12.5, "ordered_on": datetime.now(UTC).date().isoformat(), "status": "new",
                                  "priority": False})   # the id in the body is ignored: the database assigns it

        self.assertEqual(self.api.request("PATCH", "/api/orders/241", json_body={"quantity": 3, "priority": True}).status_code, 204)

        self.assertEqual(self.by_id(241), {**stored, "quantity": 3, "priority": True})
        self.assertEqual(self.by_id(7), SEEDED[6])   # order 7 didn't change

    def test_update_changes_only_the_fields_it_receives(self) -> None:
        self.assertEqual(self.api.request("PATCH", "/api/orders/1", json_body={"status": None}).status_code, 204)
        self.assertEqual(self.by_id(1), {**SEEDED[0], "status": None})

    def test_delete_removes_one_order(self) -> None:
        self.assertEqual(self.api.delete("/api/orders/5").status_code, 204)
        self.assertEqual(Order.objects.count(), 239)
        self.assertIsNone(self.by_id(5))

    def test_an_unknown_order_is_404(self) -> None:
        self.error(self.api.request("PATCH", "/api/orders/999", json_body={"quantity": 1}), 404, "Unknown order")
        for id in ("999", "abc", "-1", "1.0", "99999999999999999999"):
            self.error(self.api.delete(f"/api/orders/{id}"), 404, "Unknown order")
        self.assertEqual(self.orders(), SEEDED)

    def test_a_write_with_an_unknown_field_or_a_wrong_type_is_422(self) -> None:
        for name, method, url, body, text in [
            ("insert: not an object", "POST", "/api/orders", [1, 2], "Expected an order: a JSON object"),
            ("insert: an unknown field", "POST", "/api/orders", {"discount": 5}, "Unknown field: discount"),
            ("insert: a number as text", "POST", "/api/orders", {"quantity": "3"}, "quantity must be a whole number or null"),
            ("insert: a fraction for a whole number", "POST", "/api/orders", {"quantity": 1.5}, "quantity must be a whole number or null"),
            ("insert: a boolean as a whole number", "POST", "/api/orders", {"quantity": True}, "quantity must be a whole number or null"),
            ("insert: a text as a number", "POST", "/api/orders", {"amount": "ten"}, "amount must be a number or null"),
            ("insert: a date", "POST", "/api/orders", {"ordered_on": "02.12.2026"}, "ordered_on must be a date (YYYY-MM-DD) or null"),
            ("insert: no such day", "POST", "/api/orders", {"ordered_on": "2026-02-30"}, "ordered_on must be a date (YYYY-MM-DD) or null"),
            ("insert: a boolean", "POST", "/api/orders", {"priority": "yes"}, "priority must be true or false or null"),
            ("insert: a text", "POST", "/api/orders", {"customer": {"first": "Ann"}}, "customer must be a text or null"),
            ("update: an id in the body", "PATCH", "/api/orders/1", {"id": 2, "quantity": 1}, "The id can't be changed"),
            ("update: no fields", "PATCH", "/api/orders/1", {}, "Expected the changed fields"),
            ("update: an unknown field", "PATCH", "/api/orders/1", {"discount": 5}, "Unknown field: discount"),
            ("update: a wrong type", "PATCH", "/api/orders/1", {"amount": "12"}, "amount must be a number or null"),
        ]:
            with self.subTest(name):
                self.error(self.api.request(method, url, json_body=body), 422, text)
        self.assertEqual(self.orders(), SEEDED)   # nothing changed

    def test_other_methods_are_405_with_the_paths_methods(self) -> None:
        response = self.api.request("PUT", "/api/orders/1", json_body={"quantity": 1})
        self.assertEqual((response.status_code, response["Allow"]), (405, "DELETE, PATCH"))
        self.assertEqual(self.api.get("/api/orders/query").status_code, 405)

    # Demo only

    def test_the_demo_fails_a_write_on_request_and_never_a_read(self) -> None:
        fail = {"X-Demo-Fail": "1"}
        self.error(self.api.request("PATCH", "/api/orders/1", json_body={"quantity": 1}, headers=fail), 503,
                   "The demo failed this write on purpose")
        self.assertEqual(self.api.post("/api/orders", json_body={}, headers=fail).status_code, 503)
        self.assertEqual(self.api.delete("/api/orders/1", headers=fail).status_code, 503)
        self.assertEqual(self.api.get("/api/orders", headers=fail).status_code, 200)
        self.assertEqual(self.query(READ, headers=fail).status_code, 200)
        self.assertEqual(self.api.post("/api/orders/count", json_body={"filter": None}, headers=fail).status_code, 200)
        self.assertEqual(self.orders(), SEEDED)

    def test_start_over_restores_the_seeded_orders(self) -> None:
        self.assertEqual(self.api.request("PATCH", "/api/orders/1", json_body={"quantity": 99}).status_code, 204)
        self.assertEqual(self.api.delete("/api/orders/2").status_code, 204)
        self.assertEqual(self.api.post("/api/orders", json_body={}).status_code, 201)

        refused = self.api.post("/demo/orders/reset", headers={"Sec-Fetch-Site": "cross-site"})
        self.error(refused, 403, "Start over works from this site's page only")
        self.assertEqual(self.api.post("/demo/orders/reset").status_code, 403)   # no Sec-Fetch-Site: an old browser or a script
        self.assertEqual(self.by_id(1)["quantity"], 99)
        reset = self.api.post("/demo/orders/reset", headers={"Sec-Fetch-Site": "same-origin"})   # no CSRF token needed
        self.assertEqual((reset.status_code, reset.content), (204, b""))

        self.assertEqual(self.orders(), SEEDED)
        # AUTOINCREMENT: an id is never used twice, even after a reset
        self.assertEqual(self.json(self.api.post("/api/orders", json_body={}))["id"], 242)
        self.assertEqual(self.api.get("/demo/orders/reset").status_code, 405)

    def test_the_data_panel_shows_the_row_count_and_what_changed(self) -> None:
        self.assertEqual(self.json(self.api.get("/demo/stored/records-load")), {"orders": "240 rows"})
        self.assertEqual(self.json(self.api.get("/demo/stored/records-query")), {"orders": "240 rows"})
        self.api.request("PATCH", "/api/orders/1", json_body={"quantity": 99, "status": "new"})
        self.api.delete("/api/orders/2")
        added = self.json(self.api.post("/api/orders", json_body={"customer": "Ann"}))
        self.assertEqual(self.json(self.api.get("/demo/stored/records-edit")), {
            "orders": "240 rows",
            "added": [added],
            "changed": [{"changed": ["quantity", "status"], **self.by_id(1)}],
            "removed": [2],
        })


def sandbox_file(sid: str) -> Path:
    return Path(settings.DATA_DIR) / "sandbox" / f"{sid}.sqlite"


@override_settings(DEMO_MODE=True)
class RecordsSandboxTests(SandboxTestCase):
    """RecordsSandboxTest: on the demo each visitor writes to their own copy of the seeded database."""

    def test_one_visitors_writes_do_not_show_for_another(self) -> None:
        async def run() -> dict[str, Any]:
            async with asgi_client(cookies={"demo_user": "alice"}) as ann, asgi_client(cookies={"demo_user": "alice"}) as ben:
                await ann.get("/api/orders")
                await ben.get("/api/orders")
                return {
                    "patch": (await ann.patch("/api/orders/1", json={"quantity": 99})).status_code,
                    "delete": (await ann.delete("/api/orders/2")).status_code,
                    "post": (await ann.post("/api/orders", json={"customer": "Ann"})).status_code,
                    "ann": (await ann.get("/api/orders")).json(), "ben": (await ben.get("/api/orders")).json(),
                    "sids": (ann.cookies.get("demo_sid"), ben.cookies.get("demo_sid")),
                }
        result = async_to_sync(run)()
        self.assertEqual([result["patch"], result["delete"], result["post"]], [204, 204, 201])
        ann = {order["id"]: order for order in result["ann"]}
        self.assertNotEqual(*result["sids"])
        self.assertEqual([ann[1]["quantity"], 2 in ann, result["ann"][-1]["id"]], [99, False, 241])
        self.assertEqual(result["ben"], SEEDED)
        self.assertEqual(Order.objects.count(), 240)   # the seeded database itself doesn't change
        self.assertEqual(Order.objects.get(pk=1).quantity, SEEDED[0]["quantity"])

    def test_a_sandbox_made_before_the_orders_table_is_replaced(self) -> None:
        """A copy from before a migration that added a table (orders) starts over from the seed, as the reference's
        Sandbox does; a current copy keeps its writes."""
        async def patch_and_read() -> tuple[str, int]:
            async with asgi_client(cookies={"demo_user": "alice"}) as visitor:
                await visitor.patch("/api/orders/1", json={"quantity": 99})
                orders = (await visitor.get("/api/orders")).json()
                return visitor.cookies.get("demo_sid"), orders[0]["quantity"]
        sid, quantity = async_to_sync(patch_and_read)()
        self.assertEqual(quantity, 99)   # a current copy keeps its writes

        drop_sandbox_aliases()   # as after a restart: the next request registers the sandbox again
        old = sqlite3.connect(sandbox_file(sid), autocommit=True)
        try:
            old.execute("DROP TABLE orders")
            old.execute("INSERT INTO customers (email) VALUES ('kept@example.com')")
        finally:
            old.close()

        async def read() -> tuple[Any, Any]:
            async with asgi_client(cookies={"demo_user": "alice", "demo_sid": sid}) as visitor:
                return (await visitor.get("/api/orders")).json(), (await visitor.get("/demo/stored/async-functions")).json()
        orders, stored = async_to_sync(read)()
        self.assertEqual(orders, SEEDED)
        self.assertNotIn("kept@example.com", stored["customers"])

        async def write() -> None:
            async with asgi_client(cookies={"demo_user": "alice", "demo_sid": sid}) as visitor:
                await visitor.patch("/api/orders/1", json={"quantity": 7})
        async_to_sync(write)()
        drop_sandbox_aliases()   # a sandbox with every table is kept on its next first use
        orders, _ = async_to_sync(read)()
        self.assertEqual(orders[0]["quantity"], 7)
