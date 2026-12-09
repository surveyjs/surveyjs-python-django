"""Save Responses: POST /api/responses stores submitted answers as one JSON document.

examples/urls.py routes POST /api/responses to validate_response.py instead when VALIDATE_RESPONSES=true.
"""

from django.http import HttpRequest, JsonResponse

from examples.integration.stored_json import insert_response, read_json


# region sjs:save-response.server
def save(request: HttpRequest) -> JsonResponse:
    # Decode the raw body so that empty JSON objects stay objects
    body = read_json(request)
    if not isinstance(body, dict) or "formId" not in body or "data" not in body:
        return JsonResponse({"error": "Expected { formId, data }"}, status=400)

    id = insert_response(body["formId"], body["data"])

    return JsonResponse({"id": id}, status=201)
# endregion
