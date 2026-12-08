"""Retrieve and validate original JPEG images from park cameras.

Capture snapshots through the camera HTTP snapshot endpoint
using HTTP Digest authentication, configured source dimensions,
and bounded connection and read timeouts.

Retry recognized capture failures and return the original
validated JPEG bytes without creating temporary image files.

Close HTTP responses, in-memory buffers, and Pillow image
resources explicitly.

HTTP Digest authentication does not encrypt image traffic.
Camera network security must be addressed separately.
"""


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
    """Raised when camera snapshot retrieval or validation fails."""

    pass


def captureCameraImage(camera):

    """Retrieve and validate an original JPEG from one camera.

    Args:
        camera: Validated camera configuration containing its name,
            network address, credentials, and source image dimensions.

    Returns:
        Original JPEG image bytes after successful validation.

    Raises:
        CameraCaptureError: If recognized capture or image validation
            failures persist through all configured attempts.

    Unexpected exceptions and invalid caller-supplied configuration
    may propagate separately.

    Request /cgi-bin/snapshot.cgi over HTTP using Digest
    authentication. Disable redirects and require HTTP status 200.

    Use up to three capture attempts with a five-second connection
    timeout, a ten-second read timeout, and a two-second delay
    between unsuccessful attempts.

    Connection and read timeouts apply to network operations.
    They do not establish a strict overall capture deadline.

    Require nonempty response data, a JPEG signature, JPEG format,
    the configured source dimensions, and successful image decoding.

    Close the response, BytesIO buffer, and Pillow image explicitly.
    Return the original response bytes rather than re-encoding
    the image. Cropping, resizing, branding, and publication are
    handled by other application modules.

    Log controlled validation errors or exception type names
    without logging credentials, request URLs, or response bodies.

    This function does not update persistent camera state, acquire
    the application lock, or publish images to AWS. The caller
    coordinates those responsibilities.
    """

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
