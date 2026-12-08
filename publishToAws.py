"""Validate and publish processed webcam JPEG images to Amazon S3.

Validate AWS configuration, enforce development environment
restrictions, and validate processed JPEG data before publication.

Publish the same JPEG bytes to the selected camera's object
and then to the shared current image object.

Use an explicitly configured AWS profile and region, bounded
connection and read timeouts, and application-controlled retries
with capped exponential backoff.

Track object names for which upload operations returned
successfully. Include confirmed uploads in publication errors
when a subsequent upload fails.

The two object uploads are not an atomic transaction.
A failed or timed-out request does not necessarily establish
that S3 did not receive or store the object.

Close the S3 client after publication, including recognized
publication failures.

Avoid logging raw SDK exception messages that could expose
sensitive request or authentication information.

Development profile and bucket checks supplement, but do
not replace, AWS IAM permissions and application-level
environment validation.

This module does not capture images, retrieve weather,
acquire the application lock, or persist camera state.
"""


import io
import logging
import time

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

    """Represent an AWS configuration, validation, or publication failure.

    The uploadedObjects attribute contains a tuple of object names
    whose upload operations were confirmed successful before the
    reported failure.

    An empty tuple means that no successful uploads were confirmed.
    It does not prove that no remote objects were modified.

    The application orchestrator uses this information to
    distinguish ordinary failures from partial publication failures.
    """

    def __init__(self, message, uploadedObjects=()):
        """Initialize a publication error and confirmed upload record.

        Args:
            message: Error description suitable for the caller.
            uploadedObjects: Iterable of confirmed successful object
                names, defaulting to an empty tuple.

        Initialize the RuntimeError message and store the supplied
        object names as an immutable tuple.

        The constructor does not independently verify remote objects
        or sanitize arbitrary caller-supplied error messages.
        """

        super().__init__(message)
        self.uploadedObjects = tuple(uploadedObjects)


def getAwsConfiguration(config):

    """Return the AWS section of application configuration.

    Args:
        config: Application configuration dictionary.

    Returns:
        The original AWS configuration dictionary.

    Raises:
        AwsPublishingError: If the application configuration
            or its AWS section is not a dictionary.

    This function does not copy, merge, or validate individual
    AWS configuration fields.

    It does not initialize an AWS client or contact AWS.
    """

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

    """Determine whether AWS publication is enabled.

    Args:
        config: Application configuration dictionary.

    Returns:
        The configured Boolean AWS enabled setting.

    Raises:
        AwsPublishingError: If the AWS configuration is invalid
            or the enabled setting is missing or is not Boolean.

    Require an actual Boolean value rather than accepting
    integers, strings, or other truthy values.

    This function does not validate the remaining AWS settings
    or initialize an AWS client.
    """

    awsConfig = getAwsConfiguration(config)

    enabled = awsConfig.get("enabled")

    if type(enabled) is not bool:

        raise AwsPublishingError(
            "Invalid AWS enabled setting"
        )

    return enabled


def validateAwsConfig(config):

    """Merge and validate AWS publication configuration.

    Args:
        config: Application configuration dictionary containing
            the environment and AWS settings.

    Returns:
        A new dictionary containing merged AWS configuration.

    Raises:
        AwsPublishingError: If required settings, environment
            restrictions, or retry parameters are invalid.

    Default to five-second connection and fifteen-second read
    timeouts, three upload attempts, a two-second initial retry
    delay, and a ten-second maximum retry delay.

    Require the environment to be development or production.

    For development, require the whitefish-dog-park-cam-dev
    bucket and the dogpark-dev AWS profile.

    Require nonempty string values for profile, region, and
    bucket. Require positive integer timeout, attempt, and
    retry delay values, excluding Boolean values.

    Require the maximum retry delay to be at least the initial
    retry delay.

    Additional AWS configuration fields are retained.

    The AWS enabled setting is validated separately by
    isAwsPublishingEnabled.

    Production-specific profile and bucket restrictions are
    enforced by application-level configuration validation,
    not independently by this function.

    These checks do not verify credentials, AWS account identity,
    bucket existence, IAM permissions, or network connectivity.

    This function does not contact AWS.
    """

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

    """Validate processed JPEG bytes before AWS publication.

    Args:
        imageData: Nonempty bytes containing a processed JPEG.
        expectedSize: Optional expected image dimensions as a
            width and height tuple.

    Returns:
        The original validated JPEG bytes.

    Raises:
        AwsPublishingError: If the data is empty, is not bytes,
            is not JPEG, has unexpected dimensions, or fails
            recognized image integrity or decoding checks.

    Open the image using an in-memory buffer and require Pillow
    to identify its format as JPEG.

    When expected dimensions are supplied, require an exact
    dimension match.

    Run Pillow image verification, then reopen the original
    bytes and fully decode the image using load.

    Explicitly close both Pillow images and their buffers.

    The original bytes are returned without modification,
    re-encoding, or conversion to a different color mode.

    The caller is responsible for supplying valid expected
    dimensions. Unexpected errors may propagate separately.

    This function does not create files or contact AWS.
    """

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


def createS3Client(config):

    """Create an S3 client using validated AWS settings.

    Args:
        config: Validated AWS configuration dictionary.

    Returns:
        A boto3 S3 client owned by the caller.

    Raises:
        AwsPublishingError: If recognized SDK initialization
            errors occur.

    Create a boto3 session using the explicitly configured
    AWS profile and region.

    Configure connection and read timeouts and standard SDK
    retry mode with total_max_attempts set to one.

    This disables additional SDK retries for individual requests
    so the application can control upload retry behavior.

    Client initialization is not retried by this function.

    Configured timeouts do not establish a strict overall
    execution deadline or bound every credential-provider
    operation.

    Successful client creation does not establish that the
    configured identity has permission to publish objects.

    The caller is responsible for closing the returned client.
    """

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

    """Classify an AWS exception for application-level retries.

    Args:
        error: Exception raised during an AWS operation.

    Returns:
        True when the exception matches the configured retryable
        network exception types, AWS error codes, or HTTP status
        codes. Otherwise return False.

    Retry recognized connection, endpoint, read timeout, proxy,
    and HTTP client errors.

    For ClientError exceptions, retry recognized timeout,
    throttling, service, internal, and operation-aborted codes.

    Also retry HTTP status 408, 429, and statuses from 500
    through 599.

    Other exceptions are not classified as retryable.

    Classification is based on the exception type and response
    metadata rather than raw exception message text.

    This function does not perform an upload, sleep, or
    independently determine whether a remote write occurred.
    """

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

    """Return a concise AWS error description for diagnostics.

    Args:
        error: Exception raised during an AWS operation.

    Returns:
        The AWS error code and HTTP status for ClientError,
        or the exception type name for other exceptions.

    Use Unknown when the expected AWS response metadata
    fields are absent.

    Avoid including the raw SDK exception message, request
    details, or authentication information.

    This function assumes normal SDK response metadata and
    is not a general-purpose sanitizer for arbitrary data.
    """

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

    """Upload validated JPEG bytes to one S3 object with retries.

    Args:
        client: Initialized S3 client.
        imageData: Previously validated JPEG bytes.
        objectName: Validated destination object name.
        config: Validated AWS configuration dictionary.

    Raises:
        AwsPublishingError: If a recognized non-retryable error
            occurs or all permitted upload attempts fail.

    Call put_object using the configured bucket, destination
    object name, original image bytes, and image/jpeg content
    type.

    Return normally when the upload operation completes without
    raising an exception.

    Retry recognized transient SDK and service errors using
    the configured attempt count.

    Sleep for the initial retry delay before the second
    attempt, then double the delay after each retry, capped
    at the configured maximum.

    Do not sleep or retry after a non-retryable error or the
    final permitted attempt.

    With default settings, allow three attempts with retry
    delays of two and four seconds.

    The retry schedule does not include randomized jitter.
    Connection and read timeouts are not a strict overall
    execution deadline.

    A timeout or other request failure can occur after S3 has
    received the object. Retrying can therefore overwrite an
    object that was already successfully stored.

    A successful return confirms the SDK operation completed;
    this function does not read back or independently verify
    the stored object.

    The caller owns the S3 client and must close it.

    Unexpected exceptions outside the recognized SDK error
    types may propagate separately.
    """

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


def publishImageToAws(imageData, camera, config):

    """Validate and publish a processed image for an enabled camera.

    Args:
        imageData: Processed JPEG bytes.
        camera: Camera configuration dictionary.
        config: Application configuration dictionary.

    Returns:
        A tuple containing the confirmed camera-specific and
        shared current image object names, in publication order.

        Return an empty tuple when AWS publication is disabled.

    Raises:
        AwsPublishingError: If enabled publication encounters
            invalid configuration, invalid image data, or a
            recognized AWS publication failure.

    Check the AWS enabled setting before performing other
    publication validation. Disabled publication does not
    initialize an AWS client or validate the image bytes.

    For enabled publication, validate AWS configuration and
    require a camera configuration dictionary.

    Require the camera enabled setting to be Boolean when
    provided. Treat an omitted camera enabled setting as True.
    Reject disabled cameras.

    Validate the camera-specific AWS object name, including
    the restriction against using the reserved shared current
    image object name.

    Validate configured output dimensions and require the JPEG
    to match those dimensions exactly.

    Use the default output dimensions when image processing
    dimensions are omitted.

    Delegate publication to _publishValidatedImage only after
    these checks succeed.

    This function validates publication-relevant camera fields,
    not the complete camera configuration.

    It does not independently acquire the application lock,
    verify remote object contents, or persist camera state.
    """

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

    """Publish validated JPEG bytes to both required S3 objects.

    Args:
        imageData: Previously validated JPEG bytes.
        cameraObjectName: Validated camera-specific object name.
        awsConfig: Validated AWS configuration dictionary.

    Returns:
        A tuple containing the camera-specific object name
        followed by the shared current image object name.

    Raises:
        AwsPublishingError: If recognized client initialization
            or upload failures prevent complete publication.

    Create one S3 client and use it for both uploads.

    Upload the camera-specific object first, then upload the
    same bytes to CURRENT_IMAGE_OBJECT.

    Append an object name to the confirmed upload list only
    after uploadImage returns successfully.

    If uploadImage raises AwsPublishingError, raise a new
    publication error containing the confirmed upload names.

    An empty confirmed upload list does not establish that
    no remote writes occurred.

    The two uploads are independent operations. If the first
    succeeds and the second fails, the camera-specific object
    may contain a newer image than the shared current object.

    Do not attempt to roll back or delete uploaded objects.

    Attempt to close the S3 client in the finally block.
    Log recognized cleanup exceptions without replacing the
    publication result or an active publication exception.

    Unexpected exceptions may propagate without being wrapped
    in AwsPublishingError or carrying confirmed upload names.

    This function assumes that the caller has already validated
    the image, object name, and AWS configuration.

    It does not read back remote objects or update camera state.
    """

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