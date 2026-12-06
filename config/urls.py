from django.http import JsonResponse
from django.urls import path
from django.views.decorators.http import require_safe

from fuel_planner.api.views import OptimizeJourneyView


@require_safe
def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("health/", health, name="health"),
    path("api/v1/journeys/optimize/", OptimizeJourneyView.as_view(), name="optimize-journey"),
]
