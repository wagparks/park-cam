"""Exercise Telegram alert transitions without network access."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from telegramAlerts import (
    AlertKind,
    CameraAlertState,
    DeliveryResult,
    DeliveryStatus,
    deliver_alert,
    observe_camera,
)


class TestTelegramAlerts(unittest.TestCase):
    """Verify incident transitions and durable delivery decisions."""

    def setUp(self):
        self.now = datetime(2026, 12, 9, tzinfo=timezone.utc)
        self.empty = CameraAlertState()
        self.failure = observe_camera(self.empty, consecutive_failures=2)
        self.persist = Mock()
        self.send = Mock(return_value=DeliveryResult(DeliveryStatus.CONFIRMED))

    def deliver(self, state, **options):
        """Use simulated persistence and transport by default."""
        arguments = dict(
            enabled=True, now=self.now, persist=self.persist, send=self.send
        )
        arguments.update(options)
        return deliver_alert(state, **arguments)

    def test_threshold_and_camera_independence(self):
        east = observe_camera(self.empty, consecutive_failures=3, threshold=3)
        north = observe_camera(self.empty, consecutive_failures=1)
        self.assertEqual(east, self.failure)
        self.assertEqual(north, self.empty)
        self.assertEqual(observe_camera(east, consecutive_failures=5), east)

    def test_disabled_by_default(self):
        state = deliver_alert(
            self.failure, now=self.now, persist=self.persist, send=self.send
        )
        self.assertEqual(state, self.failure)
        self.persist.assert_not_called()
        self.send.assert_not_called()

    def test_recovery_follows_confirmed_failure_once(self):
        failure = self.deliver(self.failure)
        recovery = observe_camera(failure, consecutive_failures=0)
        self.assertEqual(recovery.kind, AlertKind.RECOVERY)
        self.assertEqual(observe_camera(recovery, consecutive_failures=0), recovery)
        delivered = self.deliver(recovery)
        self.assertEqual(self.deliver(delivered), delivered)
        self.assertEqual([call.args[0] for call in self.send.call_args_list],
                         [AlertKind.FAILURE, AlertKind.RECOVERY])

    def test_pending_failure_is_cancelled_on_recovery(self):
        self.assertEqual(
            observe_camera(self.failure, consecutive_failures=0), self.empty
        )

    def test_retry_respects_delay_and_attempt_limit(self):
        delay = timedelta(minutes=5)
        self.send.return_value = DeliveryResult(DeliveryStatus.RETRYABLE, delay)
        first = self.deliver(self.failure, max_attempts=2)
        self.assertEqual(self.deliver(first, max_attempts=2), first)
        second = self.deliver(first, now=self.now + delay, max_attempts=2)
        self.assertEqual(second.attempts, 2)
        self.assertEqual(
            self.deliver(second, now=self.now + 2 * delay, max_attempts=2), second
        )
        self.assertEqual(self.send.call_count, 2)

    def test_retry_delay_starts_after_send_finishes(self):
        delay = timedelta(minutes=2)
        finished = self.now + timedelta(seconds=4)
        self.send.return_value = DeliveryResult(DeliveryStatus.RETRYABLE, delay)
        state = self.deliver(self.failure, completed_at=lambda: finished)
        self.assertEqual(state.retry_at, finished + delay)

    def test_transport_exception_leaves_uncertain_state_without_retry(self):
        self.send.side_effect = TimeoutError
        state = self.deliver(self.failure)
        self.assertEqual(state.status, DeliveryStatus.UNCERTAIN)
        self.persist.assert_called_once_with(state)
        self.assertEqual(self.deliver(state), state)
        self.assertEqual(observe_camera(state, consecutive_failures=0), self.empty)
        self.send.assert_called_once_with(AlertKind.FAILURE)

    def test_interruption_leaves_durable_uncertain_attempt(self):
        self.send.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.deliver(self.failure)
        durable_state = self.persist.call_args.args[0]
        self.assertEqual(durable_state.status, DeliveryStatus.UNCERTAIN)
        self.assertEqual(self.deliver(durable_state), durable_state)
        self.send.assert_called_once_with(AlertKind.FAILURE)

    def test_failed_persistence_prevents_send(self):
        self.persist.side_effect = OSError
        with self.assertRaises(OSError):
            self.deliver(self.failure)
        self.send.assert_not_called()

    def test_rejected_alert_is_terminal(self):
        self.send.return_value = DeliveryResult(DeliveryStatus.REJECTED)
        state = self.deliver(self.failure)
        self.assertEqual(self.deliver(state), state)
        self.send.assert_called_once_with(AlertKind.FAILURE)
