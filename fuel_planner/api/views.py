import logging
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from fuel_planner.api.errors import journey_error
from fuel_planner.api.serializers import JourneyRequestSerializer, journey_response
from fuel_planner.dependencies import build_journey_service


logger = logging.getLogger(__name__)


class OptimizeJourneyView(APIView):
    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]
    authentication_classes = []

    def dispatch(self, request, *args, **kwargs):
        started = perf_counter()
        self.request_id = uuid4().hex
        self.journey = None
        response = super().dispatch(request, *args, **kwargs)
        response.add_post_render_callback(lambda rendered: self.log_response(rendered, started))
        return response

    def handle_exception(self, exc):
        return journey_error(exc, self.request_id)

    def post(self, request):
        serializer = JourneyRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = build_journey_service().plan(**serializer.validated_data)
        response = Response(journey_response(result, self.request_id))
        self.journey = result
        return response

    def log_response(self, response, started):
        response_ms = (perf_counter() - started) * 1000
        timestamp = datetime.now(UTC).isoformat(sep=" ", timespec="milliseconds").removesuffix("+00:00")
        status = response.status_code
        fields = [("Request ID", self.request_id)]
        result = self.journey
        if result is None:
            level = logging.ERROR if status >= 500 else logging.WARNING
            outcome = "failed"
            error = response.data["error"]
            fields.append(("Reason", f"{error['message']} ({error['code']})"))
            details = error.get("details", {})
            if details.get("catalog_count") is not None:
                fields.append(("Catalog", f"{details['catalog_count']} verified stations"))
        else:
            level = logging.INFO
            outcome = "planned"
            route = result.route
            catalog = "Skipped (no refuelling needed)"
            if result.accepted_stations is not None:
                catalog = f"{result.accepted_stations} verified stations (version {result.dataset_version})"
            fields.extend([
                ("Route", f"{result.origin.label} → {result.destination.label}"),
                ("Distance", f"{response.data['route']['distance_miles']} miles"),
                ("Fuel stops", len(result.estimated_plan.stops)),
                ("Catalog", catalog),
                ("Provider", f"{route.provider if route else 'No driving route'} "
                             f"({result.external_calls} calls, {result.cache_hits} cache hits)"),
                ("Region check", route.region_validation if route else "Not applicable"),
                ("Planning time", f"{result.elapsed_ms:.3f} ms"),
            ])
        fields.append(("Response time", f"{response_ms:.3f} ms"))
        details = "\n".join(f"    {label:<16}{' '.join(str(value).split())}" for label, value in fields)
        logger.log(level, "[%s UTC] %s  Journey %s (HTTP %d)\n%s\n",
                   timestamp, logging.getLevelName(level), outcome, status, details)
