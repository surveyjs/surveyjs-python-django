"""Resume Progress: GET, PUT and DELETE /api/progress/<form_id>, a draft per user and form."""

from django.http import HttpRequest, HttpResponse, JsonResponse

from examples.integration.stored_json import dumps, read_json
from examples.models import Progress


# region sjs:resume-progress.server
# Return JSON null when the user has no saved progress for this form
def load_progress(request: HttpRequest, form_id: str) -> HttpResponse:
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in to load progress"}, status=401)
    draft = Progress.objects.filter(key=f"{request.user.pk}:{form_id}").values_list("json", flat=True).first()
    return HttpResponse(draft or "null", content_type="application/json")


# Keep a separate draft for each user and form
def save_progress(request: HttpRequest, form_id: str) -> HttpResponse:
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in to save progress"}, status=401)
    # Decode the raw body so that empty JSON objects stay objects
    Progress.objects.update_or_create(key=f"{request.user.pk}:{form_id}", defaults={"json": dumps(read_json(request))})
    return HttpResponse(status=204)
# endregion


# region sjs:resume-progress.delete
def delete_progress(request: HttpRequest, form_id: str) -> HttpResponse:
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in to clear progress"}, status=401)
    Progress.objects.filter(key=f"{request.user.pk}:{form_id}").delete()
    return HttpResponse(status=204)
# endregion
