"""Store Files Separately: POST /api/files stores uploads, GET /api/files/<id> serves them after an access check.

Creator's uploads (creator-uploads) post to the same endpoint.
"""

import uuid

from django.http import FileResponse, HttpRequest, JsonResponse

from examples.auth import can_read_file
from examples.db import uploads
from examples.integration.file_type import detect_type
from examples.models import File

TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif", "application/pdf"}
MAX_BYTES = 5 * 1024 * 1024


# region sjs:store-files.server
def upload(request: HttpRequest) -> JsonResponse:
    files = request.FILES.getlist("files[]")
    if not files:
        return JsonResponse({"error": 'Upload one or more files in a field named "files[]"'}, status=422)
    types = [detect_type(file.read(4096)) for file in files]
    for file, type in zip(files, types):
        if file.size > MAX_BYTES:
            return JsonResponse({"error": "Each file must be 5 MB or less"}, status=422)
        if type not in TYPES:
            return JsonResponse({"error": f"{file.name} is not a PNG, JPEG, WebP, GIF or PDF file"}, status=422)

    storage, ids = uploads(request), []
    for file, type in zip(files, types):
        # Use a generated storage key and keep the original filename as metadata
        id = str(uuid.uuid4())
        storage.save(id, file)
        File.objects.create(id=id, name=file.name, type=type)
        ids.append(id)
    # Return IDs in upload order so that each ID can be matched to its file
    return JsonResponse(ids, safe=False)
# endregion


# region sjs:store-files.download
def download(request: HttpRequest, file_id: str) -> FileResponse | JsonResponse:
    file = File.objects.filter(id=file_id).first()
    # Use the same status for missing and inaccessible files to conceal their existence
    if file is None or not can_read_file(request.user, file):
        return JsonResponse({"error": "Not found"}, status=404)

    # Sandbox the response to block scripts in uploaded documents
    return FileResponse(uploads(request).open(file.id), content_type=file.type,
                        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"})
# endregion
