
import logging
import time

from copy import deepcopy
from pathlib import Path
from io import BytesIO
from PIL import Image

logger = logging.getLogger("parkCam.imageProcessor")


DEFAULT_IMAGE_PROCESSING_CONFIG = {
    "output_width": 1024,
    "output_height": 768,
    "jpeg_quality": 90,
    "font_path": (
        "/usr/share/fonts/truetype/"
        "dejavu/DejaVuSans.ttf"
    ),
    "watermark": {
        "enabled": True,
        "title": "Whitefish Montana Dog Park",
        "subtitle": (
            "www.whitefishdogpark.org. "
            "Instagram: @whitefishdogpark"
        )
    },
    "weather_overlay": {
        "enabled": True
    }
}


class ImageProcessingError(RuntimeError):
    pass


class ImageConfigurationError(ImageProcessingError):
    pass


def mergeImageConfiguration(defaults, overrides):

    if not isinstance(overrides, dict):

        raise ImageConfigurationError(
            "Invalid image processing configuration"
        )

    result = deepcopy(defaults)

    for key, value in overrides.items():

        if key not in defaults:

            raise ImageConfigurationError(
                "Unknown image processing configuration field"
            )

        if isinstance(defaults[key], dict):

            result[key] = mergeImageConfiguration(
                defaults[key],
                value
            )

        else:

            result[key] = value

    return result


def validateImageProcessingConfig(config):

    imageConfig = mergeImageConfiguration(
        DEFAULT_IMAGE_PROCESSING_CONFIG,
        config.get("image_processing", {})
    )

    for field in (
        "output_width",
        "output_height"
    ):

        value = imageConfig[field]

        if type(value) is not int or not 1 <= value <= 4096:

            raise ImageConfigurationError(
                f"Invalid image dimension: {field}"
            )

    quality = imageConfig["jpeg_quality"]

    if type(quality) is not int or not 1 <= quality <= 95:

        raise ImageConfigurationError(
            "Invalid JPEG quality"
        )

    fontPath = imageConfig["font_path"]

    if not isinstance(fontPath, str) or not fontPath.strip():

        raise ImageConfigurationError(
            "Invalid image font path"
        )

    watermark = imageConfig["watermark"]
    weatherOverlay = imageConfig["weather_overlay"]

    if type(watermark["enabled"]) is not bool:

        raise ImageConfigurationError(
            "Invalid watermark enabled setting"
        )

    if type(weatherOverlay["enabled"]) is not bool:

        raise ImageConfigurationError(
            "Invalid weather overlay enabled setting"
        )

    for field in ("title", "subtitle"):

        value = watermark[field]

        if not isinstance(value, str) or not value.strip():

            raise ImageConfigurationError(
                f"Invalid watermark field: {field}"
            )

    if watermark["enabled"] or weatherOverlay["enabled"]:

        if not Path(fontPath).is_file():

            raise ImageConfigurationError(
                "Configured image font file not found"
            )

    logger.debug(
        "Image processing configuration validated: "
        "%dx%d; JPEG quality: %d; "
        "watermark: %s; weather overlay: %s",
        imageConfig["output_width"],
        imageConfig["output_height"],
        imageConfig["jpeg_quality"],
        watermark["enabled"],
        weatherOverlay["enabled"]
    )

    return imageConfig


def prepareCameraImage(imageData, camera, imageConfig):

    cameraName = camera["name"]

    cameraImageConfig = camera["image"]

    expectedSize = (
        cameraImageConfig["sourceWidth"],
        cameraImageConfig["sourceHeight"]
    )

    cropCoordinates = tuple(
        cameraImageConfig["crop"]
    )

    outputSize = (
        imageConfig["output_width"],
        imageConfig["output_height"]
    )

    startTime = time.monotonic()

    logger.debug(
        "Preparing camera image: %s",
        cameraName
    )

    if not isinstance(imageData, bytes) or not imageData:

        raise ImageProcessingError(
            "Missing or invalid camera image data"
        )

    try:

        with Image.open(BytesIO(imageData)) as sourceImage:

            if sourceImage.format != "JPEG":

                raise ImageProcessingError(
                    "Source image is not a JPEG"
                )

            if sourceImage.size != expectedSize:

                raise ImageProcessingError(
                    "Unexpected source image dimensions: "
                    f"{sourceImage.size}; "
                    f"expected {expectedSize}"
                )

            sourceImage.load()

            logger.debug(
                "Source image dimensions: %dx%d",
                *sourceImage.size
            )

            with sourceImage.crop(
                cropCoordinates
            ) as croppedImage:

                logger.debug(
                    "Cropped image dimensions: %dx%d",
                    *croppedImage.size
                )

                with croppedImage.resize(
                    outputSize,
                    resample=Image.Resampling.LANCZOS
                ) as resizedImage:

                    preparedImage = resizedImage.convert(
                        "RGB"
                    )

        logger.info(
            "Camera %s image prepared: "
            "%dx%d; %.2f seconds",
            cameraName,
            *preparedImage.size,
            time.monotonic() - startTime
        )

        return preparedImage

    except ImageProcessingError:

        raise

    except (
        OSError,
        ValueError,
        TypeError,
        Image.DecompressionBombError
    ) as error:

        logger.error(
            "Camera %s image preparation failed: %s",
            cameraName,
            type(error).__name__
        )

        raise ImageProcessingError(
            "Unable to prepare camera image: "
            f"{type(error).__name__}"
        ) from None
