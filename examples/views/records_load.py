"""Load All Records into the Client: GET /api/orders, every order for the list to filter, sort and page in the
browser. records-edit reads with it too."""

from django.http import HttpRequest, JsonResponse

from examples.integration.orders import records
from examples.models import Order


# region sjs:records-load.server
# Return the full dataset for client-side filtering, sorting, and pagination
def load_orders(request: HttpRequest) -> JsonResponse:
    return JsonResponse(records(Order.objects.order_by("id")), safe=False)
# endregion
