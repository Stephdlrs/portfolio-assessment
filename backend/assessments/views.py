import json
from http.client import HTTPException
from uuid import UUID

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from .forms import IntakeForm
from .models import Assessment
from .note_review import review_note
from .portfolio import recommend_portfolio
from .scoring import assess


@require_POST
@never_cache
def create_assessment(request):
    if request.content_type != "application/json":
        return JsonResponse({"message": "Send the questionnaire as JSON."}, status=415)

    try:
        body = json.loads(request.body)
    except RequestDataTooBig:
        return JsonResponse({"message": "The submission is too long. Shorten your additional notes and try again."}, status=413)
    except (ValueError, UnicodeError):
        return JsonResponse({"message": "The submission could not be read."}, status=400)

    if not isinstance(body, dict) or not isinstance(body.get("answers"), dict):
        return JsonResponse({"message": "Include your questionnaire answers."}, status=400)

    try:
        submission_id = UUID(body.get("submissionId"))
    except (ValueError, TypeError, AttributeError):
        return JsonResponse({"message": "The submission ID is invalid."}, status=400)

    form = IntakeForm(body["answers"])
    if not form.is_valid():
        return JsonResponse({
            "message": "Check the highlighted answers and try again.",
            "fields": {field: errors[0] for field, errors in form.errors.items()},
        }, status=422)

    answers = form.cleaned_data

    def completed_result():
        result = assess(answers)
        return {**result, "portfolio": recommend_portfolio(result["profile"], answers)}

    assessment, created = Assessment.objects.get_or_create(
        submission_id=submission_id,
        defaults={"answers": answers, "result": completed_result},
    )
    if assessment.answers != answers:
        return JsonResponse({"message": "These answers differ from the original submission."}, status=409)

    return JsonResponse({
        "id": assessment.id,
        "createdAt": assessment.created_at,
        "profile": assessment.result["profile"],
    }, status=201 if created else 200)


@require_GET
@never_cache
def assessment_history(request):
    if not settings.LOCAL_ASSESSMENT_HISTORY:
        return JsonResponse({"message": "Assessment history is unavailable."}, status=404)

    records = Assessment.objects.order_by("-created_at", "-id").values_list("id", "created_at", "result__profile")
    return JsonResponse({"assessments": [
        {"id": assessment_id, "createdAt": created_at, "profile": profile}
        for assessment_id, created_at, profile in records
    ]})


@require_GET
@never_cache
def assessment_result(request, assessment_id):
    assessment = Assessment.objects.filter(pk=assessment_id).values("id", "created_at", "result").first()
    if assessment is None:
        return JsonResponse({"message": "This assessment could not be found."}, status=404)

    return JsonResponse({
        "id": assessment["id"],
        "createdAt": assessment["created_at"],
        "result": assessment["result"],
    })


@require_http_methods(["GET", "POST"])
@never_cache
def assessment_note_review(request):
    enabled = bool(settings.GEMINI_API_KEY)
    if request.method == "GET":
        return JsonResponse({"enabled": enabled})
    if not enabled:
        return JsonResponse({"suggestions": []})
    if request.content_type != "application/json":
        return JsonResponse({"message": "Send the questionnaire as JSON."}, status=415)
    try:
        body = json.loads(request.body)
    except RequestDataTooBig:
        return JsonResponse({"message": "The note review request is too long."}, status=413)
    except (ValueError, UnicodeError):
        body = None
    answers = body.get("answers") if isinstance(body, dict) else None
    if not isinstance(answers, dict):
        return JsonResponse({"message": "Include your questionnaire answers."}, status=400)
    form = IntakeForm(answers)
    if not form.is_valid():
        return JsonResponse({"message": "The questionnaire has invalid answers."}, status=422)
    note = form.cleaned_data["additionalCircumstances"]
    if not note.strip():
        return JsonResponse({"suggestions": []})
    if len(note) > 4000:
        return JsonResponse({"message": "The note is too long to check."}, status=413)
    try:
        suggestions = review_note(note, form.cleaned_data)
    except (OSError, HTTPException, ValueError, IndexError, KeyError, TypeError):
        return JsonResponse({"message": "The note check is temporarily unavailable."}, status=503)
    return JsonResponse({"suggestions": suggestions})
