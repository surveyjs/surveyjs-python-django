"""Use Relational Storage: POST /api/claims keeps the original JSON and its version, then copies the stable answer
keys (valueName) into the claims columns, in one transaction."""

from django.db import router, transaction
from django.http import HttpRequest, JsonResponse

from examples.integration.stored_json import insert_response, read_json
from examples.models import Claim


# region sjs:relational-storage.server
def save_claim(request: HttpRequest) -> JsonResponse:
    # Decode the raw body so that empty JSON objects stay objects
    body = read_json(request)
    if not isinstance(body, dict) or body.get("data") is None or body.get("definitionVersion") is None:
        return JsonResponse({"error": "Expected { data, definitionVersion }"}, status=400)
    data = body["data"]
    answers = data if isinstance(data, dict) else {}

    # Save the full response and its queryable columns in one transaction
    # on the database the router writes Claim rows to (the visitor's sandbox on the demo)
    with transaction.atomic(using=router.db_for_write(Claim)):
        id = insert_response("claim", data, body["definitionVersion"])
        Claim.objects.create(response_id=id, customer_email=answers.get("customer_email"),
                             amount=answers.get("amount"))

    return JsonResponse({"id": id}, status=201)
# endregion
