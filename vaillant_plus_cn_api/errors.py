"""Define package errors."""
from __future__ import annotations

from typing import Any


class VaillantError(Exception):
    """Define a base error."""

    pass


class RequestError(VaillantError):
    """Define an error related to invalid requests."""

    def __init__(
        self,
        *args: Any,
        status: int | None = None,
        retry_after: float | str | None = None,
    ) -> None:
        super().__init__(*args)
        self.status: int | None = status
        self.retry_after: float | str | None = retry_after

class InvalidTokenError(VaillantError):
    """Define an error related to login issues.
       This error is only used internally.
    """
    pass

class InvalidCredentialsError(VaillantError):
    """Define an error related to wrong username and password combination.
    """
    pass

class InvalidAuthError(VaillantError):
    """Define an error related to login issues. 
       Usually means token expired.
       Should try to re-login to retrieve a new token.
    """
    pass

class WebsocketServerClosedConnectionError(VaillantError):
    """Define an error when websocket server closed the connection."""
    pass

class WebsocketError(VaillantError):
    """Define an error related to generic websocket errors."""

    pass
