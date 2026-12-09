"""Lint JSON Schemas: PUT /api/forms/<id> linted by the SurveyJS service before it is stored.

examples/urls.py routes PUT /api/forms/<id> here instead of creator_load_save.py when LINT_DEFINITIONS=true.
"""

from django.http import HttpRequest, HttpResponse, JsonResponse

from examples.auth import acan
from examples.integration.stored_json import dumps, read_json
from examples.integration.surveyjs_service import SurveyJsService
from examples.models import Form


# region sjs:lint-definition.server
async def put_form(request: HttpRequest, form_id: str) -> HttpResponse:
    if not await acan(await request.auser(), "edit-forms"):
        return JsonResponse({"error": "You don't have editor rights: only editors can change forms"}, status=403)
    # Decode the raw body so that empty JSON objects stay objects
    definition = read_json(request)
    surveyjs = SurveyJsService()
    lint = await surveyjs.post("/schema", definition, timeout=10)
    answer = surveyjs.json_of(lint)
    if lint.status_code == 422 and isinstance(answer, dict) and {"errors", "warnings"} <= answer.keys():
        return JsonResponse(answer, status=422)
    # Save when the linter reports a clean result or warnings only
    warnings_only = lint.status_code == 200 and isinstance(answer, dict) and list(answer) == ["warnings"]
    if not warnings_only and (lint.status_code != 200 or answer != {}):
        surveyjs.unexpected("/schema", lint)

    await Form.objects.aupdate_or_create(key=form_id, defaults={"json": dumps(definition)})
    return JsonResponse({"warnings": answer["warnings"]}) if warnings_only else HttpResponse(status=204)
# endregion
