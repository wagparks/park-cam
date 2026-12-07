import logging
import time

from datetime import datetime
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


BASE_DIRECTORY = Path(__file__).resolve().parent

logger = logging.getLogger("parkCam.main")


def main():
    """Validate configuration and execute one webcam cycle."""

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

            processWebcam(config)

        finally:

            logger.info(
                "Execution finished in %.2f seconds",
                time.monotonic() - startTime
            )


def processWebcam(config):
    """Execute one camera cycle while holding the application lock."""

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

        saveCameraState(
            state,
            statePath
        )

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

    saveCameraState(
        state,
        statePath
    )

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
