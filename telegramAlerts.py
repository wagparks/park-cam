"""Track per-camera Telegram alerts independently of webcam execution."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum
from typing import Callable, Optional


class AlertKind(Enum):
    """Identify the camera outcome reported by an alert."""

    FAILURE = "failure"
    RECOVERY = "recovery"


class DeliveryStatus(Enum):
    """Classify a delivery result by whether another attempt is safe."""

    CONFIRMED = "confirmed"
    RETRYABLE = "retryable"
    REJECTED = "rejected"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class DeliveryResult:
    """Result reported by a sender, with an optional minimum retry delay."""

    status: DeliveryStatus
    retry_after: timedelta = timedelta()


@dataclass(frozen=True)
class CameraAlertState:
    """Store one camera's incident and its most recent alert."""

    incident_open: bool = False
    kind: Optional[AlertKind] = None
    status: Optional[DeliveryStatus] = None
    attempts: int = 0
    retry_at: Optional[datetime] = None



    def to_record(self):
        """Encode alert state using JSON-compatible values."""
        return {
            "incidentOpen": self.incident_open,
            "kind": self.kind.value if self.kind is not None else None,
            "status": self.status.value if self.status is not None else None,
            "attempts": self.attempts,
            "retryAt": self.retry_at.isoformat() if self.retry_at else None,
        }

    @classmethod
    def from_record(cls, record):
        """Decode and validate an optional camera alert record."""
        if record is None:
            return cls()

        incident_open = record["incidentOpen"]
        attempts = record["attempts"]
        kind_value = record["kind"]
        status_value = record["status"]
        retry_value = record["retryAt"]

        if type(incident_open) is not bool or type(attempts) is not int or attempts < 0:
            raise ValueError("Invalid camera alert state")

        kind = AlertKind(kind_value) if kind_value is not None else None
        status = DeliveryStatus(status_value) if status_value is not None else None
        retry_at = datetime.fromisoformat(retry_value) if retry_value is not None else None

        if (
            incident_open != (kind is AlertKind.FAILURE)
            or (kind is None and status is not None)
            or (attempts == 0) != (status is None)
            or (retry_at is not None) != (status is DeliveryStatus.RETRYABLE)
            or (retry_at is not None and retry_at.utcoffset() is None)
        ):
            raise ValueError("Inconsistent camera alert state")

        return cls(incident_open, kind, status, attempts, retry_at)

def observe_camera(
    state: CameraAlertState, *, consecutive_failures: int, threshold: int = 2
) -> CameraAlertState:
    """Apply a recorded camera outcome. A zero failure count denotes success."""
    if threshold < 1:
        raise ValueError("Camera alert threshold must be positive")

    if consecutive_failures == 0 and state.incident_open:
        if state.status is DeliveryStatus.CONFIRMED:
            return CameraAlertState(kind=AlertKind.RECOVERY)
        return CameraAlertState()

    if consecutive_failures >= threshold and not state.incident_open:
        return CameraAlertState(incident_open=True, kind=AlertKind.FAILURE)

    return state


def deliver_alert(
    state: CameraAlertState,
    *,
    enabled: bool = False,
    now: datetime,
    persist: Callable[[CameraAlertState], None],
    send: Callable[[AlertKind], DeliveryResult],
    max_attempts: int = 3,
    completed_at: Optional[Callable[[], datetime]] = None,
) -> CameraAlertState:
    """Attempt one eligible alert and persist before and after calling the sender.

    An interrupted send leaves the durable state uncertain. Only an explicit
    retryable result permits another attempt. The caller owns locking and
    handling persistence errors independently of the webcam outcome.
    """
    if not enabled or state.kind is None:
        return state

    if state.status not in (None, DeliveryStatus.RETRYABLE):
        return state

    if state.attempts >= max_attempts:
        return state

    if state.retry_at is not None and now < state.retry_at:
        return state

    attempted = replace(
        state, status=DeliveryStatus.UNCERTAIN,
        attempts=state.attempts + 1, retry_at=None
    )
    persist(attempted)
    try:
        result = send(state.kind)
    except Exception:
        # The transport may have sent the request before raising.
        return attempted

    retry_at = None
    if result.status is DeliveryStatus.RETRYABLE:
        finished = completed_at() if completed_at is not None else now
        retry_at = finished + result.retry_after

    outcome = replace(attempted, status=result.status, retry_at=retry_at)
    persist(outcome)
    return outcome
