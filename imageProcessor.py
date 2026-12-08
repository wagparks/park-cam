"""Transform original camera snapshots into park webcam JPEG images.

Validate source images, apply camera-specific cropping, resize
to configured output dimensions, and convert images to RGB.

Apply optional park branding and weather measurements while
always including the image capture timestamp.

Preserve the existing default 1024 by 768 output dimensions,
branding layout, and JPEG quality for website compatibility.

Resize directly to the configured output dimensions without
automatically preserving the cropped aspect ratio.

Use in-memory buffers and explicitly close intermediate
Pillow images during the processing pipeline.

Individual transformation functions return caller-owned
Pillow images. The complete processing pipeline closes those
images and returns encoded JPEG bytes.

This module does not capture camera snapshots, retrieve
weather observations, modify persistent camera state, or
publish images to AWS.
"""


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
    """Raised when camera image transformation or encoding fails."""

    pass


class ImageConfigurationError(ImageProcessingError):
    """Raised when image processing configuration is invalid."""

    pass


def mergeImageConfiguration(defaults, overrides):

    """Recursively merge image processing configuration.

    Args:
        defaults: Dictionary defining supported configuration fields
            and their default values.
        overrides: Dictionary containing requested overrides.

    Returns:
        A new merged configuration dictionary.

    Raises:
        ImageConfigurationError: If overrides are not a dictionary
            or contain unsupported fields.

    Deep-copy the defaults before applying overrides. Recursively
    merge fields whose default values are dictionaries.

    Reject unknown fields at every merged dictionary level.

    Scalar override values are assigned directly. Their types and
    permitted values are validated by subsequent configuration
    validation.

    This function does not modify the supplied defaults.
    """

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

    """Validate and return configured output image dimensions.

    Args:
        imageConfig: Image processing configuration dictionary.

    Returns:
        A tuple containing output width and height in pixels.

    Raises:
        ImageConfigurationError: If configuration or dimensions
            are invalid.

    Use default dimensions of 1024 by 768 when fields are absent.

    Require each dimension to be an integer between one and
    4096 inclusive. Boolean values are not accepted.

    This function validates dimensions only. It does not enforce
    a particular aspect ratio or validate whether fixed overlay
    positions fit within the selected dimensions.
    """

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

    """Merge and validate image processing configuration.

    Args:
        config: Application configuration dictionary containing
            optional image_processing settings.

    Returns:
        A merged and validated image processing configuration.

    Raises:
        ImageConfigurationError: If supported settings contain
            invalid values or the configured font file is missing.

    Merge configuration recursively with the supported defaults
    and reject unknown image processing fields.

    Validate output dimensions and require integer JPEG quality
    between one and 95 inclusive.

    Require Boolean watermark and weather overlay settings and
    nonempty watermark title and subtitle strings.

    Require a nonempty font path identifying an existing file,
    even when branding and weather measurements are disabled,
    because the capture timestamp is always rendered.

    Font file existence does not establish that Pillow can
    successfully load or render the font.

    The default output is 1024 by 768 pixels with JPEG quality
    90 and the configured DejaVu Sans font.

    The caller is responsible for supplying an application
    configuration dictionary. Unexpected input or filesystem
    errors may propagate separately.
    """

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

    """Validate, crop, resize, and convert a camera snapshot.

    Args:
        imageData: Nonempty bytes containing the original JPEG.
        camera: Validated camera configuration containing source
            dimensions and crop coordinates.
        imageConfig: Validated image processing configuration.

    Returns:
        A new RGB Pillow image owned by the caller.

    Raises:
        ImageProcessingError: If source image data, format,
            dimensions, decoding, or transformation fails with
            a recognized error.

    Require JPEG input matching the configured source dimensions
    and successfully decode the image before transformation.

    Apply the camera-specific crop rectangle and resize directly
    to the configured output dimensions using LANCZOS resampling.

    The resize operation does not automatically preserve aspect
    ratio. This retains compatibility with the existing webcam
    image format.

    Convert the resized image to RGB.

    Explicitly close the source buffer and source, cropped, and
    resized Pillow images during processing.

    The returned image remains open and must be closed by the
    caller. The original JPEG bytes are not modified.

    This function does not apply branding or weather overlays,
    encode the final JPEG, or create temporary image files.

    Invalid caller-supplied configuration and unexpected errors
    may propagate separately.
    """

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

    """Apply the configured park title and subtitle.

    Args:
        image: Prepared Pillow image.
        imageConfig: Validated image processing configuration.

    Returns:
        A new Pillow image owned by the caller.

    Raises:
        ImageProcessingError: If a recognized branding rendering
            error occurs.

    When branding is disabled, return an independent copy of
    the supplied image.

    Otherwise composite a translucent black rectangle over the
    upper-left image area using fixed coordinates (0, 0, 610, 85).

    Render the title in white using a 30-pixel font at (10, 10)
    and the subtitle using a 20-pixel font at (10, 50).

    Use the configured TrueType font and return the branded
    image in RGB mode when branding is enabled.

    Overlay coordinates and font sizes are fixed rather than
    scaled to the configured image dimensions.

    Close intermediate conversion and compositing images.
    Close the result if text rendering fails with an Exception.

    Do not modify or close the supplied image. The caller must
    close the returned image.
    """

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

    """Format weather observations and the image capture timestamp.

    Args:
        weatherData: Normalized weather result containing availability
            status and applicable measurements.
        captureTime: Datetime representing image capture time.
        imageConfig: Validated image processing configuration.

    Returns:
        Multiline display text for the weather and timestamp overlay.

    Format the capture timestamp using abbreviated month, day,
    year, hour, and minute. Preserve the time represented by
    the supplied datetime without timezone conversion.

    When weather display is disabled, return only the capture
    timestamp preceded by two newline characters.

    For fresh observations, display temperature, wind speed,
    wind direction, daily precipitation, and feels-like temperature.

    For stale observations, display temperature and wind information
    with the observation time and an explicit stale indicator.
    Convert the observation timestamp to system-local time.

    For unavailable or other unrecognized weather statuses,
    display a weather temporarily unavailable message.

    Always include the capture timestamp. UV measurements are
    not displayed.

    This function does not retrieve weather or independently
    validate all measurement fields. Invalid caller-supplied
    data may raise formatting or lookup exceptions.
    """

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

    """Render weather text and capture time onto a new image.

    Args:
        image: Prepared or branded Pillow image.
        weatherData: Normalized weather result.
        captureTime: Datetime representing image capture time.
        imageConfig: Validated image processing configuration.

    Returns:
        A new RGB Pillow image owned by the caller.

    Raises:
        ImageProcessingError: If recognized formatting or overlay
            rendering errors occur.

    Format the display text using formatWeatherText.

    Composite a translucent white rectangle using fixed coordinates
    (0, 690, 400, 900). Draw black multiline text at (10, 690)
    using the configured 20-pixel font and four-pixel line spacing.

    The rectangle extends beyond the default 768-pixel image
    height and is clipped by the image boundary.

    Always render the timestamp overlay, even when weather
    measurements are disabled.

    Coordinates and font sizes are fixed. Nondefault output
    dimensions may cause text or overlays to be clipped.

    Close intermediate conversion and compositing images.
    Close the result if text rendering fails with an Exception.

    Do not modify or close the supplied image. The caller must
    close the returned image.
    """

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

    """Encode a Pillow image into in-memory JPEG bytes.

    Args:
        image: Pillow image to encode.
        imageConfig: Validated image processing configuration
            containing the JPEG quality setting.

    Returns:
        Encoded JPEG image bytes.

    Raises:
        ImageProcessingError: If recognized encoding errors occur
            or the result lacks the expected JPEG signature.

    Convert the supplied image to RGB and save it to a BytesIO
    buffer using the configured JPEG quality.

    Check the resulting JPEG signature before returning the bytes.

    Close the temporary RGB image and memory buffer. Do not
    modify or close the supplied image.

    This function does not create an output file or publish data
    to AWS. Complete output JPEG validation is performed separately
    by the publication module when AWS publication is enabled.
    """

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

    """Execute the complete in-memory camera image pipeline.

    Args:
        imageData: Original camera JPEG bytes.
        camera: Validated camera configuration.
        weatherData: Normalized weather result.
        captureTime: Datetime representing image capture time.
        imageConfig: Validated image processing configuration.

    Returns:
        Encoded JPEG bytes ready for subsequent publication.

    Prepare the camera image by validating, cropping, resizing,
    and converting it to RGB.

    Apply configured park branding, then render weather text
    and the capture timestamp.

    Encode the final image using the configured JPEG quality.

    Explicitly close the prepared, branded, and final Pillow
    images using nested resource-management contexts.

    Processing errors propagate to the application orchestrator,
    which records the execution outcome.

    This function assumes configuration has already been validated.
    It does not acquire the application lock, retrieve weather,
    capture camera snapshots, modify persistent state, or publish
    images to AWS.

    No intermediate image files are created by this pipeline.
    """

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
