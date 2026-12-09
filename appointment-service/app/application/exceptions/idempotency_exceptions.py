class IdempotencyKeyReusedError(Exception):
    """Raised when an idempotency key is reused for a different request."""
