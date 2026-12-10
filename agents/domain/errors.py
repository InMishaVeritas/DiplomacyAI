"""Failures the agent's policy reacts to; raised by the adapters behind the ports."""


class ApiError(Exception):
    """The API refused a call. `body` is its problem+json answer (or the order check, for a 422)."""

    def __init__(self, status: int, body):
        super().__init__(f"{status}: {body}")
        self.status = status
        self.body = body


class LlmUnavailable(RuntimeError):
    """The model could not answer, retries included."""
