import logging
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
        self.request_id = uuid4().hex
        return super().dispatch(request, *args, **kwargs)

    def handle_exception(self, exc):
        return journey_error(exc, self.request_id)

    def post(self, request):
        serializer = JourneyRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = build_journey_service().plan(**serializer.validated_data)
        logger.info(
            "Journey planned request_id=%s elapsed_ms=%s external_calls=%s cache_hits=%s stations=%s",
            self.request_id, result.elapsed_ms, result.external_calls, result.cache_hits, len(result.matches),
        )
        return Response(journey_response(result, self.request_id))
