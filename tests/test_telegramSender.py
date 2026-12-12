"""Test Bot API request and response handling with a simulated connection."""

import json
import unittest
from datetime import timedelta
from unittest.mock import patch

from telegramAlerts import AlertKind, DeliveryStatus
from telegramSender import send_telegram_alert


class TestTelegramSender(unittest.TestCase):
    """Verify delivery classifications without sending messages."""

    def setUp(self):
        patcher = patch("telegramSender.http.client.HTTPSConnection")
        self.connect = patcher.start()
        self.addCleanup(patcher.stop)
        self.connection = self.connect.return_value
        self.response = self.connection.getresponse.return_value.__enter__.return_value

    def send(self, environment="development", kind=AlertKind.RECOVERY):
        """Send a sample recovery alert through the mocked transport."""
        return send_telegram_alert(
            "east", kind, environment=environment,
            bot_token="123:dummy", chat_id=-123
        )

    def test_success_posts_json_to_telegram(self):
        self.response.status = 200
        self.response.read.return_value = b'{"ok":true,"result":{"message_id":1}}'
        result = self.send()
        self.assertEqual(result.status, DeliveryStatus.CONFIRMED)
        self.connect.assert_called_once_with("api.telegram.org", timeout=5)
        request = self.connection.request.call_args
        self.assertEqual(request.args, ("POST", "/bot123:dummy/sendMessage"))
        self.assertEqual(json.loads(request.kwargs["body"]), {
            "chat_id": -123, "text": "[DEVELOPMENT] Camera recovered: east"
        })
        self.connection.close.assert_called_once()

    def test_environment_specific_alert_labels(self):
        self.response.status = 200
        self.response.read.return_value = (
            b'{"ok":true,"result":{"message_id":1}}'
        )

        cases = (
            ("development", AlertKind.FAILURE,
             "[DEVELOPMENT] Camera cycle failed: east"),
            ("development", AlertKind.RECOVERY,
             "[DEVELOPMENT] Camera recovered: east"),
            ("production", AlertKind.FAILURE,
             "[PRODUCTION] Camera cycle failed: east"),
            ("production", AlertKind.RECOVERY,
             "[PRODUCTION] Camera recovered: east"),
        )

        for environment, kind, expected in cases:
            with self.subTest(environment=environment, kind=kind):
                result = self.send(environment, kind)
                self.assertEqual(
                    result.status, DeliveryStatus.CONFIRMED
                )
                body = json.loads(
                    self.connection.request.call_args.kwargs["body"]
                )
                self.assertEqual(body["text"], expected)
                self.assertEqual(body["chat_id"], -123)

        self.assertEqual(self.connection.request.call_count, 4)
        self.assertEqual(self.connection.close.call_count, 4)

    def test_invalid_environment_prevents_network_access(self):
        for environment in (None, "", "staging", "PRODUCTION", True):
            with self.subTest(environment=environment):
                with self.assertRaisesRegex(
                    ValueError, "^Invalid Telegram environment$"
                ):
                    self.send(environment)

        self.connect.assert_not_called()
        self.connection.request.assert_not_called()

    def test_rate_limit_honors_retry_after(self):
        self.response.status = 429
        self.response.read.return_value = b'{"ok":false,"parameters":{"retry_after":120}}'
        result = self.send()
        self.assertEqual(result.status, DeliveryStatus.RETRYABLE)
        self.assertEqual(result.retry_after, timedelta(seconds=120))

    def test_connection_failure_is_retryable_before_request(self):
        self.connection.connect.side_effect = OSError
        self.assertEqual(self.send().status, DeliveryStatus.RETRYABLE)
        self.connection.request.assert_not_called()

    def test_request_failure_is_uncertain(self):
        self.connection.getresponse.side_effect = TimeoutError
        self.assertEqual(self.send().status, DeliveryStatus.UNCERTAIN)

    def test_http_rejection_is_terminal(self):
        self.response.status = 403
        self.response.read.return_value = b'{"ok":false,"description":"Forbidden"}'
        self.assertEqual(self.send().status, DeliveryStatus.REJECTED)

    def test_unconfirmed_http_responses_are_uncertain(self):
        for status, body in ((200, b"bad JSON"), (200, b'{"ok":true}'),
                             (302, b""), (408, b""), (503, b"")):
            with self.subTest(status=status, body=body):
                self.response.status = status
                self.response.read.return_value = body
                self.assertEqual(self.send().status, DeliveryStatus.UNCERTAIN)
