
import logging
import time
from io import BytesIO
from contextlib import closing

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

            with BytesIO(imageData) as imageBuffer:
                with closing(Image.open(imageBuffer)) as image:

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
