"""Orchestrate one execution of the park webcam application.

Validate application configuration and acquire the application
lock before performing the webcam execution cycle.

Load camera configuration, recover persistent camera state,
and select the next enabled camera using the last attempted
camera as the rotation reference.

Persist the selected camera's attempt before contacting
external equipment or services.

Capture a camera snapshot, retrieve available weather
observations, process the image, and publish the required
JPEG objects when AWS publication is enabled.

Record successful execution, failure, or partial publication
failure in persistent camera state.

Weather unavailability alone does not prevent image
processing or publication.

When AWS publication is disabled, successful image
processing can still constitute a successful camera cycle
without advancing AWS publication success information.

Interrupted attempts are recovered during a subsequent
execution rather than requiring an in-process interruption
handler.

Each invocation performs at most one camera cycle.
The external scheduler determines execution frequency.

The application lock coordinates cooperating executions
using the same lock file. It does not coordinate separate
development and production locks or independently prevent
concurrent access to physical camera equipment.

When executed as a script, an unhandled Exception produces
an error diagnostic and exit status one.

The application does not implement a local web server or a
scheduling loop. Telegram alerts are optional in development.
"""

import logging
import time

from datetime import datetime, timezone
from functools import partial
from pathlib import Path

from applicationConfig import (
    loadValidatedApplicationConfig
)

from cameraManager import (
    CURRENT_IMAGE_OBJECT,
    loadCameraConfigurations,
    selectNextCamera
)

from cameraState import (
    getStatePaths,
    loadAndRecoverCameraState,
    saveCameraState,
    recordCameraAttempt,
    recordCameraSuccess,
    recordCameraFailure
)

from getSnapshot import captureCameraImage

from getWeather import (
    getWeather,
    cleanupOrphanedWeatherCacheFiles
)

from imageProcessor import processCameraImage

from publishToAws import (
    AwsPublishingError,
    publishImageToAws
)

from parkLogging import setupLogging
from parkLock import applicationLock
from telegramAlerts import (
    CameraAlertState,
    DeliveryStatus,
    deliver_alert,
    observe_camera,
)

from telegramSender import send_telegram_alert


BASE_DIRECTORY = Path(__file__).resolve().parent

logger = logging.getLogger("parkCam.main")


def main():
    """Validate configuration and execute one locked webcam cycle.

    Load and validate the private application configuration
    before acquiring the configured application lock.

    If another execution holds the lock, log the skipped
    execution and return normally without performing a camera
    cycle.

    Initialize application logging after acquiring the lock.

    Log the selected environment and AWS configuration identifiers
    without logging authentication credentials.

    Call processWebcam once while holding the application lock.

    Log elapsed execution time in a finally block surrounding
    the webcam cycle.

    Configuration, lock acquisition, logging initialization,
    and webcam execution errors may propagate to the caller.

    The application lock context manages lock release during
    normal completion and exception unwinding.

    A skipped execution is not treated as a failed camera
    attempt and does not advance camera rotation.

    Because logging is initialized after lock acquisition,
    a skipped execution is not guaranteed to appear in the
    application log file.

    This function does not implement a scheduling loop or
    independently retry the complete webcam cycle.
    """

    startTime = time.monotonic()

    config = loadValidatedApplicationConfig()

    with applicationLock(config) as acquired:

        if not acquired:
            logger.info(
                "Webcam execution skipped: application lock occupied"
            )
            return

        setupLogging(config)

        logger.info("Starting webcam application")

        logger.info(
            "Environment: %s",
            config["environment"]
        )

        logger.debug(
            "AWS bucket: %s",
            config["aws"]["bucket"]
        )

        logger.debug(
            "AWS profile: %s",
            config["aws"]["profile"]
        )

        try:

            telegramConfig = config.get("telegram", {})
            if telegramConfig.get("enabled", False):
                sender = partial(
                    send_telegram_alert,
                    environment=config["environment"],
                    bot_token=telegramConfig["bot_token"],
                    chat_id=telegramConfig["chat_id"],
                )
                processWebcam(config, telegramSender=sender)
            else:
                processWebcam(config)

        finally:

            logger.info(
                "Execution finished in %.2f seconds",
                time.monotonic() - startTime
            )


def updateTelegramAlerts(config, cameras, state, statePath, sender):
    """Record alert transitions and return a dispatcher for persisted outcomes.

    Use the same state write as the camera outcome to durably queue alerts.
    Dispatch only after that write. The caller holds the application lock.
    A missing sender or disabled configuration bypasses alert processing.
    """
    telegramConfig = config.get("telegram", {})
    if sender is None or not telegramConfig.get("enabled", False):
        return None

    alertStates = {}
    for camera in cameras:
        if not camera["enabled"]:
            continue

        name = camera["name"]
        statistics = state["cameras"][name]
        try:
            previous = CameraAlertState.from_record(statistics.get("telegramAlert"))
            updated = observe_camera(
                previous,
                consecutive_failures=statistics["consecutiveFailures"],
                threshold=telegramConfig.get("failure_threshold", 2),
            )
        except (KeyError, TypeError, ValueError):
            logger.warning("Telegram alert state unavailable for camera %s", name)
            continue

        if updated != previous:
            statistics["telegramAlert"] = updated.to_record()
        alertStates[name] = updated

    def dispatch():
        """Send eligible alerts and contain notification-specific failures."""
        for name, alertState in alertStates.items():
            statistics = state["cameras"][name]

            def persist(updated):
                """Save a delivery transition, restoring memory on write failure."""
                previous = statistics["telegramAlert"]
                statistics["telegramAlert"] = updated.to_record()
                try:
                    saveCameraState(state, statePath)
                except Exception:
                    statistics["telegramAlert"] = previous
                    raise

            try:
                outcome = deliver_alert(
                    alertState,
                    enabled=True,
                    now=datetime.now(timezone.utc),
                    persist=persist,
                    completed_at=lambda: datetime.now(timezone.utc),
                    send=lambda kind: sender(name, kind),
                )
            except Exception:
                logger.warning("Unable to persist Telegram delivery for camera %s", name)
                continue

            if outcome != alertState and outcome.status is DeliveryStatus.UNCERTAIN:
                logger.warning("Telegram delivery uncertain for camera %s", name)
            elif outcome != alertState and outcome.status is DeliveryStatus.REJECTED:
                logger.warning("Telegram rejected the alert for camera %s", name)

    return dispatch


def processWebcam(config, *, telegramSender=None):
    """Execute one camera cycle while holding the application lock.

    Args:
        config: Validated application configuration with normalized
            runtime paths and validated subsystem settings.
        telegramSender: Optional delivery callback for enabled alerts.
            Supplied by main when development alerts are enabled.

    Queue alerts with camera outcomes and dispatch after saving the outcome.
    Notification delivery errors do not change the webcam result.

    Load the private camera configuration relative to the
    application directory.

    Load and recover persistent camera state, synchronize camera
    statistics with configuration, and clean abandoned weather
    cache temporary files.

    Select the next enabled camera using lastAttemptedCamera,
    rather than lastSuccessfulCamera, as the rotation reference.

    Record and persist the selected camera attempt before
    performing camera capture or other external operations.

    If attempt persistence fails, do not proceed with capture.

    Capture the original camera JPEG and obtain the local
    capture timestamp immediately after successful retrieval.

    Retrieve weather observations and process the camera image
    using the validated image processing configuration.

    Weather unavailability is represented by a normal weather
    result and does not itself constitute a failed camera cycle.

    Publish the processed JPEG using the AWS publication module.

    When AWS publication is enabled, require the returned
    confirmed object names to match the camera-specific and
    shared current image objects in the expected order.

    When AWS publication is disabled, successful processing
    constitutes a successful camera cycle without AWS publication.

    If an Exception occurs within the capture, weather,
    processing, or publication block, record the camera failure.

    Classify the failure as partial when confirmed successful
    uploads are reported by the publication result or an
    AwsPublishingError.

    Persist the failure state, log the exception type, and
    propagate the exception.

    Failures before the guarded execution block are not recorded
    by that block's camera failure handler.

    After successful execution, record and persist success
    outside the failure handler. This avoids classifying a
    successful external operation as a camera failure merely
    because subsequent success-state persistence fails.

    State persistence errors propagate to the caller and may
    leave the previous persisted attempt marked in progress.

    A failure while recording or persisting failure state can
    supersede the original execution exception.

    KeyboardInterrupt, SystemExit, and other BaseException
    subclasses outside Exception are not handled by the camera
    failure handler. Persisted in-progress attempts can be
    recovered during a later execution.

    AWS publication and local state persistence are separate
    operations and are not a single atomic transaction.

    The caller must hold the application lock throughout this
    function. It does not acquire the lock independently.

    This function does not implement its own scheduling loop
    or retry the complete camera cycle.
    """

    cameras = loadCameraConfigurations(
        BASE_DIRECTORY / ".webcamData.json"
    )

    statePath, _ = getStatePaths(config)

    state = loadAndRecoverCameraState(
        config,
        cameras
    )

    cleanupOrphanedWeatherCacheFiles(
        config["weather"]
    )

    camera = selectNextCamera(
        cameras,
        state["lastAttemptedCamera"]
    )

    cameraName = camera["name"]

    logger.info(
        "Selected camera: %s",
        cameraName
    )

    # Persist the attempt before performing external operations.
    recordCameraAttempt(
        state,
        cameraName
    )

    saveCameraState(
        state,
        statePath
    )

    uploadedObjects = ()

    try:

        logger.debug(
            "Requesting camera snapshot"
        )

        imageData = captureCameraImage(camera)

        captureTime = datetime.now()

        logger.debug(
            "Requesting weather station data"
        )

        weatherData = getWeather(config)

        logger.info(
            "Weather overlay status: %s",
            weatherData["status"]
        )

        processedImage = processCameraImage(
            imageData,
            camera,
            weatherData,
            captureTime,
            config["image_processing"]
        )

        uploadedObjects = publishImageToAws(
            processedImage,
            camera,
            config
        )

        if config["aws"]["enabled"]:

            expectedObjects = (
                camera["awsUploadImageName"],
                CURRENT_IMAGE_OBJECT
            )

            if uploadedObjects != expectedObjects:

                raise AwsPublishingError(
                    "AWS publication result incomplete",
                    uploadedObjects=uploadedObjects
                )

            awsPublished = True

        else:

            awsPublished = False

    except Exception as error:

        partialFailure = bool(uploadedObjects)

        if isinstance(error, AwsPublishingError):

            partialFailure = bool(
                error.uploadedObjects
            )

        recordCameraFailure(
            state,
            cameraName,
            error,
            partialFailure=partialFailure
        )

        dispatchAlerts = updateTelegramAlerts(
            config, cameras, state, statePath, telegramSender
        )
        saveCameraState(
            state,
            statePath
        )
        if dispatchAlerts is not None:
            dispatchAlerts()

        logger.error(
            "Camera execution failed: %s; error: %s",
            cameraName,
            type(error).__name__
        )

        raise

    # Keep successful state persistence outside the failure handler.
    recordCameraSuccess(
        state,
        cameraName,
        awsPublished=awsPublished
    )

    dispatchAlerts = updateTelegramAlerts(
        config, cameras, state, statePath, telegramSender
    )
    saveCameraState(
        state,
        statePath
    )
    if dispatchAlerts is not None:
        dispatchAlerts()

    logger.info(
        "Camera execution successful: %s; AWS published: %s",
        cameraName,
        awsPublished
    )


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        logger.error(
            "Application execution failed: %s",
            type(error).__name__
        )

        raise SystemExit(1) from None
