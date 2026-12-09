"""The orders table as the Work with Records examples read and write it: a row as the client reads it, and the
checked values of a write. Plumbing: examples/views/records_*.py show what the views do.
"""

import math
import re
from datetime import UTC, date, datetime
from typing import Any

from django.db.models import QuerySet
from django.http import HttpRequest

from examples.errors import ApiError
from examples.integration.stored_json import read_json_or_none
from examples.models import Order

WRITABLE = {"customer": "string", "country": "string", "product": "string", "quantity": "integer", "amount": "number",
            "ordered_on": "date", "status": "string", "priority": "boolean"}
"""The fields a client may write, and their types. "id" is the key: the database assigns it."""

TYPE_NAMES = {"string": "a text", "integer": "a whole number", "number": "a number", "date": "a date (YYYY-MM-DD)",
              "boolean": "true or false"}


def records(orders: QuerySet[Order]) -> list[dict[str, Any]]:
    """Orders as the client reads them: every column, by name, priority as true or false."""
    return list(orders.values())


def order_values(request: HttpRequest, update: bool = False) -> dict[str, Any]:
    """The fields of a write, checked: 422 { error } for a body that isn't an object, an unknown field or a value of
    the wrong type. An id in the body is ignored on insert (the database assigns it) and refused on update (it can't
    change). An update needs at least one field: the list sends the changed ones."""
    body = read_json_or_none(request)
    if not isinstance(body, dict):
        raise ApiError(422, "Expected an order: a JSON object")
    values: dict[str, Any] = {}
    for field, value in body.items():
        if field == "id":
            if update:
                raise ApiError(422, "The id can't be changed")
            continue
        if field not in WRITABLE:
            raise ApiError(422, f"Unknown field: {field}")
        if value is not None and not _is_of_type(WRITABLE[field], value):
            raise ApiError(422, f"{field} must be {TYPE_NAMES[WRITABLE[field]]} or null")
        values[field] = bool(value) if WRITABLE[field] == "boolean" else value   # a cleared check box is false
    if update and not values:
        raise ApiError(422, "Expected the changed fields")
    return values


def today() -> str:
    """Today on the server, YYYY-MM-DD (UTC): a new order's default ordered_on."""
    return datetime.now(UTC).date().isoformat()


def insert(values: dict[str, Any]) -> dict[str, Any]:
    """Insert checked values (order_values) and return the stored order, with its id and what the database filled in."""
    order = Order.objects.create(**values)
    return records(Order.objects.filter(pk=order.pk))[0]


def find(order_id: str) -> QuerySet[Order]:
    """The order with this id from the URL: none for an id that isn't a whole number SQLite can hold, so "abc" is an
    unknown order, not an error."""
    if re.fullmatch(r"[0-9]{1,18}", order_id) is None:
        return Order.objects.none()
    return Order.objects.filter(pk=int(order_id))


def _is_of_type(type: str, value: Any) -> bool:
    match type:
        case "string":
            return isinstance(value, str)
        case "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        case "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        case "date":
            return isinstance(value, str) and _is_date(value)
        case _:
            return isinstance(value, bool)


def _is_date(value: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True
