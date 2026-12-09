"""Load and Save Form JSON Schemas: PUT /api/forms/<id> stores a definition from Survey Creator.

GET /api/forms/<id> is in load_definition_variables_data.py: Creator reads its .definition. This file holds only
the PUT, so examples/urls.py can route to lint_definition.py in its place when LINT_DEFINITIONS=true.
"""

from django.http import HttpRequest, HttpResponse, JsonResponse

from examples.auth import can
from examples.integration.stored_json import dumps, read_json
from examples.models import Form


# region sjs:creator-load-save.server
def put_form(request: HttpRequest, form_id: str) -> HttpResponse:
    if not can(request.user, "edit-forms"):
        return JsonResponse({"error": "You don't have editor rights: only editors can change forms"}, status=403)
    # Decode the raw body so that empty JSON objects stay objects
    Form.objects.update_or_create(key=form_id, defaults={"json": dumps(read_json(request))})
    return HttpResponse(status=204)
# endregion
