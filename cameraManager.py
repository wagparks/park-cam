"""Validate camera configuration and manage camera rotation.

Provide camera-specific configuration validation, image crop
defaults, AWS object naming restrictions, and deterministic
selection of the next enabled camera.

Camera credentials are supplied through private configuration.
Validation does not authenticate with cameras or contact AWS.

Rotation uses the last attempted camera rather than the last
successful camera so a failing camera does not prevent other
enabled cameras from being selected.
"""


import json
import logging
import re

from pathlib import Path


logger = logging.getLogger("parkCam.cameraManager")


DEFAULT_IMAGE_CONFIG = {
    "sourceWidth": 3840,
    "sourceHeight": 2160,
    "crop": [384, 216, 3456, 1944]
}


CURRENT_IMAGE_OBJECT = "images/currentImage.jpeg"


class CameraConfigurationError(RuntimeError):
    """Raised when camera configuration or selection is invalid."""

    pass


def validateCameraName(name):

    """Validate and return a camera identifier.

    Args:
        name: Proposed camera name.

    Returns:
        The original validated camera name.

    Raises:
        CameraConfigurationError: If the name is invalid.

    Names must contain 1 to 64 ASCII characters, begin with a
    letter or digit, and contain only letters, digits, underscores,
    or hyphens.

    Uniqueness across configured cameras is checked separately.
    """

    if (
        not isinstance(name, str)
        or not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}",
            name
        )
    ):
        raise CameraConfigurationError(
            "Invalid camera name"
        )

    return name


def validateCameraObjectName(objectName):

    """Validate a camera-specific AWS S3 object name.

    Args:
        objectName: Proposed camera-specific image object key.

    Returns:
        The original validated object name.

    Raises:
        CameraConfigurationError: If the object name is invalid
            or reserved for shared image publication.

    Require an images/ prefix, a filename beginning with an ASCII
    letter or digit, and a lowercase .jpeg extension. The filename
    may also contain underscores and hyphens.

    Reserve images/currentImage.jpeg for the shared current image.
    Camera-specific destinations must not use that object name.

    This function does not contact AWS or verify object permissions.
    """

    if (
        not isinstance(objectName, str)
        or not re.fullmatch(
            r"images/[a-zA-Z0-9][a-zA-Z0-9_-]*\.jpeg",
            objectName
        )
        or objectName == CURRENT_IMAGE_OBJECT
    ):
        raise CameraConfigurationError(
            "Invalid camera AWS object name"
        )

    return objectName


def validateImageConfig(imageConfig):

    """Merge and validate camera-specific image configuration.

    Args:
        imageConfig: Dictionary containing optional sourceWidth,
            sourceHeight, and crop overrides.

    Returns:
        A new configuration dictionary with validated dimensions
        and crop coordinates represented as a list.

    Raises:
        CameraConfigurationError: If the configuration type, fields,
            dimensions, or crop coordinates are invalid.

    Default source dimensions are 3840 by 2160 pixels. The default
    crop is [384, 216, 3456, 1944].

    Source dimensions must be positive integers. Crop coordinates
    must be four integers in left, top, right, bottom order and
    describe a nonempty rectangle within the source image.

    Reject unknown image configuration fields. Boolean values are
    not accepted as integer dimensions or coordinates.

    This function validates configuration only. Actual captured
    image dimensions are checked during snapshot retrieval.
    """

    if not isinstance(imageConfig, dict):
        raise CameraConfigurationError(
            "Invalid camera image configuration"
        )

    unknownFields = (
        set(imageConfig) - set(DEFAULT_IMAGE_CONFIG)
    )

    if unknownFields:
        raise CameraConfigurationError(
            "Unknown camera image configuration field"
        )

    config = {
        **DEFAULT_IMAGE_CONFIG,
        "crop": DEFAULT_IMAGE_CONFIG["crop"].copy()
    }

    config.update(imageConfig)

    for field in ("sourceWidth", "sourceHeight"):

        value = config[field]

        if type(value) is not int or value <= 0:
            raise CameraConfigurationError(
                f"Invalid image dimension: {field}"
            )

    crop = config["crop"]

    if (
        not isinstance(crop, (list, tuple))
        or len(crop) != 4
        or any(type(value) is not int for value in crop)
    ):
        raise CameraConfigurationError(
            "Invalid image crop coordinates"
        )

    left, top, right, bottom = crop

    if not (
        0 <= left < right <= config["sourceWidth"]
        and
        0 <= top < bottom <= config["sourceHeight"]
    ):
        raise CameraConfigurationError(
            "Image crop exceeds source dimensions"
        )

    config["crop"] = list(crop)

    return config


def validateCameraConfig(camera):

    """Validate and normalize one camera configuration entry.

    Args:
        camera: Dictionary describing a camera, its credentials,
            publication destination, and optional image settings.

    Returns:
        A new camera configuration dictionary with validated
        required fields and normalized enabled and image settings.

    Raises:
        CameraConfigurationError: If a required field or camera
            setting is invalid.

    Require a valid name, nonempty userid, password and ipAddress
    strings, and a valid awsUploadImageName.

    Default enabled to True and apply default image configuration
    when image settings are omitted.

    Disabled cameras must still contain valid configuration.

    Credential values and network addresses are checked for
    nonempty string values, not authentication or reachability.
    Unrecognized top-level fields are retained.

    The returned dictionary contains credentials and must be
    handled as private configuration.
    """

    if not isinstance(camera, dict):
        raise CameraConfigurationError(
            "Invalid camera configuration entry"
        )

    name = validateCameraName(camera.get("name"))

    config = camera.copy()

    for field in ("userid", "password", "ipAddress"):

        value = config.get(field)

        if not isinstance(value, str) or not value.strip():
            raise CameraConfigurationError(
                f"Camera {name}: missing or invalid {field}"
            )

    config["awsUploadImageName"] = validateCameraObjectName(
        config.get("awsUploadImageName")
    )

    enabled = config.get("enabled", True)

    if type(enabled) is not bool:
        raise CameraConfigurationError(
            f"Camera {name}: invalid enabled setting"
        )

    config["enabled"] = enabled

    config["image"] = validateImageConfig(
        config.get("image", {})
    )

    return config


def validateCameraConfigurations(cameras):

    """Validate the complete ordered camera configuration list.

    Args:
        cameras: Nonempty list of camera configuration dictionaries.

    Returns:
        A new list of validated camera configurations in their
        original order.

    Raises:
        CameraConfigurationError: If any camera is invalid, camera
            names or object destinations are duplicated, or no
            enabled cameras remain.

    Camera names must be unique using case-insensitive comparison.
    AWS object names must be unique using exact string comparison.

    Validate every entry, including disabled cameras, and require
    at least one enabled camera.

    Preserve configuration order because it defines the camera
    rotation sequence.
    """

    if not isinstance(cameras, list) or not cameras:
        raise CameraConfigurationError(
            "At least one camera must be configured"
        )

    validatedCameras = []
    cameraNames = set()
    objectNames = set()

    for camera in cameras:

        config = validateCameraConfig(camera)

        name = config["name"]
        objectName = config["awsUploadImageName"]

        if name.casefold() in cameraNames:
            raise CameraConfigurationError(
                f"Duplicate camera name: {name}"
            )

        if objectName in objectNames:
            raise CameraConfigurationError(
                "Duplicate camera AWS object name"
            )

        cameraNames.add(name.casefold())
        objectNames.add(objectName)

        validatedCameras.append(config)

    if not any(
        camera["enabled"] for camera in validatedCameras
    ):
        raise CameraConfigurationError(
            "No enabled cameras configured"
        )

    return validatedCameras


def loadCameraConfigurations(
    configPath=".webcamData.json"
):

    """Load and validate camera configuration from a JSON file.

    Args:
        configPath: Path to the private camera configuration file.
            Defaults to .webcamData.json relative to the current
            working directory.

    Returns:
        The ordered list of validated camera configurations.

    Raises:
        CameraConfigurationError: If the file cannot be read,
            decoded, or validated.

    The application entry point supplies an application-relative
    absolute path to avoid dependence on the working directory.

    Log camera counts, names, enabled settings, and AWS object
    names without logging camera credentials or network addresses.

    Returned configuration includes private authentication data.
    Do not log or otherwise expose the complete returned list.
    """

    try:

        with Path(configPath).open(
            "r", encoding="utf-8"
        ) as file:

            cameras = json.load(file)

    except (OSError, ValueError) as error:

        raise CameraConfigurationError(
            "Unable to load camera configuration: "
            f"{type(error).__name__}"
        ) from None

    cameras = validateCameraConfigurations(cameras)

    enabledCount = sum(
        camera["enabled"] for camera in cameras
    )

    logger.info(
        "Loaded %d configured cameras; %d enabled",
        len(cameras),
        enabledCount
    )

    for camera in cameras:

        logger.debug(
            "Camera: %s; enabled: %s; AWS object: %s",
            camera["name"],
            camera["enabled"],
            camera["awsUploadImageName"]
        )

    return cameras

def selectNextCamera(cameras, lastAttemptedCamera=None):

    """Select the next enabled camera in configuration order.

    Args:
        cameras: Ordered list of validated camera configurations.
        lastAttemptedCamera: Name of the most recently attempted
            camera, or None when no previous attempt is known.

    Returns:
        The selected camera configuration dictionary from the
        supplied list.

    Raises:
        CameraConfigurationError: If no enabled camera is available.

    Start with the first enabled camera when no previous attempt
    is known or the previous camera name is no longer present.

    Otherwise, locate the previous camera by exact name and
    advance through the complete configuration list, wrapping
    at the end and skipping disabled cameras.

    A single enabled camera is selected on every execution.

    Selection depends on the last attempt rather than success.
    This prevents repeated failures from blocking camera rotation.

    This function does not modify camera configuration or persistent
    state. The application orchestrator records the selected attempt.
    """

    enabledCameras = [
        camera for camera in cameras
        if camera["enabled"]
    ]

    if not enabledCameras:
        raise CameraConfigurationError(
            "No enabled cameras available"
        )

    if lastAttemptedCamera is None:

        selectedCamera = enabledCameras[0]

    else:

        lastCameraIndex = next(
            (
                index
                for index, camera in enumerate(cameras)
                if camera["name"] == lastAttemptedCamera
            ),
            None
        )

        if lastCameraIndex is None:

            logger.warning(
                "Previous camera not found; restarting rotation"
            )

            selectedCamera = enabledCameras[0]

        else:

            selectedCamera = None

            for offset in range(1, len(cameras) + 1):

                nextIndex = (
                    lastCameraIndex + offset
                ) % len(cameras)

                candidate = cameras[nextIndex]

                if candidate["enabled"]:

                    selectedCamera = candidate
                    break

    logger.info(
        "Selected next camera: %s",
        selectedCamera["name"]
    )

    return selectedCamera
