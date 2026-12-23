"""The thin client's startup check against the server it is configured to use."""

import asyncio
import logging
from enum import Enum, auto

import httpx

from chronicler import __version__
from chronicler.core.models import ServerInfo
from chronicler.core.services import SystemService

logger = logging.getLogger(__name__)


HANDSHAKE_TIMEOUT = 60
"""Seconds. Generous, since a server's first answer imports its optional components."""


class Refusal(Enum):
    """Why a connection cannot be used, for a message in the user's language."""

    UNREACHABLE = auto()
    KEY = auto()
    VERSION = auto()


class HandshakeError(RuntimeError):
    """A thin client could not establish a usable connection to its server."""

    def __init__(self, message: str, reason: Refusal | None = None, server_version: str = ""):
        super().__init__(message)
        self.reason = reason
        self.server_version = server_version


async def perform_handshake(system: SystemService) -> ServerInfo:
    """
    Proves the server answers and runs exactly this client's version, and returns what it
    reported. Exact equality, because the generated RPC surface has no version of its own.
    """
    try:
        async with asyncio.timeout(HANDSHAKE_TIMEOUT):
            info: ServerInfo = await system.get_server_info()
    except TimeoutError as error:
        raise HandshakeError(
            f"The Chronicler server did not answer within {HANDSHAKE_TIMEOUT} seconds",
            Refusal.UNREACHABLE,
        ) from error
    except Exception as error:
        wrong_key = isinstance(error, httpx.HTTPStatusError) and error.response.status_code in (
            401,
            403,
        )
        raise HandshakeError(
            f"Could not reach the Chronicler server: {error}",
            Refusal.KEY if wrong_key else Refusal.UNREACHABLE,
        ) from error

    if info.version.strip() != __version__.strip():
        raise HandshakeError(
            f"Chronicler server version {info.version} does not match this client "
            f"({__version__}). Upgrade whichever is older so both run the same version.",
            Refusal.VERSION,
            info.version.strip(),
        )

    count = "unknown" if info.chronicle_count is None else info.chronicle_count
    logger.info(
        f"Connected to Chronicler server (version {info.version}, chronicles: {count}, "
        f"capabilities: {', '.join(info.capabilities) or 'none reported'})"
    )
    return info
