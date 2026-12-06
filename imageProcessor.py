
import logging
import time

from copy import deepcopy
from pathlib import Path
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime
from contextlib import closing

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


def validateOutputDimensions(imageConfig):

    if not isinstance(imageConfig, dict):

        raise ImageConfigurationError(
            "Invalid image processing configuration"
        )

    dimensions = []

    for field in (
        "output_width",
        "output_height"
    ):

        value = imageConfig.get(
            field,
            DEFAULT_IMAGE_PROCESSING_CONFIG[field]
        )

        if type(value) is not int or not 1 <= value <= 4096:

            raise ImageConfigurationError(
                f"Invalid image dimension: {field}"
            )

        dimensions.append(value)

    return tuple(dimensions)


def validateImageProcessingConfig(config):

    imageConfig = mergeImageConfiguration(
        DEFAULT_IMAGE_PROCESSING_CONFIG,
        config.get("image_processing", {})
    )

    validateOutputDimensions(imageConfig)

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

    # The capture timestamp is always displayed,
    # even when branding and weather are disabled.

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

        with BytesIO(imageData) as sourceBuffer, closing(Image.open(sourceBuffer)) as sourceImage:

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

            with closing(
                sourceImage.crop(cropCoordinates)
                ) as croppedImage:

                logger.debug(
                    "Cropped image dimensions: %dx%d",
                    *croppedImage.size
                )

                with closing(
                    croppedImage.resize(
                    outputSize,
                resample=Image.Resampling.LANCZOS
    )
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

def applyParkBranding(image, imageConfig):

    watermarkConfig = imageConfig["watermark"]

    if not watermarkConfig["enabled"]:

        logger.debug("Park branding disabled")
        return image.copy()

    startTime = time.monotonic()

    try:

        with closing(image.convert("RGBA")) as baseImage:

            with closing(
                Image.new(
                    "RGBA",
                    baseImage.size,
                    (0, 0, 0, 0)
                )
            ) as overlay:

                draw = ImageDraw.Draw(overlay)

                draw.rectangle(
                    (0, 0, 610, 85),
                    fill=(0, 0, 0, 128)
                )

                with closing(
                    Image.alpha_composite(
                        baseImage,
                        overlay
                    )
                ) as composite:

                    result = composite.convert("RGB")

        try:

            titleFont = ImageFont.truetype(
                imageConfig["font_path"],
                30
            )

            subtitleFont = ImageFont.truetype(
                imageConfig["font_path"],
                20
            )

            draw = ImageDraw.Draw(result)

            draw.text(
                (10, 10),
                watermarkConfig["title"],
                font=titleFont,
                fill=(255, 255, 255)
            )

            draw.text(
                (10, 50),
                watermarkConfig["subtitle"],
                font=subtitleFont,
                fill=(255, 255, 255)
            )

        except Exception:

            result.close()
            raise

        logger.debug(
            "Park branding applied in %.3f seconds",
            time.monotonic() - startTime
        )

        return result

    except (OSError, ValueError, TypeError) as error:

        raise ImageProcessingError(
            "Unable to render park branding: "
            f"{type(error).__name__}"
        ) from None

def formatWeatherText(weatherData, captureTime, imageConfig):

    captureTimestamp = captureTime.strftime(
        "%b-%d-%Y %H:%M"
    )

    if not imageConfig["weather_overlay"]["enabled"]:

        logger.debug("Weather overlay disabled")

        return f"\n\n{captureTimestamp}"

    weatherStatus = weatherData["status"]

    logger.info(
        "Weather overlay status: %s",
        weatherStatus
    )

    if weatherStatus == "fresh":

        return (
            f"Temp: {weatherData['temperature']}F "
            f"Wind: {weatherData['windSpeed']}mph "
            f"{weatherData['windDirection']}\n"
            f"Today's Prec: {weatherData['precToday']}in. "
            f"Feels Like: {weatherData['feelsLike']}F\n"
            f"{captureTimestamp}"
        )

    elif weatherStatus == "stale":

        observationTime = datetime.fromtimestamp(
            weatherData["timestamp"]
        ).strftime("%H:%M")

        logger.warning(
            "Displaying stale weather observations"
        )

        return (
            f"Temp: {weatherData['temperature']}F "
            f"Wind: {weatherData['windSpeed']}mph "
            f"{weatherData['windDirection']}\n"
            f"Weather as of {observationTime} (stale)\n"
            f"{captureTimestamp}"
        )

    else:

        logger.warning(
            "Publishing webcam image without weather observations"
        )

        return (
            "Weather temporarily unavailable\n\n"
            f"{captureTimestamp}"
        )


def applyWeatherOverlay(
    image,
    weatherData,
    captureTime,
    imageConfig
):

    startTime = time.monotonic()

    try:

        weatherText = formatWeatherText(
            weatherData,
            captureTime,
            imageConfig
        )

        with closing(image.convert("RGBA")) as baseImage:

            with closing(
            Image.new(
                "RGBA",
                baseImage.size,
                (0, 0, 0, 0)
            )
        ) as overlay:

                draw = ImageDraw.Draw(overlay)

                draw.rectangle(
                    (0, 690, 400, 900),
                    fill=(255, 255, 255, 128)
                )

                with closing(
                    Image.alpha_composite(
                        baseImage,
                        overlay
                    )
                ) as composite:

                    result = composite.convert("RGB")

        try:

            weatherFont = ImageFont.truetype(
                imageConfig["font_path"],
                20
            )

            draw = ImageDraw.Draw(result)

            draw.multiline_text(
                (10, 690),
                weatherText,
                font=weatherFont,
                fill=(0, 0, 0),
                spacing=4
            )

        except Exception:

            result.close()
            raise

        logger.debug(
            "Weather overlay applied in %.3f seconds",
            time.monotonic() - startTime
        )

        return result

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError
    ) as error:

        raise ImageProcessingError(
            "Unable to render weather overlay: "
            f"{type(error).__name__}"
        ) from None
def encodeJpeg(image, imageConfig):

    startTime = time.monotonic()

    try:

        with BytesIO() as buffer:

            with closing(image.convert("RGB")) as rgbImage:

                rgbImage.save(
                    buffer,
                    format="JPEG",
                    quality=imageConfig["jpeg_quality"]
                )

            imageData = buffer.getvalue()

        if not imageData.startswith(b"\xff\xd8\xff"):

            raise ImageProcessingError(
                "JPEG encoding produced invalid image data"
            )

        logger.debug(
            "JPEG encoded: %d bytes; quality: %d; "
            "elapsed: %.3f seconds",
            len(imageData),
            imageConfig["jpeg_quality"],
            time.monotonic() - startTime
        )

        return imageData

    except (OSError, ValueError, TypeError, KeyError) as error:

        raise ImageProcessingError(
            "Unable to encode JPEG: "
            f"{type(error).__name__}"
        ) from None
def processCameraImage(
    imageData,
    camera,
    weatherData,
    captureTime,
    imageConfig
):

    startTime = time.monotonic()

    logger.debug(
        "Processing image for camera %s",
        camera["name"]
    )

    with closing(
        prepareCameraImage(
            imageData,
            camera,
            imageConfig
        )
    ) as preparedImage:

        with closing(
            applyParkBranding(
                preparedImage,
                imageConfig
            )
        ) as brandedImage:

            with closing(
                applyWeatherOverlay(
                    brandedImage,
                    weatherData,
                    captureTime,
                    imageConfig
                )
            ) as finalImage:

                encodedData = encodeJpeg(
                    finalImage,
                    imageConfig
                )

    logger.debug(
        "Camera %s image processing completed: "
        "%d bytes in %.3f seconds",
        camera["name"],
        len(encodedData),
        time.monotonic() - startTime
    )

    return encodedData
