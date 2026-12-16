"""Python client for the Apidly API. Standard library only."""

from ._version import DEFAULT_BASE_URL, __version__
from .async_client import AsyncClient
from .client import (
    Client,
    StreamTransport,
    Transport,
    shown_price,
    urllib_stream_transport,
    urllib_transport,
)
from .errors import (
    ApidlyConnectionError,
    ApidlyError,
    ApiError,
    AuthenticationError,
    ConflictError,
    LIMIT_DOCS_URL,
    LIMIT_ERROR_CODES,
    InsufficientBalanceError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ServerError,
    ValidationError,
    is_limit_error,
)
from .functions import Function, FunctionError, RemoteCall, context, deploy, function
from .operations import OPERATIONS
from .webhook import verify_standard_webhook, verify_webhook, verify_webhook_request

__all__ = [
    "DEFAULT_BASE_URL",
    "OPERATIONS",
    "LIMIT_DOCS_URL",
    "LIMIT_ERROR_CODES",
    "ApiError",
    "AsyncClient",
    "ApidlyConnectionError",
    "ApidlyError",
    "AuthenticationError",
    "Client",
    "ConflictError",
    "Function",
    "FunctionError",
    "InsufficientBalanceError",
    "NotFoundError",
    "PermissionDeniedError",
    "is_limit_error",
    "RateLimitError",
    "RemoteCall",
    "ServerError",
    "StreamTransport",
    "Transport",
    "ValidationError",
    "__version__",
    "context",
    "deploy",
    "function",
    "shown_price",
    "urllib_stream_transport",
    "urllib_transport",
    "verify_standard_webhook",
    "verify_webhook",
    "verify_webhook_request",
]
