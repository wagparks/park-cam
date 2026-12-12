"""Send environment-specific camera alerts using the Telegram Bot API."""

import http.client
import json
import ssl
from contextlib import closing
from datetime import timedelta

from telegramAlerts import AlertKind, DeliveryResult, DeliveryStatus


def _classify_response(status, body):
    """Use Bot API confirmation and classify ambiguous responses conservatively."""
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeError):
        payload = {}

    if not isinstance(payload, dict):
        payload = {}

    if status == 200 and payload.get("ok") is True:
        message = payload.get("result")
        if isinstance(message, dict) and type(message.get("message_id")) is int:
            return DeliveryResult(DeliveryStatus.CONFIRMED)

    if status == 429:
        parameters = payload.get("parameters")
        retry_after = parameters.get("retry_after") if isinstance(parameters, dict) else None
        if type(retry_after) is not int or retry_after < 0:
            retry_after = 60
        try:
            return DeliveryResult(
                DeliveryStatus.RETRYABLE, timedelta(seconds=retry_after)
            )
        except OverflowError:
            return DeliveryResult(DeliveryStatus.UNCERTAIN)

    if 400 <= status < 500 and status != 408:
        return DeliveryResult(DeliveryStatus.REJECTED)

    return DeliveryResult(DeliveryStatus.UNCERTAIN)


def send_telegram_alert(camera_name, kind, *, environment, bot_token, chat_id):
    """Make one HTTPS request without exposing credentials in logs or results.

    A connection failure before sending can be retried. Once the request
    starts, a transport failure may mean Telegram delivered the message.
    """
    if environment not in ("development", "production"):
        raise ValueError("Invalid Telegram environment")

    label = "Camera cycle failed" if kind is AlertKind.FAILURE else "Camera recovered"
    body = json.dumps({
        "chat_id": chat_id,
        "text": f"[{environment.upper()}] {label}: {camera_name}",
    }).encode("utf-8")

    connection = http.client.HTTPSConnection("api.telegram.org", timeout=5)
    with closing(connection):
        try:
            connection.connect()
        except ssl.SSLCertVerificationError:
            return DeliveryResult(DeliveryStatus.REJECTED)
        except OSError:
            return DeliveryResult(DeliveryStatus.RETRYABLE, timedelta(seconds=30))

        try:
            connection.request(
                "POST",
                f"/bot{bot_token}/sendMessage",
                body=body,
                headers={"Content-Type": "application/json"},
            )
            with connection.getresponse() as response:
                return _classify_response(response.status, response.read(65536))
        except (OSError, http.client.HTTPException):
            return DeliveryResult(DeliveryStatus.UNCERTAIN)
