"""Filter, Sort, and Paginate on the Server: POST /api/orders/query answers one page and the total, POST
/api/orders/count the total alone. The list sends its filter as a tree (toFilterTree), never as an expression."""

from django.http import HttpRequest, JsonResponse

from examples.integration.filter_tree import Field, order_by, where
from examples.integration.orders import records
from examples.integration.read_request import ReadRequest, filter_from
from examples.models import Order


# region sjs:records-query.server
# Map allowed filter and sort fields to model fields and types
ORDER_FIELDS: dict[str, Field] = {
    "id": ("id", "number"), "customer": ("customer", "string"), "country": ("country", "string"),
    "product": ("product", "string"), "quantity": ("quantity", "number"), "amount": ("amount", "number"),
    "ordered_on": ("ordered_on", "date"), "status": ("status", "string"), "priority": ("priority", "boolean"),
}


# Accept the filter tree in the POST body for a read-only query
def query_orders(request: HttpRequest) -> JsonResponse:
    # Use the order ID to break ties so that the order stays consistent across pages
    read = ReadRequest.parse(request, ORDER_FIELDS, key="id")
    orders = Order.objects.filter(where(read.filter, ORDER_FIELDS))
    # Count all matching orders before taking a page
    total = orders.count()
    orders = orders.order_by(*(order_by(ORDER_FIELDS[field], direction) for field, direction in read.sort))
    return JsonResponse({"records": records(orders[read.skip:read.skip + read.take]), "total": total})
# endregion


# POST /api/orders/count — { filter } → { total }: the Filter Control's "Show N items", without reading the records
def count_orders(request: HttpRequest) -> JsonResponse:
    tree = filter_from(request)   # 400 { error } unless the body fits
    return JsonResponse({"total": Order.objects.filter(where(tree, ORDER_FIELDS)).count()})
