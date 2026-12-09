"""Add, Edit, and Delete Records: POST /api/orders, PATCH and DELETE /api/orders/<id>. The list reads with
GET /api/orders (examples/views/records_load.py) and writes one record at a time here."""

from django.http import HttpRequest, HttpResponse, JsonResponse

from examples.integration.orders import find, insert, order_values, today


# region sjs:records-edit.server
def add_order(request: HttpRequest) -> JsonResponse:
    values = order_values(request)
    order = insert({"ordered_on": today(), "status": "new", **values})
    # Return the saved order so that the matrix can use its assigned ID
    return JsonResponse(order, status=201)


def change_order(request: HttpRequest, order_id: str) -> HttpResponse:
    values = order_values(request, update=True)
    order = find(order_id)
    if not order.exists():
        return JsonResponse({"error": "Unknown order"}, status=404)
    # Update only the fields sent by the client
    order.update(**values)
    return HttpResponse(status=204)


def delete_order(request: HttpRequest, order_id: str) -> HttpResponse:
    deleted, _ = find(order_id).delete()
    if not deleted:
        return JsonResponse({"error": "Unknown order"}, status=404)
    return HttpResponse(status=204)
# endregion
