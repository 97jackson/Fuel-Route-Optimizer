import logging

from rest_framework import exceptions
from rest_framework.response import Response

from fuel_planner.api.serializers import miles
from fuel_planner.domain.optimizer import CoverageError
from fuel_planner.providers.contracts import ProviderError
from fuel_planner.services.journey_planning import CatalogUnavailable
from fuel_planner.spatial.detour_estimator import DetourValidationError


logger = logging.getLogger(__name__)
PROVIDER_STATUSES = {
    "INVALID_LOCATION": 400, "UNSUPPORTED_REGION": 422, "ROUTE_NOT_FOUND": 422,
    "INVALID_PROVIDER_RESPONSE": 502, "PROVIDER_UNAVAILABLE": 503, "PROVIDER_RATE_LIMITED": 503,
    "EXTERNAL_CALL_BUDGET_EXCEEDED": 503, "PROVIDER_TIMEOUT": 504,
}


def _response(request_id, code, message, status, details=None):
    error = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return Response({"error": error, "request_id": request_id}, status=status)


def _gap_details(gap):
    return {
        "from_position_miles": miles(gap.from_position_m),
        "to_position_miles": miles(gap.to_position_m),
        "available_range_miles": miles(gap.available_range_m),
    }


def journey_error(error, request_id):
    if isinstance(error, ProviderError) and error.code in PROVIDER_STATUSES:
        return _response(request_id, error.code, str(error), PROVIDER_STATUSES[error.code])
    if isinstance(error, DetourValidationError):
        return _response(
            request_id, "FUEL_PLAN_VALIDATION_FAILED",
            "The selected stops exceed the available fuel after estimated detours. Other stops may be feasible.",
            422, _gap_details(error.gap),
        )
    if isinstance(error, CoverageError):
        details = _gap_details(error)
        details.update(candidate_count=error.candidate_count, catalog_count=error.catalog_count)
        return _response(request_id, "INSUFFICIENT_FUEL_STATION_COVERAGE", str(error), 422, details)
    if isinstance(error, CatalogUnavailable):
        return _response(request_id, "STATION_CATALOG_NOT_READY", str(error), 503)
    if isinstance(error, (exceptions.ValidationError, exceptions.ParseError)):
        return _response(request_id, "VALIDATION_ERROR", "Provide a JSON start and destination.", 400)
    if isinstance(error, exceptions.APIException) and error.status_code < 500:
        return _response(request_id, "REQUEST_ERROR", str(error.detail), error.status_code)
    logger.error("Journey request failed request_id=%s error_type=%s", request_id, type(error).__name__)
    return _response(request_id, "INTERNAL_ERROR", "The journey could not be planned.", 500)
