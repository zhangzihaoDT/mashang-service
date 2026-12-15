"""Validation shared by read-only order requests and their CLI adapters."""
import re
from datetime import date


class QueryError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def calendar_date(value: str) -> date:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise QueryError("INVALID_DATE", f"Invalid calendar date: {value!r}")


def validate_request(request: dict, required: set[str], optional: set[str]) -> None:
    if not isinstance(request, dict):
        raise QueryError("INVALID_REQUEST", "Request must be a JSON object")
    unknown = request.keys() - required - optional
    missing = required - request.keys()
    if unknown or missing:
        raise QueryError("INVALID_REQUEST", f"Unknown fields: {sorted(unknown)}; missing fields: {sorted(missing)}")
    if any(not isinstance(value, str) or not value.strip() for value in request.values()):
        raise QueryError("INVALID_REQUEST", "Request values must be non-empty strings")
