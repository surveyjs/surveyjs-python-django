"""The validated read request for server-side pagination: { skip, take, filter, sort }. The client sends
IDataSourceReadRequest with filter = toFilterTree(request.filter). Anything else answers 400 { error }.
The checks are plumbing; examples/views/records_query.py shows what the view does with the result.
"""

from dataclasses import dataclass
from typing import Any

from django.http import HttpRequest

from examples.errors import ApiError
from examples.integration.filter_tree import Field, is_valid
from examples.integration.stored_json import read_json_or_none

MAX_TAKE = 100


@dataclass(frozen=True)
class ReadRequest:
    skip: int
    take: int
    filter: dict[str, Any] | None
    sort: list[tuple[str, str]]
    """(field, direction) pairs, the key last"""

    @classmethod
    def parse(cls, request: HttpRequest, fields: dict[str, Field], key: str) -> "ReadRequest":
        """fields is the allowlist (field name -> (model field, type)). The sort ends with key, unless the request
        already sorts by it: records with equal values keep one order from page to page."""
        body = _exact_keys(read_json_or_none(request), ["skip", "take", "filter", "sort"])
        if not isinstance(body["sort"], list):
            raise ApiError(400, "Expected { skip, take, filter, sort }")
        skip, take = body["skip"], body["take"]
        if not _is_int(skip) or skip < 0 or not _is_int(take) or take < 1 or take > MAX_TAKE:
            raise ApiError(400, f"skip must be 0 or more and take 1 to {MAX_TAKE}")

        sort: dict[str, tuple[str, str]] = {}
        for item in [*body["sort"], {"field": key, "direction": "asc"}]:
            if not isinstance(item, dict) or set(item) - {"field", "direction"} or not isinstance(item.get("field"), str) \
                    or item.get("direction") not in (None, "asc", "desc"):   # missing or null: asc
                raise ApiError(400, "Expected { skip, take, filter, sort }")
            direction = item.get("direction") or "asc"
            if item["field"] not in fields:
                raise ApiError(400, f"Unknown field: {item['field']}")
            sort.setdefault(item["field"], (item["field"], direction))   # a field sorted twice keeps its first place

        return cls(skip, take, _filter(body["filter"]), list(sort.values()))


def filter_from(request: HttpRequest) -> dict[str, Any] | None:
    """The body of the optional count: { filter } -> the checked tree, or None for no filter."""
    return _filter(_exact_keys(read_json_or_none(request), ["filter"])["filter"])


def _exact_keys(body: Any, keys: list[str]) -> dict[str, Any]:
    """The JSON body as an object with exactly these keys."""
    if not isinstance(body, dict) or sorted(body) != sorted(keys):
        raise ApiError(400, f"Expected {{ {', '.join(keys)} }}")
    return body


def _filter(tree: Any) -> dict[str, Any] | None:
    if tree is not None and not is_valid(tree):
        raise ApiError(400, "The filter is not valid")
    return tree


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
