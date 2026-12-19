"""Correlate Flask requests with private Jena calls, independently of HTTP credentials."""

from contextvars import ContextVar
import logging
import os
import re
from time import monotonic
from uuid import uuid4

from flask import Flask, request
from flask.logging import default_handler, has_level_handler

try:
    from oldaplib.src.jena_diagnostics import enabled, request_id
except ModuleNotFoundError as error:
    # oldaplib 1.2.15 still supports Flask-side diagnostics without forwarding IDs.
    if error.name != "oldaplib.src.jena_diagnostics":
        raise
    request_id = ContextVar("oldap_api_request_id", default=None)

    def enabled() -> bool:
        """Preserve the same opt-in switch with the previous library."""
        return os.getenv("OLDAP_JENA_DIAGNOSTICS") == "1"


_STATE = "oldap.jena_diagnostics"
_logger = logging.getLogger(__name__)


def register_jena_diagnostics(app: Flask) -> None:
    """Register once on the public API or the standalone identity application.

    Only the internal identity callback propagates a well-formed upstream ID.
    Never use this ID for authentication, authorization or idempotency.
    """
    # Gunicorn's standalone callback worker may have no INFO handler. Keep
    # verbose diagnostics confined to this logger, including its fallback.
    _logger.setLevel(logging.INFO if enabled() else logging.WARNING)
    if not has_level_handler(_logger):
        _logger.addHandler(default_handler)
        _logger.propagate = False

    @app.before_request
    def bind_request():
        if os.getenv("OLDAP_BACKEND") != "jena":
            return
        identity = request.blueprint == "jena_identity"
        supplied = request.headers.get("X-Request-ID", "") if identity else ""
        identifier = supplied if re.fullmatch("[a-f0-9]{32}", supplied) else uuid4().hex
        request.environ[_STATE] = (identifier, request_id.set(identifier), monotonic())

    @app.after_request
    def record_response(response):
        state = request.environ.get(_STATE)
        if state is None:
            return response
        identifier, _, started = state
        response.headers.setdefault("X-Request-ID", identifier)
        failed = response.status_code >= 500
        if failed or enabled():
            # Only static route templates are safe. Paths can contain account IDs.
            _logger.log(
                logging.WARNING if failed else logging.INFO,
                "jena_http request_id=%s service=%s route=%s status=%d elapsed_ms=%.3f",
                identifier,
                "identity" if request.blueprint == "jena_identity" else "api",
                request.url_rule.rule if request.url_rule else "unmatched",
                response.status_code,
                (monotonic() - started) * 1000,
            )
        return response

    @app.teardown_request
    def release_request(_error):
        # Teardown also runs for exceptions propagated without a response.
        state = request.environ.pop(_STATE, None)
        if state is not None:
            request_id.reset(state[1])
