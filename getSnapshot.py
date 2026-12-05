
import json
import logging
import time
from io import BytesIO

import requests
from requests.auth import HTTPDigestAuth
from PIL import Image

logger = logging.getLogger("parkCam.camera")

MAX_ATTEMPTS = 3
CONNECT_TIMEOUT = 5
READ_TIMEOUT = 10
RETRY_DELAY = 2


class CameraCaptureError(RuntimeError):
    pass


def getSnapshot(direction):

    logger.debug(
        "Preparing snapshot request for camera: %s",
        direction
    )

    with open(".webcamData.json", "r") as dataFile:
        webcamsData = json.load(dataFile)

    webcamData = next(
        (
            camera for camera in webcamsData
            if camera["name"] == direction
        ),
        None
    )

    if webcamData is None:
        raise CameraCaptureError("Camera configuration not found")

    url = (
        f"http://{webcamData['ipAddress']}"
        "/cgi-bin/snapshot.cgi"
    )

    auth = HTTPDigestAuth(
        webcamData["userid"],
        webcamData["password"]
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):

        startTime = time.monotonic()

        logger.info(
            "Capturing %s camera, attempt %d of %d",
            direction,
            attempt,
            MAX_ATTEMPTS
        )

        try:
            with requests.get(
                url,
                auth=auth,
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
                allow_redirects=False
            ) as response:

                logger.debug(
                    "Camera HTTP status: %d",
                    response.status_code
                )

                if response.status_code != 200:
                    raise CameraCaptureError(
                        f"Unexpected HTTP status: {response.status_code}"
                    )

                imageData = response.content

            logger.debug(
                "Received %d bytes",
                len(imageData)
            )

            if not imageData:
                raise CameraCaptureError("Empty camera response")

            if not imageData.startswith(b"\xff\xd8\xff"):
                raise CameraCaptureError("Invalid JPEG signature")

            with Image.open(BytesIO(imageData)) as image:

                if image.format != "JPEG":
                    raise CameraCaptureError("Unexpected image format")

                image.load()

                logger.debug(
                    "Source image dimensions: %d x %d",
                    image.width,
                    image.height
                )

                if image.size != (3840, 2160):
                    raise CameraCaptureError(
                        f"Unexpected image dimensions: {image.size}"
                    )

                cropImage = image.crop(
                    (384, 216, 3456, 1944)
                )

                resizeImage = cropImage.resize(
                    (1024, 768)
                )

                resizeImage.convert("RGB").save(
                    "camImage.jpg",
                    format="JPEG"
                )

            logger.debug(
                "Processed image dimensions: 1024 x 768"
            )

            logger.info(
                "Camera capture completed in %.2f seconds",
                time.monotonic() - startTime
            )

            return "camImage.jpg"

        except CameraCaptureError as error:
            logger.warning(
                "Camera capture attempt %d failed: %s",
                attempt,
                error
            )

        except (requests.RequestException, OSError) as error:
            logger.warning(
                "Camera capture attempt %d failed: %s",
                attempt,
                type(error).__name__
            )

        if attempt < MAX_ATTEMPTS:
            logger.debug(
                "Retrying camera capture in %d seconds",
                RETRY_DELAY
            )

            time.sleep(RETRY_DELAY)

    logger.error(
        "Camera %s failed after %d attempts",
        direction,
        MAX_ATTEMPTS
    )

    raise CameraCaptureError(
        "All camera capture attempts failed"
    )


def captureCameraImage(camera):

    cameraName = camera["name"]

    imageConfig = camera["image"]

    expectedSize = (
        imageConfig["sourceWidth"],
        imageConfig["sourceHeight"]
    )

    url = (
        f"http://{camera['ipAddress']}"
        "/cgi-bin/snapshot.cgi"
    )

    authentication = HTTPDigestAuth(
        camera["userid"],
        camera["password"]
    )

    startTime = time.monotonic()

    logger.info(
        "Capturing original image from camera: %s",
        cameraName
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):

        try:

            logger.debug(
                "Camera %s capture attempt %d of %d",
                cameraName,
                attempt,
                MAX_ATTEMPTS
            )

            with requests.get(
                url,
                auth=authentication,
                timeout=(
                    CONNECT_TIMEOUT,
                    READ_TIMEOUT
                ),
                allow_redirects=False
            ) as response:

                if response.status_code != 200:

                    raise CameraCaptureError(
                        f"Unexpected HTTP status: "
                        f"{response.status_code}"
                    )

                imageData = response.content

            if not imageData:

                raise CameraCaptureError(
                    "Empty camera response"
                )

            if not imageData.startswith(b"\xff\xd8\xff"):

                raise CameraCaptureError(
                    "Invalid JPEG signature"
                )

            with Image.open(BytesIO(imageData)) as image:

                if image.format != "JPEG":

                    raise CameraCaptureError(
                        "Camera response is not a JPEG"
                    )

                if image.size != expectedSize:

                    raise CameraCaptureError(
                        "Unexpected camera image dimensions: "
                        f"{image.size}; expected {expectedSize}"
                    )

                image.load()

            logger.info(
                "Camera %s captured successfully: "
                "%dx%d; %d bytes; %.2f seconds",
                cameraName,
                expectedSize[0],
                expectedSize[1],
                len(imageData),
                time.monotonic() - startTime
            )

            return imageData

        except CameraCaptureError as error:

            logger.warning(
                "Camera %s attempt %d failed: %s",
                cameraName,
                attempt,
                error
            )

        except (
            requests.exceptions.RequestException,
            OSError,
            ValueError,
            Image.DecompressionBombError
        ) as error:

            logger.warning(
                "Camera %s attempt %d failed: %s",
                cameraName,
                attempt,
                type(error).__name__
            )

        if attempt < MAX_ATTEMPTS:

            time.sleep(RETRY_DELAY)

    raise CameraCaptureError(
        f"Camera {cameraName} capture failed "
        f"after {MAX_ATTEMPTS} attempts"
    )
