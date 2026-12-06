
import io
import logging
import time

from pathlib import Path
from contextlib import closing

import boto3

from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    ConnectionClosedError,
    EndpointConnectionError,
    ReadTimeoutError,
    ProxyConnectionError,
    HTTPClientError
)

from PIL import Image

from imageProcessor import (
    validateOutputDimensions,
    ImageConfigurationError
)

from cameraManager import (
    validateCameraObjectName,
    CameraConfigurationError,
    CURRENT_IMAGE_OBJECT
)


logger = logging.getLogger("parkCam.aws")


DEFAULT_AWS_CONFIG = {
    "connect_timeout": 5,
    "read_timeout": 15,
    "max_attempts": 3,
    "retry_delay": 2,
    "max_retry_delay": 10
}


RETRYABLE_NETWORK_ERRORS = (
    ConnectTimeoutError,
    ConnectionClosedError,
    EndpointConnectionError,
    ReadTimeoutError,
    ProxyConnectionError,
    HTTPClientError
)


RETRYABLE_AWS_CODES = {
    "RequestTimeout",
    "RequestTimeoutException",
    "SlowDown",
    "Throttling",
    "ThrottlingException",
    "TooManyRequestsException",
    "RequestLimitExceeded",
    "InternalError",
    "InternalFailure",
    "ServiceUnavailable",
    "OperationAborted"
}


class AwsPublishingError(RuntimeError):

    def __init__(self, message, uploadedObjects=()):
        super().__init__(message)
        self.uploadedObjects = tuple(uploadedObjects)


def getAwsConfiguration(config):

    if not isinstance(config, dict):

        raise AwsPublishingError(
            "Invalid application configuration"
        )

    awsConfig = config.get("aws")

    if not isinstance(awsConfig, dict):

        raise AwsPublishingError(
            "Invalid AWS configuration"
        )

    return awsConfig


def isAwsPublishingEnabled(config):

    awsConfig = getAwsConfiguration(config)

    enabled = awsConfig.get("enabled")

    if type(enabled) is not bool:

        raise AwsPublishingError(
            "Invalid AWS enabled setting"
        )

    return enabled


def validateAwsConfig(config):

    awsConfig = DEFAULT_AWS_CONFIG.copy()
    awsConfig.update(getAwsConfiguration(config))

    environment = config.get("environment")

    if environment not in ("development", "production"):
        raise AwsPublishingError("Invalid environment")

    if environment == "development":

        if awsConfig.get("bucket") != "whitefish-dog-park-cam-dev":
            raise AwsPublishingError(
                "Invalid development AWS bucket"
            )

        if awsConfig.get("profile") != "dogpark-dev":
            raise AwsPublishingError(
                "Invalid development AWS profile"
            )

    for field in ("profile", "region", "bucket"):

        value = awsConfig.get(field)

        if not isinstance(value, str) or not value.strip():
            raise AwsPublishingError(
                f"Invalid AWS configuration field: {field}"
            )

    for field in (
        "connect_timeout",
        "read_timeout",
        "max_attempts",
        "retry_delay",
        "max_retry_delay"
    ):

        value = awsConfig.get(field)

        if type(value) is not int or value <= 0:
            raise AwsPublishingError(
                f"Invalid AWS configuration field: {field}"
            )

    if awsConfig["max_retry_delay"] < awsConfig["retry_delay"]:
        raise AwsPublishingError(
            "Invalid AWS retry delay configuration"
        )

    return awsConfig


def validateJpegData(imageData, expectedSize=None):

    if not isinstance(imageData, bytes):
        raise AwsPublishingError(
            "Image data must be bytes"
        )

    if not imageData:
        raise AwsPublishingError(
            "Image data is empty"
        )

    try:

        with io.BytesIO(imageData) as imageBuffer:

            with closing(Image.open(imageBuffer)) as image:

                if image.format != "JPEG":
                    raise AwsPublishingError(
                        "Image is not a JPEG"
                    )

                if (
                    expectedSize is not None
                    and image.size != expectedSize
                ):
                    raise AwsPublishingError(
                        f"Unexpected JPEG dimensions: "
                        f"{image.width}x{image.height}; "
                        f"expected "
                        f"{expectedSize[0]}x{expectedSize[1]}"
                    )

                image.verify()

        with io.BytesIO(imageData) as imageBuffer:

            with closing(Image.open(imageBuffer)) as image:

                image.load()

        logger.debug(
            "Validated JPEG image: %d bytes",
            len(imageData)
        )

        return imageData

    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError
    ) as error:

        raise AwsPublishingError(
            f"Image validation failed: {type(error).__name__}"
        ) from None


def readImage(imagePath):

    try:

        imageData = Path(imagePath).read_bytes()

    except (OSError, ValueError, TypeError) as error:

        raise AwsPublishingError(
            f"Image file read failed: {type(error).__name__}"
        ) from None

    return validateJpegData(imageData)


def createS3Client(config):

    sdkConfig = Config(
        connect_timeout=config["connect_timeout"],
        read_timeout=config["read_timeout"],
        retries={
            "mode": "standard",
            "total_max_attempts": 1
        }
    )

    try:

        session = boto3.Session(
            profile_name=config["profile"],
            region_name=config["region"]
        )

        return session.client(
            "s3",
            config=sdkConfig
        )

    except (BotoCoreError, ClientError) as error:

        raise AwsPublishingError(
            f"AWS client initialization failed: "
            f"{type(error).__name__}"
        ) from None


def isRetryableError(error):

    if isinstance(error, RETRYABLE_NETWORK_ERRORS):
        return True

    if isinstance(error, ClientError):

        errorCode = error.response.get(
            "Error", {}
        ).get("Code", "")

        httpStatus = error.response.get(
            "ResponseMetadata", {}
        ).get("HTTPStatusCode", 0)

        return (
            errorCode in RETRYABLE_AWS_CODES
            or httpStatus in (408, 429)
            or 500 <= httpStatus <= 599
        )

    return False


def describeError(error):

    if isinstance(error, ClientError):

        errorCode = error.response.get(
            "Error", {}
        ).get("Code", "Unknown")

        httpStatus = error.response.get(
            "ResponseMetadata", {}
        ).get("HTTPStatusCode", "Unknown")

        return f"{errorCode} (HTTP {httpStatus})"

    return type(error).__name__


def uploadImage(client, imageData, objectName, config):

    maxAttempts = config["max_attempts"]
    retryDelay = config["retry_delay"]

    for attempt in range(1, maxAttempts + 1):

        startTime = time.monotonic()

        logger.info(
            "Uploading %s, attempt %d of %d",
            objectName,
            attempt,
            maxAttempts
        )

        try:

            client.put_object(
                Bucket=config["bucket"],
                Key=objectName,
                Body=imageData,
                ContentType="image/jpeg"
            )

            logger.info(
                "Uploaded: %s/%s in %.2f seconds",
                config["bucket"],
                objectName,
                time.monotonic() - startTime
            )

            return

        except (BotoCoreError, ClientError) as error:

            errorDescription = describeError(error)

            logger.warning(
                "Upload attempt %d failed for %s: %s",
                attempt,
                objectName,
                errorDescription
            )

            if not isRetryableError(error):

                logger.error(
                    "Non-retryable AWS error for %s",
                    objectName
                )

                raise AwsPublishingError(
                    f"Upload failed for {objectName}: "
                    f"{errorDescription}"
                ) from None

            if attempt == maxAttempts:

                raise AwsPublishingError(
                    f"Upload failed for {objectName} "
                    f"after {maxAttempts} attempts"
                ) from None

            logger.debug(
                "Retrying AWS upload in %d seconds",
                retryDelay
            )

            time.sleep(retryDelay)

            retryDelay = min(
                retryDelay * 2,
                config["max_retry_delay"]
            )


def publishToAws(imagePath, cameraObjectName, config):

    if not isAwsPublishingEnabled(config):

        logger.warning("AWS publishing disabled")
        return ()

    awsConfig = validateAwsConfig(config)

    if cameraObjectName not in (
        "images/currentImageEast.jpeg",
        "images/currentImageNorth.jpeg"
    ):
        raise AwsPublishingError(
            "Invalid camera AWS object name"
        )

    imageData = readImage(imagePath)

    return _publishValidatedImage(
        imageData,
        cameraObjectName,
        awsConfig
    )


def publishImageToAws(imageData, camera, config):

    if not isAwsPublishingEnabled(config):

        logger.warning("AWS publishing disabled")
        return ()

    awsConfig = validateAwsConfig(config)

    if not isinstance(camera, dict):
        raise AwsPublishingError(
            "Invalid camera configuration"
        )

    cameraEnabled = camera.get("enabled", True)

    if type(cameraEnabled) is not bool:
        raise AwsPublishingError(
            "Invalid camera enabled setting"
        )

    if not cameraEnabled:
        raise AwsPublishingError(
            "Cannot publish image for disabled camera"
        )

    cameraObjectName = camera.get("awsUploadImageName")

    try:

        validateCameraObjectName(cameraObjectName)

    except CameraConfigurationError:

        raise AwsPublishingError(
            "Invalid camera AWS object name"
        ) from None

    try:

        expectedSize = validateOutputDimensions(
            config.get("image_processing", {})
        )

    except ImageConfigurationError as error:

        raise AwsPublishingError(
            str(error)
        ) from None

    imageData = validateJpegData(
        imageData,
        expectedSize=expectedSize
    )

    return _publishValidatedImage(
        imageData,
        cameraObjectName,
        awsConfig
    )


def _publishValidatedImage(
    imageData,
    cameraObjectName,
    awsConfig
):

    startTime = time.monotonic()

    client = createS3Client(awsConfig)

    uploadedObjects = []

    try:

        for objectName in (
            cameraObjectName,
            CURRENT_IMAGE_OBJECT
        ):

            uploadImage(
                client,
                imageData,
                objectName,
                awsConfig
            )

            uploadedObjects.append(objectName)

    except AwsPublishingError as error:

        if uploadedObjects:

            logger.error(
                "Partial AWS publishing failure: "
                "%d of 2 images uploaded",
                len(uploadedObjects)
            )

        else:

            logger.error(
                "AWS publishing failed: "
                "no confirmed successful uploads"
            )

        raise AwsPublishingError(
            str(error),
            uploadedObjects
        ) from None

    finally:

        try:

            client.close()

        except Exception as error:

            logger.warning(
                "AWS client cleanup failed: %s",
                type(error).__name__
            )

    logger.info(
        "AWS publishing completed: %d images in %.2f seconds",
        len(uploadedObjects),
        time.monotonic() - startTime
    )

    return tuple(uploadedObjects)