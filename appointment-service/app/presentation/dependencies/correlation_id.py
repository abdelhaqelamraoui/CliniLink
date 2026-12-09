from uuid import uuid4

from app.infrastructure.observability.correlation_context import (
    correlation_id_context,
)


def get_correlation_id() -> str:
    """Return the current request correlation ID or generate a fallback."""

    return correlation_id_context.get() or str(uuid4())