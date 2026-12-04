import json
import subprocess
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime
import boto3
from getWeather import getWeather
from getSnapshot import getSnapshot
import logging
import time
from parkLogging import setupLogging

logger = logging.getLogger("parkCam.main")

def opaqueBox_on_jpeg(image_path, output_path, box_coords, fill_color):
    # Open the image
    img = Image.open(image_path).convert("RGBA")

    # Create an overlay for drawing
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)


    # Draw the opaque rectangle
    draw.rectangle(box_coords, fill=fill_color)

    # Alpha composite the overlay onto the original image
    combined_img = Image.alpha_composite(img, overlay)

    # Convert to RGB for saving as JPEG
    final_img = combined_img.convert("RGB")

    # Save the modified image
    final_img.save(output_path)

def text_on_jpeg(image_path, text, output_path, font_path, font_size, text_color, position):
    # Writes text on a JPEG image.

    # Args:
    #     image_path: Path to the JPEG image.
    #     text: The text to write.
    #     output_path: Path to save the modified image.
    #     font_path: Path to the font file (optional).  If None, a default font is used.
    #     font_size: Size of the font in points.
    #     text_color: Color of the text as an RGB tuple (e.g., (0, 0, 0) for black).
    #     position: (x, y) coordinates of the text's top-left corner.

    try:
        img = Image.open(image_path)
        draw = ImageDraw.Draw(img)

        if font_path:
            try:
                font = ImageFont.truetype(font_path, font_size)
            except IOError:
                print(f"Could not load font {font_path}. Using default font.")
                font = ImageFont.load_default()
        else:
            font = ImageFont.load_default()
        draw.text(position, text, font=font, fill=text_color)
        img.save(output_path)
    except FileNotFoundError:
        print(f"Error: Image file not found at {image_path}")
    except Exception as e:
        print(f"An error occurred: {e}")


def main():

    startTime = time.monotonic()

    with open("config.json", "r") as file:
        config = json.load(file)

    setupLogging(config)

    logger.info("Starting webcam application")

    environment = config["environment"]
    awsConfig = config["aws"]
    localWebConfig = config["local_web"]

    logger.info("Environment: %s", environment)
    logger.debug("AWS bucket: %s", awsConfig["bucket"])
    logger.debug("AWS profile: %s", awsConfig["profile"])

    if environment not in ("development", "production"):
        raise RuntimeError("Invalid environment")

    if environment == "development":
        if awsConfig["bucket"] != "whitefish-dog-park-cam-dev":
            raise RuntimeError(
                "Invalid development AWS bucket"
            )

        if awsConfig["profile"] != "dogpark-dev":
            raise RuntimeError(
                "Invalid development AWS profile"
            )

        if localWebConfig["enabled"]:
            raise RuntimeError(
                "Local web publishing is disabled in development"
            )
    now = datetime.now()
    picFormattedString = now.strftime("%b-%d-%Y %H:%M")

    with open('lastImage.txt', 'r') as file:
        lastPicDirection = file.readline()

    with open('.webcamData.json', 'r') as file:
        webCamData = json.load(file)

    for webCam in webCamData:
        if webCam["name"] != lastPicDirection:
            picDirection = webCam["name"]
            awsFileName = webCam["awsUploadImageName"]
            with open('lastImage.txt', 'w') as file:
                file.writelines(picDirection)
            break


    logger.info("Selected camera: %s", picDirection)

    logger.debug("Requesting camera snapshot")
    imagePath = getSnapshot(picDirection)
    logger.debug("Camera snapshot function returned: %s", imagePath)

    outputPath = "writeDemo-" + now.strftime("%s") +".jpeg"


    # create opaque top box
    boxCoords = (0, 0, 600, 85)
    fillColor = (0, 0, 0, 128)
    opaqueBox_on_jpeg(imagePath, outputPath, boxCoords, fillColor)

    imagePath = outputPath


    # create opaque bottom box
    boxCoords = (0, 700, 400, 900)
    fillColor = (255, 255, 255, 128)
    opaqueBox_on_jpeg(imagePath, outputPath, boxCoords, fillColor)

    # write text

    text = "Whitefish Montana Dog Park"
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font_size = 30
    text_color = (255, 255, 255)
    position = (10, 10)
    text_on_jpeg(imagePath, text, outputPath, font_path, font_size, text_color, position)

    font_size = 20
    position = (10, 50)
    text = "www.whitefishdogpark.org. Instagram: @whitefishdogpark"
    text_on_jpeg(imagePath, text, outputPath, font_path, font_size, text_color, position)
    font_size = 20
    text_color = (0, 0, 0)
    position = (10, 700)

    logger.debug("Requesting weather station data")

    stationWeatherData = getWeather(config)

    weatherStatus = stationWeatherData["status"]

    logger.info(
        "Weather overlay status: %s",
        weatherStatus
    )

    if weatherStatus == "fresh":

        text = (
            f"Temp: {stationWeatherData['temperature']}F "
            f"Wind: {stationWeatherData['windSpeed']}mph "
            f"{stationWeatherData['windDirection']}\n"
            f"Today's Prec: {stationWeatherData['precToday']}in. "
            f"Feels Like: {stationWeatherData['feelsLike']}F\n"
            f"{picFormattedString}"
        )

    elif weatherStatus == "stale":

        observationTime = datetime.fromtimestamp(
            stationWeatherData["timestamp"]
        ).strftime("%H:%M")

        text = (
            f"Temp: {stationWeatherData['temperature']}F "
            f"Wind: {stationWeatherData['windSpeed']}mph "
            f"{stationWeatherData['windDirection']}\n"
            f"Weather as of {observationTime} (stale)\n"
            f"{picFormattedString}"
        )

        logger.warning(
            "Displaying stale weather observations"
        )

    else:

        text = (
            "Weather temporarily unavailable\n\n"
            f"{picFormattedString}"
        )

        logger.warning(
            "Publishing webcam image without weather observations"
        )
    text_on_jpeg(imagePath, text, outputPath, font_path, font_size, text_color, position)
    logger.debug("Image overlay processing finished")

    # Copy files to local web server

    if localWebConfig["enabled"]:
        webDirectory = localWebConfig["directory"]

        subprocess.run(
            ["sudo", "cp", outputPath, webDirectory + "/"],
            check=True
        )

        subprocess.run(
            [
                "sudo", "ln", "-sfn",
                webDirectory + "/" + outputPath,
                webDirectory + "/writeDemo.jpeg"
            ],
            check=True
        )
    else:
        logger.debug("Local web publishing disabled")

    # Copy files to AWS S3

    if awsConfig["enabled"]:
        session = boto3.Session(
            profile_name=awsConfig["profile"],
            region_name=awsConfig["region"]
        )

        s3 = session.resource("s3")
        s3Bucket = awsConfig["bucket"]

        for objectName in (
            awsFileName,
            "images/currentImage.jpeg"
        ):
            logger.debug("Uploading image: %s", objectName)
            s3.Bucket(s3Bucket).upload_file(
                outputPath,
                objectName,
                ExtraArgs={
                    "ContentType": "image/jpeg"
                }
            )

            logger.info("Uploaded: %s/%s", s3Bucket, objectName)
    else:
        logger.warning("AWS publishing disabled")


    subprocess.run(["rm", outputPath])

    elapsedTime = time.monotonic() - startTime

    logger.info(
        "Execution completed in %.2f seconds",
        elapsedTime
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        logger.error(
            "Application execution failed: %s",
            type(error).__name__
        )
        raise SystemExit(1) from None
