"""POST /api/orders/query returns the records survey-core's own list returns when it filters and sorts the same
orders itself: shared/seed/records-parity.json, written by shared/seed/records-parity.mjs. The reference's
RecordsQueryParityTest."""

import json
from typing import Any

from django.conf import settings
from django.test import TestCase

from examples.tests.helpers import ApiClient

CASES: list[dict[str, Any]] = json.loads((settings.BASE_DIR / "shared/seed/records-parity.json").read_text(encoding="utf-8"))["cases"]

DIFFERENCES = {
    "anyof and not anyof": ("order", "Sorted by customer: SQLite compares code points, so names that start with Á, Å, É or Ø"
                            " sort after Z. The list sorts with localeCompare(), which puts them among A, E and O."),
    "sort text with _ and -": ("order", "SQLite sorts '-' (U+002D) before '_' (U+005F). The list's localeCompare() puts '_'"
                               " first: 'USB_C hub' before 'USB-C cable'."),
    "sort non-ASCII names": ("order", "SQLite compares code points, so names that start with Á, Å, É or Ø sort after Z. The"
                             " list sorts with localeCompare(), which puts them among A, E and O."),
}
"""The cases SQLite can't answer as the list does: (what differs, why). Each still runs. "order": the same records in
another order. "records": other records. A case that starts to match fails, so it leaves this list. The reference
also lists "contains non-ASCII, lower case": examples/db.py's Unicode lower() makes it match here."""


class RecordsQueryParityTests(TestCase):
    def ids(self, case: dict[str, Any]) -> tuple[list[int], int]:
        api, ids, total, skip = ApiClient(self.client), [], None, 0
        while total is None or skip < total:
            response = api.post("/api/orders/query", json_body={"skip": skip, "take": 100, "filter": case["filter"], "sort": case["sort"]})
            self.assertEqual(response.status_code, 200, f"{case['name']}: {response.content!r}")
            page = json.loads(response.content)
            total = page["total"]
            ids += [order["id"] for order in page["records"]]
            skip += 100
        return ids, total

    def test_the_server_filters_and_sorts_as_the_list_does(self) -> None:
        matched = 0
        for case in CASES:
            with self.subTest(case["name"]):
                ids, total = self.ids(case)
                if case["name"] in DIFFERENCES:
                    kind, why = DIFFERENCES[case["name"]]
                    self.assertNotEqual(ids, case["ids"], f"{case['name']} matches the list now: remove it from DIFFERENCES")
                    if kind == "order":
                        self.assertEqual(sorted(ids), sorted(case["ids"]), f"{case['name']}: the same records in another order")
                    continue
                self.assertEqual(total, len(case["ids"]), f"{case['name']}: total")
                self.assertEqual(ids, case["ids"], f"{case['name']}: {case['expression']}")
                matched += 1
        self.assertEqual(matched, len(CASES) - len(DIFFERENCES))

    def test_every_case_in_differences_is_in_the_fixture(self) -> None:
        self.assertLessEqual(set(DIFFERENCES), {case["name"] for case in CASES})
