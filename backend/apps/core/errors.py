"""Consistent error envelope: {"error": {"code", "message", "details"}}."""

from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler as drf_exception_handler


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    data = response.data
    details = None
    if isinstance(exc, ValidationError):
        code, message, details = "validation_error", "Validation failed.", data
    else:
        code = getattr(exc, "default_code", "error")
        message = data.get("detail", "Error") if isinstance(data, dict) else str(data)
        if isinstance(data, dict) and "code" in data:
            code = data["code"]
    response.data = {"error": {"code": code, "message": str(message), "details": details}}
    return response
