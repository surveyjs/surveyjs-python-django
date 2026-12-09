"""Demo only: records-edit's "Fail the next write" sends its next write to /api/orders with X-Demo-Fail, and this
answers it with 503 before it reaches the view, so the page can show what a failed write does. Nothing is written.
Delete this file (and its MIDDLEWARE line) when you copy an example."""

from django.http import JsonResponse

from examples.middleware import SyncAndAsyncMiddleware


class DemoFailWriteMiddleware(SyncAndAsyncMiddleware):
    def process_request(self, request):
        # POST /api/orders, PATCH and DELETE /api/orders/<id>; never a read, such as POST /api/orders/query
        match request.method:
            case "POST":
                write = request.path == "/api/orders"
            case "PATCH" | "DELETE":
                write = request.path.startswith("/api/orders/")
            case _:
                write = False
        if write and "X-Demo-Fail" in request.headers:
            return JsonResponse({"error": "The demo failed this write on purpose"}, status=503)
        return None
