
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
    pass


def validateCameraName(name):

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
