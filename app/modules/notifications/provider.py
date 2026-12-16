"""Notification provider port and the local stand-in used until a real gateway exists."""

import logging
import os
from abc import ABC, abstractmethod

logger = logging.getLogger("paylink.notifications")


class ProviderUnavailableError(Exception):
    pass


class NotificationProvider(ABC):
    @abstractmethod
    def send(self, channel: str, recipient: str, message: str) -> None:
        """Deliver one message or raise ProviderUnavailableError."""


class LoggingProvider(NotificationProvider):
    """Writes messages to the log. Set NOTIFICATION_DOWN_CHANNELS=SMS to simulate an outage."""

    def send(self, channel: str, recipient: str, message: str) -> None:
        down = os.getenv("NOTIFICATION_DOWN_CHANNELS", "").upper().split(",")
        if channel in down:
            raise ProviderUnavailableError(f"{channel} provider is down")
        logger.info("%s to ***%s: %s", channel, recipient[-4:], message)
