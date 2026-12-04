from django.http import JsonResponse
from django.urls import path

from assessments.views import assessment_note_review, assessment_history, assessment_result, create_assessment


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("api/assessments/note-review/", assessment_note_review),
    path("api/health/", health),
    path("api/assessments/", create_assessment),
    path("api/assessments/history/", assessment_history),
    path("api/assessments/<uuid:assessment_id>/", assessment_result),
]
