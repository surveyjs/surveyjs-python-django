"""Load JSON Schemas, Variables, and Answers: GET /claim (Option A) and GET /api/forms/<id> (Option B).

Creator, the Dashboard and the other Creator examples read .definition from the same GET /api/forms/<id>.
"""

import json

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

from examples.db import JsonExtract
from examples.models import Form, Response
from examples.pages import render_example

DEFINITION = settings.BASE_DIR / "shared" / "definitions" / "load-definition-variables-data.json"


# region sjs:load-definition-variables-data.server
def claim_page(request: HttpRequest) -> HttpResponse:
    definition = json.loads(DEFINITION.read_text(encoding="utf-8"))
    user = request.user
    variables = {"user": {"name": user.get_full_name(), "plan": user.plan} if user.is_authenticated else {"name": None, "plan": None}}
    # Use Django's json_script filter in the template to embed the schema and variables
    return render_example(request, "load-definition-variables-data", form_definition=definition, form_variables=variables)


def get_form(request: HttpRequest, form_id: str) -> JsonResponse:
    if (form := Form.objects.filter(key=form_id).first()) is None:
        return JsonResponse({"error": "Unknown form"}, status=404)
    user, record = request.user, request.GET.get("record", "")
    saved = Response.objects.filter(id=record) if record.isdigit() else Response.objects.none()
    # Look a claim request up among the signed-in customer's own claims only
    if form_id == "claim-request":
        email = user.email if user.is_authenticated else ""
        saved = saved.annotate(email=JsonExtract("data", "$.customer_email")).filter(form_id="claim", email=email)
    answers = saved.values_list("data", flat=True).first()
    return JsonResponse({
        "definition": json.loads(form.json),
        "variables": {"user": {"name": user.get_full_name(), "plan": user.plan} if user.is_authenticated else {"name": None, "plan": None}},
        # Return an empty JSON object when there are no saved answers
        "data": json.loads(answers) if answers else {},
    })
# endregion
