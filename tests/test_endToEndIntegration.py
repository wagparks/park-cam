import io
import json
import logging
import time
import unittest

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from PIL import Image, ImageFont

import genImageToAws

from getSnapshot import CameraCaptureError
from telegramAlerts import AlertKind, DeliveryResult, DeliveryStatus


PROJECT_DIRECTORY = Path(__file__).resolve().parent.parent

DEV_BUCKET = "whitefish-dog-park-cam-dev"
CURRENT_OBJECT = "images/currentImage.jpeg"
EAST_OBJECT = "images/currentImageEast.jpeg"
NORTH_OBJECT = "images/currentImageNorth.jpeg"

EAST_URL = "http://192.0.2.10/cgi-bin/snapshot.cgi"
NORTH_URL = "http://192.0.2.11/cgi-bin/snapshot.cgi"
WEATHER_URL = "https://example.invalid/weather"


class TestEndToEndIntegration(unittest.TestCase):

    def startPatch(self, target, *args, **kwargs):

        patcher = patch(target, *args, **kwargs)
        result = patcher.start()
        self.addCleanup(patcher.stop)

        return result

    def setUp(self):

        self.tempDirectory = TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.baseDirectory = (
            Path(self.tempDirectory.name) / "park-cam-dev"
        )

        self.baseDirectory.mkdir()

        self.runtimeDirectory = (
            self.baseDirectory / "runtime"
        )

        self.runtimeDirectory.mkdir()

        self.statePath = (
            self.runtimeDirectory / "cameraState.json"
        )

        self.weatherCachePath = (
            self.runtimeDirectory / "lastWeather.json"
        )

        self.lockPath = (
            self.runtimeDirectory / "park-cam.lock"
        )

        self.logPath = (
            self.baseDirectory / "logs" / "park-cam.log"
        )

        self.configPath = (
            self.baseDirectory / "config.json"
        )

        self.cameraConfigPath = (
            self.baseDirectory / ".webcamData.json"
        )

        self.config = json.loads(
            (PROJECT_DIRECTORY / "config.example.json")
            .read_text(encoding="utf-8")
        )

        self.cameras = json.loads(
            (PROJECT_DIRECTORY / ".webcamData.example.json")
            .read_text(encoding="utf-8")
        )

        self.config["image_processing"]["font_path"] = (
            str(self.findFont())
        )

        self.config["logging"]["level"] = "DEBUG"

        self.config["aws"]["enabled"] = True
        self.config["weather"]["enabled"] = True

        for camera in self.cameras:

            camera["image"] = {
                "sourceWidth": 640,
                "sourceHeight": 360,
                "crop": [64, 36, 576, 324]
            }

        self.writeConfiguration()

        self.writeJson(
            self.baseDirectory / ".weatherStationData.json",
            {"dataRequestEndPoint": WEATHER_URL}
        )

        for module in (
            "applicationConfig",
            "genImageToAws",
            "cameraState",
            "getWeather"
        ):

            self.startPatch(
                f"{module}.BASE_DIRECTORY",
                self.baseDirectory
            )

        self.startPatch(
            "parkLogging.__file__",
            str(self.baseDirectory / "parkLogging.py")
        )

        self.isolateLogging()

        self.cameraImages = {
            EAST_URL: self.createJpeg((180, 40, 40)),
            NORTH_URL: self.createJpeg((40, 40, 180))
        }

        self.observation = {
            "timestamp": int(time.time()) - 60,
            "air_temperature": 1.8,
            "feels_like": -1.6,
            "wind_direction": 342,
            "wind_avg": 3.3,
            "precip_accum_local_day": 0.0,
            "uv": 0.7
        }

        self.httpRequests = []

        self.mockRequest = self.startPatch(
            "requests.get",
            side_effect=self.dispatchHttp
        )

        self.mockSleep = self.startPatch("time.sleep")

        self.objects = {}
        self.uploads = []

        self.client = MagicMock()
        self.client.put_object.side_effect = self.storeObject

        self.mockSession = self.startPatch("boto3.Session")

        self.mockSession.return_value.client.return_value = (
            self.client
        )

        self.networkGuards = []

        for target in (
            "socket.socket.connect",
            "socket.socket.connect_ex",
            "socket.create_connection",
            "socket.getaddrinfo"
        ):

            guard = self.startPatch(
                target,
                side_effect=AssertionError(
                    "Unexpected external network access"
                )
            )

            self.networkGuards.append(guard)

        self.addCleanup(self.assertNoNetworkAccess)

    def findFont(self):

        candidates = [
            Path.home() / "Library/Fonts/DejaVuSans.ttf",
            Path("/Library/Fonts/DejaVuSans.ttf"),
            Path(
                "/usr/share/fonts/truetype/dejavu/"
                "DejaVuSans.ttf"
            )
        ]

        for candidate in candidates:

            if candidate.is_file():
                return candidate

        try:

            font = ImageFont.truetype(
                "DejaVuSans.ttf",
                20
            )

            candidate = Path(font.path)

            if candidate.is_file():
                return candidate

        except (OSError, AttributeError, TypeError):
            pass

        self.fail("No usable DejaVuSans font found")

    def isolateLogging(self):

        logger = logging.getLogger("parkCam")

        originalHandlers = list(logger.handlers)
        originalLevel = logger.level
        originalPropagate = logger.propagate
        originalDisabled = logger.disabled

        for handler in originalHandlers:
            logger.removeHandler(handler)

        logger.disabled = False

        def restoreLogging():

            for handler in list(logger.handlers):

                logger.removeHandler(handler)
                handler.close()

            for handler in originalHandlers:
                logger.addHandler(handler)

            logger.setLevel(originalLevel)
            logger.propagate = originalPropagate
            logger.disabled = originalDisabled

        self.addCleanup(restoreLogging)

    def assertNoNetworkAccess(self):

        for guard in self.networkGuards:
            guard.assert_not_called()

    def writeJson(self, path, data):

        path.write_text(
            json.dumps(data, indent=4) + "\n",
            encoding="utf-8"
        )

    def writeConfiguration(self):

        self.writeJson(self.configPath, self.config)
        self.writeJson(self.cameraConfigPath, self.cameras)

    def readState(self):

        return json.loads(
            self.statePath.read_text(encoding="utf-8")
        )

    def createJpeg(self, color):

        with io.BytesIO() as buffer:

            with closing(
                Image.new("RGB", (640, 360), color)
            ) as image:

                image.save(
                    buffer,
                    format="JPEG",
                    quality=95
                )

            return buffer.getvalue()

    def dispatchHttp(self, url, **kwargs):

        self.httpRequests.append(url)

        response = MagicMock()
        response.status_code = 200

        response.__enter__.return_value = response
        response.__exit__.return_value = False

        if url in self.cameraImages:

            self.assertFalse(kwargs["allow_redirects"])
            self.assertEqual(kwargs["timeout"], (5, 10))

            response.content = self.cameraImages[url]

        elif url == WEATHER_URL:

            self.assertFalse(kwargs["allow_redirects"])
            self.assertEqual(kwargs["timeout"], (5, 10))

            response.json.return_value = {
                "obs": [self.observation.copy()]
            }

        else:

            self.fail(f"Unexpected HTTP request: {url}")

        return response

    def storeObject(self, *, Bucket, Key, Body, ContentType):

        self.assertEqual(Bucket, DEV_BUCKET)
        self.assertEqual(ContentType, "image/jpeg")
        self.assertIsInstance(Body, bytes)

        self.objects[Key] = Body
        self.uploads.append(Key)

        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def assertImageColor(self, objectName, expectedColor):

        with io.BytesIO(self.objects[objectName]) as buffer:

            with closing(Image.open(buffer)) as image:

                image.load()

                self.assertEqual(image.format, "JPEG")
                self.assertEqual(image.size, (1024, 768))
                self.assertEqual(image.mode, "RGB")

                pixel = image.getpixel((512, 384))

                for actual, expected in zip(
                    pixel,
                    expectedColor
                ):

                    self.assertLessEqual(
                        abs(actual - expected),
                        8
                    )

    def assertRuntimeFiles(self):

        self.assertTrue(self.statePath.is_file())
        self.assertTrue(self.lockPath.is_file())
        self.assertTrue(self.logPath.is_file())

        self.assertEqual(
            list(self.runtimeDirectory.glob("*.tmp")),
            []
        )

        self.assertEqual(
            list(self.baseDirectory.rglob("*.jpg")),
            []
        )

        self.assertEqual(
            list(self.baseDirectory.rglob("*.jpeg")),
            []
        )

    def test_successful_east_execution(self):

        genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL, WEATHER_URL]
        )

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT]
        )

        self.assertEqual(
            self.objects[EAST_OBJECT],
            self.objects[CURRENT_OBJECT]
        )

        self.assertImageColor(
            EAST_OBJECT,
            (180, 40, 40)
        )

        self.mockSession.assert_called_once_with(
            profile_name="dogpark-dev",
            region_name="us-east-2"
        )

        self.client.close.assert_called_once()
        self.mockSleep.assert_not_called()

        state = self.readState()

        self.assertEqual(state["lastAttemptedCamera"], "east")
        self.assertEqual(state["lastSuccessfulCamera"], "east")
        self.assertEqual(state["lastAwsSuccessfulCamera"], "east")

        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["totalFailures"], 0)
        self.assertIsNotNone(east["lastAwsSuccess"])

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "never_attempted"
        )

        weather = json.loads(
            self.weatherCachePath.read_text(
                encoding="utf-8"
            )
        )

        self.assertEqual(weather["temperature"], 35.0)
        self.assertEqual(weather["windDirection"], "NNW")

        self.assertRuntimeFiles()

    def test_successful_camera_rotation(self):

        genImageToAws.main()

        originalEast = self.objects[EAST_OBJECT]

        genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [
                EAST_URL,
                WEATHER_URL,
                NORTH_URL,
                WEATHER_URL
            ]
        )

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT,
                CURRENT_OBJECT,
                NORTH_OBJECT,
                CURRENT_OBJECT
            ]
        )

        self.assertEqual(
            self.objects[EAST_OBJECT],
            originalEast
        )

        self.assertEqual(
            self.objects[NORTH_OBJECT],
            self.objects[CURRENT_OBJECT]
        )

        self.assertImageColor(
            EAST_OBJECT,
            (180, 40, 40)
        )

        self.assertImageColor(
            NORTH_OBJECT,
            (40, 40, 180)
        )

        state = self.readState()

        self.assertEqual(state["lastAttemptedCamera"], "north")
        self.assertEqual(state["lastSuccessfulCamera"], "north")
        self.assertEqual(state["lastAwsSuccessfulCamera"], "north")

        for camera in ("east", "north"):

            statistics = state["cameras"][camera]

            self.assertEqual(statistics["status"], "success")
            self.assertEqual(statistics["totalAttempts"], 1)
            self.assertEqual(statistics["totalSuccesses"], 1)

        self.assertEqual(self.client.close.call_count, 2)

        self.assertRuntimeFiles()

    def test_aws_disabled(self):

        self.config["aws"]["enabled"] = False
        self.writeConfiguration()

        genImageToAws.main()

        self.mockSession.assert_not_called()
        self.client.put_object.assert_not_called()

        self.assertEqual(self.objects, {})

        self.assertEqual(
            self.httpRequests,
            [EAST_URL, WEATHER_URL]
        )

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertIsNone(east["lastAwsSuccess"])
        self.assertIsNone(state["lastAwsSuccessfulCamera"])

        self.assertRuntimeFiles()

    def test_weather_disabled(self):

        self.config["weather"]["enabled"] = False
        self.writeConfiguration()

        genImageToAws.main()

        self.assertEqual(self.httpRequests, [EAST_URL])

        self.assertFalse(self.weatherCachePath.exists())

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT]
        )

        self.assertImageColor(
            EAST_OBJECT,
            (180, 40, 40)
        )

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "success"
        )

        self.assertRuntimeFiles()


    def addPondCamera(self):

        from copy import deepcopy

        camera = deepcopy(self.cameras[0])

        camera.update({
            "name": "pond",
            "enabled": True,
            "ipAddress": "192.0.2.12",
            "awsUploadImageName":
                "images/currentImagePond.jpeg"
        })

        self.cameras.append(camera)

        self.cameraImages[
            "http://192.0.2.12/cgi-bin/snapshot.cgi"
        ] = self.createJpeg((40, 180, 40))

        self.writeConfiguration()

    def test_rotation_wraparound(self):

        for _ in range(3):
            genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [
                EAST_URL, WEATHER_URL,
                NORTH_URL, WEATHER_URL,
                EAST_URL, WEATHER_URL
            ]
        )

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT, CURRENT_OBJECT,
                NORTH_OBJECT, CURRENT_OBJECT,
                EAST_OBJECT, CURRENT_OBJECT
            ]
        )

        state = self.readState()

        self.assertEqual(
            state["lastAttemptedCamera"],
            "east"
        )

        self.assertEqual(
            state["cameras"]["east"]["totalSuccesses"],
            2
        )

        self.assertEqual(
            state["cameras"]["north"]["totalSuccesses"],
            1
        )

        self.assertEqual(
            self.objects[CURRENT_OBJECT],
            self.objects[EAST_OBJECT]
        )

        self.assertRuntimeFiles()

    def test_single_camera_rotation(self):

        self.cameras = [self.cameras[0]]
        self.writeConfiguration()

        for _ in range(3):
            genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL, WEATHER_URL] * 3
        )

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT] * 3
        )

        state = self.readState()

        self.assertEqual(
            set(state["cameras"]),
            {"east"}
        )

        east = state["cameras"]["east"]

        self.assertEqual(east["totalAttempts"], 3)
        self.assertEqual(east["totalSuccesses"], 3)
        self.assertEqual(east["totalFailures"], 0)

        self.assertNotIn(NORTH_OBJECT, self.objects)

        self.assertRuntimeFiles()

    def test_three_camera_rotation(self):

        self.addPondCamera()

        pondUrl = (
            "http://192.0.2.12/cgi-bin/snapshot.cgi"
        )

        pondObject = "images/currentImagePond.jpeg"

        for _ in range(4):
            genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [
                EAST_URL, WEATHER_URL,
                NORTH_URL, WEATHER_URL,
                pondUrl, WEATHER_URL,
                EAST_URL, WEATHER_URL
            ]
        )

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT, CURRENT_OBJECT,
                NORTH_OBJECT, CURRENT_OBJECT,
                pondObject, CURRENT_OBJECT,
                EAST_OBJECT, CURRENT_OBJECT
            ]
        )

        self.assertImageColor(
            EAST_OBJECT,
            (180, 40, 40)
        )

        self.assertImageColor(
            NORTH_OBJECT,
            (40, 40, 180)
        )

        self.assertImageColor(
            pondObject,
            (40, 180, 40)
        )

        state = self.readState()

        self.assertEqual(
            state["lastAttemptedCamera"],
            "east"
        )

        for name, expected in (
            ("east", 2),
            ("north", 1),
            ("pond", 1)
        ):

            statistics = state["cameras"][name]

            self.assertEqual(
                statistics["totalAttempts"],
                expected
            )

            self.assertEqual(
                statistics["totalSuccesses"],
                expected
            )

            self.assertEqual(
                statistics["totalFailures"],
                0
            )

        self.assertRuntimeFiles()

    def test_disabled_camera_skipped(self):

        self.cameras[1]["enabled"] = False
        self.writeConfiguration()

        for _ in range(3):
            genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL, WEATHER_URL] * 3
        )

        self.assertNotIn(NORTH_OBJECT, self.objects)

        state = self.readState()

        north = state["cameras"]["north"]

        self.assertEqual(
            north["status"],
            "never_attempted"
        )

        self.assertEqual(north["totalAttempts"], 0)

        self.assertEqual(
            state["cameras"]["east"]["totalSuccesses"],
            3
        )

        self.assertRuntimeFiles()

    def test_new_camera_added_to_existing_rotation(self):

        genImageToAws.main()
        genImageToAws.main()

        originalEast = self.objects[EAST_OBJECT]
        originalNorth = self.objects[NORTH_OBJECT]

        self.addPondCamera()

        genImageToAws.main()

        pondObject = "images/currentImagePond.jpeg"

        state = self.readState()

        self.assertEqual(
            state["lastAttemptedCamera"],
            "pond"
        )

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "pond"
        )

        self.assertEqual(
            self.objects[EAST_OBJECT],
            originalEast
        )

        self.assertEqual(
            self.objects[NORTH_OBJECT],
            originalNorth
        )

        self.assertEqual(
            self.objects[CURRENT_OBJECT],
            self.objects[pondObject]
        )

        self.assertImageColor(
            pondObject,
            (40, 180, 40)
        )

        for name in ("east", "north", "pond"):

            self.assertEqual(
                state["cameras"][name]["totalSuccesses"],
                1
            )

        self.assertRuntimeFiles()

    def test_removed_camera_history_preserved(self):

        genImageToAws.main()
        genImageToAws.main()

        previousState = self.readState()
        originalNorth = self.objects[NORTH_OBJECT]

        self.cameras = [self.cameras[0]]
        self.writeConfiguration()

        genImageToAws.main()

        state = self.readState()

        self.assertEqual(
            state["lastAttemptedCamera"],
            "east"
        )

        self.assertEqual(
            state["cameras"]["north"],
            previousState["cameras"]["north"]
        )

        self.assertEqual(
            state["cameras"]["east"]["totalSuccesses"],
            2
        )

        self.assertEqual(
            self.objects[NORTH_OBJECT],
            originalNorth
        )

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT, CURRENT_OBJECT,
                NORTH_OBJECT, CURRENT_OBJECT,
                EAST_OBJECT, CURRENT_OBJECT
            ]
        )

        self.assertRuntimeFiles()

    def test_legacy_rotation_migration(self):

        legacyPath = (
            self.baseDirectory / "lastImage.txt"
        )

        legacyPath.write_text(
            "east",
            encoding="utf-8"
        )

        self.assertFalse(self.statePath.exists())

        genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [NORTH_URL, WEATHER_URL]
        )

        self.assertEqual(
            self.uploads,
            [NORTH_OBJECT, CURRENT_OBJECT]
        )

        state = self.readState()

        self.assertEqual(
            state["lastAttemptedCamera"],
            "north"
        )

        self.assertEqual(
            state["cameras"]["east"]["totalAttempts"],
            0
        )

        self.assertEqual(
            state["cameras"]["north"]["totalSuccesses"],
            1
        )

        self.assertEqual(
            legacyPath.read_text(encoding="utf-8"),
            "east"
        )

        self.assertRuntimeFiles()


    def simulateTimeout(self, targetUrl, failures=None):

        import requests

        remaining = failures

        def dispatch(url, **kwargs):

            nonlocal remaining

            if url == targetUrl and (
                remaining is None or remaining > 0
            ):

                self.httpRequests.append(url)

                if remaining is not None:
                    remaining -= 1

                raise requests.exceptions.ReadTimeout(
                    "Simulated service timeout"
                )

            return self.dispatchHttp(url, **kwargs)

        self.mockRequest.side_effect = dispatch

    def restoreHttp(self):

        self.mockRequest.side_effect = self.dispatchHttp

    def test_camera_timeout_then_success(self):

        self.simulateTimeout(EAST_URL, failures=1)

        genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL, EAST_URL, WEATHER_URL]
        )

        self.mockSleep.assert_called_once_with(2)

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT]
        )

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["totalFailures"], 0)

        self.assertRuntimeFiles()

    def test_persistent_camera_timeout(self):

        from getSnapshot import CameraCaptureError

        self.simulateTimeout(EAST_URL)

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL] * 3
        )

        self.assertEqual(self.mockSleep.call_count, 2)

        self.mockSession.assert_not_called()
        self.client.put_object.assert_not_called()

        self.assertFalse(self.weatherCachePath.exists())
        self.assertEqual(self.objects, {})

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(state["lastAttemptedCamera"], "east")
        self.assertIsNone(state["lastSuccessfulCamera"])
        self.assertIsNone(state["lastAwsSuccessfulCamera"])

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["consecutiveFailures"], 1)
        self.assertEqual(east["lastError"], "CameraCaptureError")

        self.assertRuntimeFiles()

    def test_invalid_camera_jpeg(self):

        from getSnapshot import CameraCaptureError

        self.cameraImages[EAST_URL] = (
            bytes.fromhex("FFD8FF") + b"corrupt image"
        )

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL] * 3
        )

        self.mockSession.assert_not_called()

        self.assertEqual(self.uploads, [])

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)

        self.assertRuntimeFiles()

    def test_failed_camera_advances_rotation(self):

        from getSnapshot import CameraCaptureError

        self.simulateTimeout(EAST_URL)

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL] * 3 + [NORTH_URL, WEATHER_URL]
        )

        self.assertEqual(
            self.uploads,
            [NORTH_OBJECT, CURRENT_OBJECT]
        )

        self.assertNotIn(EAST_OBJECT, self.objects)

        self.assertImageColor(
            NORTH_OBJECT,
            (40, 40, 180)
        )

        state = self.readState()

        self.assertEqual(state["lastAttemptedCamera"], "north")
        self.assertEqual(state["lastSuccessfulCamera"], "north")
        self.assertEqual(state["lastAwsSuccessfulCamera"], "north")

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "failure"
        )

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )

        self.assertRuntimeFiles()

    def test_camera_recovers_after_failure(self):

        from getSnapshot import CameraCaptureError

        self.simulateTimeout(EAST_URL)

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        genImageToAws.main()

        self.restoreHttp()

        genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalAttempts"], 2)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["consecutiveFailures"], 0)
        self.assertIsNone(east["lastError"])
        self.assertIsNotNone(east["lastAwsSuccess"])

        self.assertEqual(state["lastSuccessfulCamera"], "east")
        self.assertEqual(state["lastAwsSuccessfulCamera"], "east")

        self.assertEqual(
            self.objects[CURRENT_OBJECT],
            self.objects[EAST_OBJECT]
        )

        self.assertRuntimeFiles()

    def runWithTelegram(self, sender):
        """Inject a simulated sender while retaining the normal lock and cycle."""
        process = genImageToAws.processWebcam

        def run(config):
            config["telegram"]["enabled"] = True
            process(config, telegramSender=sender)

        with patch.object(genImageToAws, "processWebcam", side_effect=run):
            genImageToAws.main()

    def test_telegram_failure_and_recovery_persist_across_cycles(self):
        """Read the durable attempt record from inside each simulated send."""
        sender = MagicMock()

        def send(name, kind):
            statistics = self.readState()["cameras"][name]
            self.assertEqual(statistics["telegramAlert"]["kind"], kind.value)
            self.assertEqual(statistics["telegramAlert"]["status"], "uncertain")
            return DeliveryResult(DeliveryStatus.CONFIRMED)

        sender.side_effect = send
        self.simulateTimeout(EAST_URL)
        with self.assertRaises(CameraCaptureError):
            self.runWithTelegram(sender)

        self.runWithTelegram(sender)
        sender.assert_not_called()
        with self.assertRaises(CameraCaptureError):
            self.runWithTelegram(sender)

        sender.assert_called_once_with("east", AlertKind.FAILURE)
        self.assertEqual(
            self.readState()["cameras"]["east"]["telegramAlert"]["status"],
            "confirmed",
        )

        self.restoreHttp()
        self.runWithTelegram(sender)
        self.runWithTelegram(sender)
        self.runWithTelegram(sender)

        self.assertEqual(
            [call.args for call in sender.call_args_list],
            [("east", AlertKind.FAILURE), ("east", AlertKind.RECOVERY)],
        )
        self.assertEqual(
            self.readState()["cameras"]["east"]["telegramAlert"]["status"],
            "confirmed",
        )

    def test_telegram_opt_in_uses_sender_from_normal_entry_point(self):
        """Load private settings and route the resulting alert to the sender."""
        self.config["telegram"] = {
            "enabled": True,
            "bot_token": "123:dummy_token",
            "chat_id": -100123,
            "failure_threshold": 1,
        }
        self.writeConfiguration()
        self.simulateTimeout(EAST_URL)
        with patch.object(
            genImageToAws, "send_telegram_alert",
            return_value=DeliveryResult(DeliveryStatus.CONFIRMED),
        ) as send:
            with self.assertRaises(CameraCaptureError):
                genImageToAws.main()
        send.assert_called_once_with(
            "east", AlertKind.FAILURE,
            environment="development",
            bot_token="123:dummy_token", chat_id=-100123
        )

    def test_telegram_timeout_preserves_successful_aws_publication(self):
        """An uncertain send during a successful cycle remains nonfatal."""
        self.simulateTimeout(EAST_URL)
        sender = MagicMock(
            return_value=DeliveryResult(DeliveryStatus.RETRYABLE)
        )
        with self.assertRaises(CameraCaptureError):
            self.runWithTelegram(sender)

        self.runWithTelegram(sender)
        with self.assertRaises(CameraCaptureError):
            self.runWithTelegram(sender)

        sender.side_effect = TimeoutError
        self.runWithTelegram(sender)
        state = self.readState()["cameras"]
        self.assertEqual(state["north"]["status"], "success")
        self.assertEqual(self.uploads[-2:], [NORTH_OBJECT, CURRENT_OBJECT])
        self.assertEqual(state["east"]["telegramAlert"]["status"], "uncertain")

        with self.assertRaises(CameraCaptureError):
            self.runWithTelegram(sender)

        self.assertEqual(sender.call_count, 2)

    def test_telegram_write_error_preserves_successful_aws_publication(self):
        """Failure to persist an alert attempt prevents the send."""
        self.simulateTimeout(EAST_URL)
        sender = MagicMock(
            return_value=DeliveryResult(DeliveryStatus.RETRYABLE)
        )
        with self.assertRaises(CameraCaptureError):
            self.runWithTelegram(sender)

        self.runWithTelegram(sender)
        with self.assertRaises(CameraCaptureError):
            self.runWithTelegram(sender)

        save = genImageToAws.saveCameraState

        def failAlertWrite(state, path):
            alert = state["cameras"]["east"]["telegramAlert"]
            if alert["status"] == "uncertain":
                raise OSError("simulated alert write failure")
            save(state, path)

        with patch.object(genImageToAws, "saveCameraState", side_effect=failAlertWrite):
            self.runWithTelegram(sender)

        state = self.readState()["cameras"]
        self.assertEqual(state["north"]["status"], "success")
        self.assertEqual(self.uploads[-2:], [NORTH_OBJECT, CURRENT_OBJECT])
        self.assertEqual(state["east"]["telegramAlert"]["status"], "retryable")
        sender.assert_called_once_with("east", AlertKind.FAILURE)

    def test_weather_outage_with_valid_cache(self):

        genImageToAws.main()

        originalCache = self.weatherCachePath.read_bytes()

        self.simulateTimeout(WEATHER_URL)

        genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [
                EAST_URL, WEATHER_URL,
                NORTH_URL,
                WEATHER_URL, WEATHER_URL, WEATHER_URL
            ]
        )

        self.assertEqual(self.mockSleep.call_count, 2)

        self.assertEqual(
            self.weatherCachePath.read_bytes(),
            originalCache
        )

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT, CURRENT_OBJECT,
                NORTH_OBJECT, CURRENT_OBJECT
            ]
        )

        state = self.readState()

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "north"
        )

        self.assertImageColor(
            NORTH_OBJECT,
            (40, 40, 180)
        )

        self.assertRuntimeFiles()

    def test_weather_outage_without_cache(self):

        self.simulateTimeout(WEATHER_URL)

        genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL] + [WEATHER_URL] * 3
        )

        self.assertFalse(self.weatherCachePath.exists())

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT]
        )

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalFailures"], 0)

        self.assertImageColor(
            EAST_OBJECT,
            (180, 40, 40)
        )

        self.assertRuntimeFiles()

    def test_weather_recovers_after_outage(self):

        self.simulateTimeout(WEATHER_URL)

        genImageToAws.main()

        self.assertFalse(self.weatherCachePath.exists())

        self.restoreHttp()

        self.observation["air_temperature"] = 10.0

        genImageToAws.main()

        self.assertTrue(self.weatherCachePath.exists())

        weather = json.loads(
            self.weatherCachePath.read_text(
                encoding="utf-8"
            )
        )

        self.assertEqual(weather["temperature"], 50.0)

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT, CURRENT_OBJECT,
                NORTH_OBJECT, CURRENT_OBJECT
            ]
        )

        state = self.readState()

        for name in ("east", "north"):

            statistics = state["cameras"][name]

            self.assertEqual(statistics["status"], "success")
            self.assertEqual(statistics["totalSuccesses"], 1)
            self.assertEqual(statistics["totalFailures"], 0)

        self.assertRuntimeFiles()


    def simulateAwsFailure(
        self,
        objectName=None,
        failures=None,
        errorCode="ServiceUnavailable",
        httpStatus=503
    ):

        from botocore.exceptions import ClientError

        remaining = failures

        def upload(**kwargs):

            nonlocal remaining

            matches = (
                objectName is None
                or kwargs["Key"] == objectName
            )

            if matches and (
                remaining is None or remaining > 0
            ):

                self.assertEqual(
                    kwargs["Bucket"],
                    DEV_BUCKET
                )

                if remaining is not None:
                    remaining -= 1

                raise ClientError(
                    {
                        "Error": {
                            "Code": errorCode,
                            "Message": "Simulated AWS failure"
                        },
                        "ResponseMetadata": {
                            "HTTPStatusCode": httpStatus
                        }
                    },
                    "PutObject"
                )

            return self.storeObject(**kwargs)

        self.client.put_object.side_effect = upload

    def restoreAws(self):

        self.client.put_object.side_effect = (
            self.storeObject
        )

    def awsAttemptedKeys(self):

        return [
            attempt.kwargs["Key"]
            for attempt in
            self.client.put_object.call_args_list
        ]

    def test_aws_timeout_then_success(self):

        from unittest.mock import call

        self.simulateAwsFailure(
            objectName=EAST_OBJECT,
            failures=1,
            errorCode="RequestTimeout",
            httpStatus=408
        )

        genImageToAws.main()

        self.assertEqual(
            self.awsAttemptedKeys(),
            [
                EAST_OBJECT,
                EAST_OBJECT,
                CURRENT_OBJECT
            ]
        )

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT]
        )

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2)]
        )

        self.client.close.assert_called_once()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["totalFailures"], 0)

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "east"
        )

        self.assertEqual(
            self.objects[EAST_OBJECT],
            self.objects[CURRENT_OBJECT]
        )

        self.assertRuntimeFiles()

    def test_persistent_aws_failure(self):

        from unittest.mock import call
        from publishToAws import AwsPublishingError

        self.simulateAwsFailure()

        with self.assertRaises(AwsPublishingError) as error:
            genImageToAws.main()

        self.assertEqual(
            error.exception.uploadedObjects,
            ()
        )

        self.assertEqual(
            self.awsAttemptedKeys(),
            [EAST_OBJECT] * 3
        )

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4)]
        )

        self.assertEqual(self.objects, {})
        self.assertEqual(self.uploads, [])

        self.client.close.assert_called_once()

        self.assertTrue(self.weatherCachePath.exists())

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["consecutiveFailures"], 1)
        self.assertEqual(east["lastError"], "AwsPublishingError")

        self.assertIsNone(state["lastSuccessfulCamera"])
        self.assertIsNone(state["lastAwsSuccessfulCamera"])

        self.assertRuntimeFiles()

    def test_aws_access_denied_not_retried(self):

        from publishToAws import AwsPublishingError

        self.simulateAwsFailure(
            errorCode="AccessDenied",
            httpStatus=403
        )

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        self.assertEqual(
            self.awsAttemptedKeys(),
            [EAST_OBJECT]
        )

        self.mockSleep.assert_not_called()
        self.client.close.assert_called_once()

        self.assertEqual(self.objects, {})

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalFailures"], 1)

        self.assertRuntimeFiles()

    def test_partial_aws_publication(self):

        from unittest.mock import call
        from publishToAws import AwsPublishingError

        self.simulateAwsFailure(
            objectName=CURRENT_OBJECT
        )

        with self.assertRaises(AwsPublishingError) as error:
            genImageToAws.main()

        self.assertEqual(
            error.exception.uploadedObjects,
            (EAST_OBJECT,)
        )

        self.assertEqual(
            self.awsAttemptedKeys(),
            [EAST_OBJECT] + [CURRENT_OBJECT] * 3
        )

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4)]
        )

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT]
        )

        self.assertIn(EAST_OBJECT, self.objects)
        self.assertNotIn(CURRENT_OBJECT, self.objects)

        self.assertImageColor(
            EAST_OBJECT,
            (180, 40, 40)
        )

        self.client.close.assert_called_once()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "partial_failure")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["consecutiveFailures"], 1)

        self.assertIsNone(east["lastAwsSuccess"])
        self.assertIsNone(state["lastAwsSuccessfulCamera"])
        self.assertIsNone(state["lastSuccessfulCamera"])

        self.assertRuntimeFiles()

    def test_aws_failure_advances_rotation(self):

        from publishToAws import AwsPublishingError

        self.simulateAwsFailure(
            objectName=EAST_OBJECT
        )

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        genImageToAws.main()

        self.assertEqual(
            self.awsAttemptedKeys(),
            [EAST_OBJECT] * 3
            + [NORTH_OBJECT, CURRENT_OBJECT]
        )

        self.assertEqual(
            self.uploads,
            [NORTH_OBJECT, CURRENT_OBJECT]
        )

        state = self.readState()

        self.assertEqual(
            state["lastAttemptedCamera"],
            "north"
        )

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "north"
        )

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "failure"
        )

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )

        self.assertEqual(
            self.client.close.call_count,
            2
        )

        self.assertRuntimeFiles()

    def test_aws_recovers_after_partial_failure(self):

        from publishToAws import AwsPublishingError

        self.simulateAwsFailure(
            objectName=CURRENT_OBJECT
        )

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        self.restoreAws()

        genImageToAws.main()
        genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]
        north = state["cameras"]["north"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalAttempts"], 2)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["consecutiveFailures"], 0)
        self.assertIsNone(east["lastError"])
        self.assertIsNotNone(east["lastAwsSuccess"])

        self.assertEqual(north["status"], "success")

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "east"
        )

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT,
                NORTH_OBJECT, CURRENT_OBJECT,
                EAST_OBJECT, CURRENT_OBJECT
            ]
        )

        self.assertEqual(
            self.objects[CURRENT_OBJECT],
            self.objects[EAST_OBJECT]
        )

        self.assertEqual(
            self.client.close.call_count,
            3
        )

        self.assertRuntimeFiles()

    def test_aws_outage_preserves_existing_images(self):

        from publishToAws import AwsPublishingError

        genImageToAws.main()
        genImageToAws.main()

        previousObjects = self.objects.copy()
        previousState = self.readState()

        self.cameraImages[EAST_URL] = (
            self.createJpeg((180, 180, 40))
        )

        self.simulateAwsFailure()

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        self.assertEqual(
            self.objects,
            previousObjects
        )

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT, CURRENT_OBJECT,
                NORTH_OBJECT, CURRENT_OBJECT
            ]
        )

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalAttempts"], 2)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["totalFailures"], 1)

        self.assertEqual(
            east["lastSuccess"],
            previousState["cameras"]["east"]["lastSuccess"]
        )

        self.assertEqual(
            east["lastAwsSuccess"],
            previousState["cameras"]["east"]["lastAwsSuccess"]
        )

        self.assertEqual(
            state["lastAttemptedCamera"],
            "east"
        )

        self.assertEqual(
            state["lastSuccessfulCamera"],
            "north"
        )

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "north"
        )

        self.assertEqual(
            state["cameras"]["north"],
            previousState["cameras"]["north"]
        )

        self.assertRuntimeFiles()


    def interruptCameraAcquisition(self):

        def dispatch(url, **kwargs):

            if url == EAST_URL:

                self.httpRequests.append(url)

                raise KeyboardInterrupt(
                    "Simulated execution interruption"
                )

            return self.dispatchHttp(url, **kwargs)

        self.mockRequest.side_effect = dispatch

    def test_interrupted_camera_acquisition(self):

        self.interruptCameraAcquisition()

        with self.assertRaises(KeyboardInterrupt):
            genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL]
        )

        self.mockSession.assert_not_called()
        self.mockSleep.assert_not_called()

        self.assertFalse(self.weatherCachePath.exists())

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(
            state["lastAttemptedCamera"],
            "east"
        )

        self.assertEqual(east["status"], "in_progress")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["totalFailures"], 0)

        self.assertIsNone(state["lastSuccessfulCamera"])
        self.assertIsNone(state["lastAwsSuccessfulCamera"])

        self.assertRuntimeFiles()

    def test_recovery_after_interrupted_acquisition(self):

        self.interruptCameraAcquisition()

        with self.assertRaises(KeyboardInterrupt):
            genImageToAws.main()

        self.restoreHttp()

        genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]
        north = state["cameras"]["north"]

        self.assertEqual(east["status"], "interrupted")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["consecutiveFailures"], 1)

        self.assertEqual(
            east["lastError"],
            "InterruptedExecution"
        )

        self.assertEqual(north["status"], "success")

        self.assertEqual(
            state["lastAttemptedCamera"],
            "north"
        )

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "north"
        )

        self.assertEqual(
            self.uploads,
            [NORTH_OBJECT, CURRENT_OBJECT]
        )

        genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalAttempts"], 2)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["consecutiveFailures"], 0)
        self.assertIsNone(east["lastError"])

        self.assertEqual(
            self.uploads,
            [
                NORTH_OBJECT, CURRENT_OBJECT,
                EAST_OBJECT, CURRENT_OBJECT
            ]
        )

        self.assertRuntimeFiles()

    def test_recovery_after_interrupted_aws_publication(self):

        def upload(**kwargs):

            if kwargs["Key"] == CURRENT_OBJECT:

                raise KeyboardInterrupt(
                    "Simulated interruption during upload"
                )

            return self.storeObject(**kwargs)

        self.client.put_object.side_effect = upload

        with self.assertRaises(KeyboardInterrupt):
            genImageToAws.main()

        self.client.close.assert_called_once()

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT]
        )

        self.assertNotIn(CURRENT_OBJECT, self.objects)

        originalEast = self.objects[EAST_OBJECT]

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "in_progress"
        )

        self.assertIsNone(state["lastAwsSuccessfulCamera"])

        self.restoreAws()

        genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "interrupted")
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "north"
        )

        self.assertEqual(
            self.objects[EAST_OBJECT],
            originalEast
        )

        self.assertEqual(
            self.objects[CURRENT_OBJECT],
            self.objects[NORTH_OBJECT]
        )

        self.assertEqual(
            self.uploads,
            [
                EAST_OBJECT,
                NORTH_OBJECT, CURRENT_OBJECT
            ]
        )

        self.assertEqual(
            self.client.close.call_count,
            2
        )

        self.assertRuntimeFiles()

    def test_corrupted_state_recovery(self):

        genImageToAws.main()

        corruptedData = b'{"version": 1, broken JSON'

        self.statePath.write_bytes(corruptedData)

        self.httpRequests.clear()
        self.uploads.clear()

        genImageToAws.main()

        backups = list(
            self.runtimeDirectory.glob(
                "cameraState.json.corrupt.*"
            )
        )

        self.assertEqual(len(backups), 1)

        self.assertEqual(
            backups[0].read_bytes(),
            corruptedData
        )

        self.assertEqual(
            self.httpRequests,
            [EAST_URL, WEATHER_URL]
        )

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT]
        )

        state = self.readState()

        self.assertEqual(state["version"], 1)

        self.assertEqual(
            state["cameras"]["east"]["totalAttempts"],
            1
        )

        self.assertEqual(
            state["cameras"]["east"]["totalSuccesses"],
            1
        )

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "never_attempted"
        )

        self.assertRuntimeFiles()

    def test_unsupported_state_version_preserved(self):

        from cameraState import CameraStateVersionError

        genImageToAws.main()

        state = self.readState()
        state["version"] = 999

        self.writeJson(self.statePath, state)

        originalState = self.statePath.read_bytes()
        originalObjects = self.objects.copy()

        self.httpRequests.clear()
        self.uploads.clear()

        self.mockSession.reset_mock()
        self.client.put_object.reset_mock()

        with self.assertRaises(CameraStateVersionError):
            genImageToAws.main()

        self.assertEqual(
            self.statePath.read_bytes(),
            originalState
        )

        self.assertEqual(
            self.objects,
            originalObjects
        )

        self.assertEqual(self.httpRequests, [])
        self.assertEqual(self.uploads, [])

        self.mockSession.assert_not_called()
        self.client.put_object.assert_not_called()

        self.assertEqual(
            list(
                self.runtimeDirectory.glob(
                    "cameraState.json.corrupt.*"
                )
            ),
            []
        )

        self.assertRuntimeFiles()

    def test_orphaned_temporary_files_recovered(self):

        orphanedState = (
            self.runtimeDirectory
            / ".cameraState.json.interrupted.tmp"
        )

        orphanedWeather = (
            self.runtimeDirectory
            / ".lastWeather.json.interrupted.tmp"
        )

        unrelatedFile = (
            self.runtimeDirectory / "keep-me.txt"
        )

        orphanedState.write_text(
            "incomplete state",
            encoding="utf-8"
        )

        orphanedWeather.write_text(
            "incomplete weather",
            encoding="utf-8"
        )

        unrelatedFile.write_text(
            "unrelated runtime file",
            encoding="utf-8"
        )

        genImageToAws.main()

        self.assertFalse(orphanedState.exists())
        self.assertFalse(orphanedWeather.exists())

        self.assertEqual(
            unrelatedFile.read_text(encoding="utf-8"),
            "unrelated runtime file"
        )

        self.assertTrue(self.weatherCachePath.exists())

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT]
        )

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "success"
        )

        self.assertRuntimeFiles()


    def acquireTestLock(self):

        from parkLock import applicationLock

        return applicationLock({
            "locking": {
                "enabled": True,
                "lock_file": str(self.lockPath)
            }
        })

    def assertLockAvailable(self):

        with self.acquireTestLock() as acquired:
            self.assertTrue(acquired)

    def test_existing_lock_prevents_execution(self):

        genImageToAws.main()

        previousState = self.statePath.read_bytes()
        previousCache = self.weatherCachePath.read_bytes()
        previousObjects = self.objects.copy()
        previousRequests = self.httpRequests.copy()
        previousUploads = self.uploads.copy()

        self.mockSession.reset_mock()
        self.client.put_object.reset_mock()

        with self.acquireTestLock() as acquired:

            self.assertTrue(acquired)

            genImageToAws.main()

            self.assertEqual(
                self.statePath.read_bytes(),
                previousState
            )

            self.assertEqual(
                self.weatherCachePath.read_bytes(),
                previousCache
            )

            self.assertEqual(
                self.objects,
                previousObjects
            )

            self.assertEqual(
                self.httpRequests,
                previousRequests
            )

            self.assertEqual(
                self.uploads,
                previousUploads
            )

            self.mockSession.assert_not_called()
            self.client.put_object.assert_not_called()

        self.assertLockAvailable()
        self.assertRuntimeFiles()

    def test_execution_resumes_after_lock_release(self):

        with self.acquireTestLock() as acquired:

            self.assertTrue(acquired)

            genImageToAws.main()

            self.assertFalse(self.statePath.exists())
            self.assertFalse(self.weatherCachePath.exists())
            self.assertFalse(self.logPath.exists())

            self.assertEqual(self.httpRequests, [])
            self.assertEqual(self.uploads, [])

            self.mockSession.assert_not_called()

        genImageToAws.main()

        self.assertEqual(
            self.httpRequests,
            [EAST_URL, WEATHER_URL]
        )

        self.assertEqual(
            self.uploads,
            [EAST_OBJECT, CURRENT_OBJECT]
        )

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["totalAttempts"],
            1
        )

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "success"
        )

        self.assertLockAvailable()
        self.assertRuntimeFiles()

    def test_lock_released_after_camera_failure(self):

        from getSnapshot import CameraCaptureError

        self.simulateTimeout(EAST_URL)

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        self.assertLockAvailable()

        self.restoreHttp()

        genImageToAws.main()

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "failure"
        )

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )

        self.assertLockAvailable()
        self.assertRuntimeFiles()

    def test_lock_released_after_aws_failure(self):

        from publishToAws import AwsPublishingError

        self.simulateAwsFailure(
            objectName=CURRENT_OBJECT
        )

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        self.assertLockAvailable()

        self.client.close.assert_called_once()

        self.restoreAws()

        genImageToAws.main()

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "partial_failure"
        )

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )

        self.assertLockAvailable()
        self.assertRuntimeFiles()

    def test_lock_released_after_interruption(self):

        self.interruptCameraAcquisition()

        with self.assertRaises(KeyboardInterrupt):
            genImageToAws.main()

        self.assertLockAvailable()

        self.restoreHttp()

        genImageToAws.main()

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "interrupted"
        )

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )

        self.assertLockAvailable()
        self.assertRuntimeFiles()

    def test_repeated_execution_resource_management(self):

        logger = logging.getLogger("parkCam")

        genImageToAws.main()

        originalHandlers = tuple(logger.handlers)

        self.assertGreater(
            len(originalHandlers),
            0
        )

        originalLockInode = self.lockPath.stat().st_ino

        expectedRuntimeFiles = {
            "cameraState.json",
            "lastWeather.json",
            "park-cam.lock"
        }

        for execution in range(1, 20):

            with self.subTest(execution=execution + 1):

                genImageToAws.main()

                self.assertEqual(
                    tuple(logger.handlers),
                    originalHandlers
                )

                self.assertEqual(
                    self.lockPath.stat().st_ino,
                    originalLockInode
                )

                self.assertEqual(
                    {
                        entry.name
                        for entry in
                        self.runtimeDirectory.iterdir()
                    },
                    expectedRuntimeFiles
                )

                self.assertLockAvailable()

        state = self.readState()

        for name in ("east", "north"):

            statistics = state["cameras"][name]

            self.assertEqual(
                statistics["totalAttempts"],
                10
            )

            self.assertEqual(
                statistics["totalSuccesses"],
                10
            )

            self.assertEqual(
                statistics["totalFailures"],
                0
            )

        self.assertEqual(
            state["lastAttemptedCamera"],
            "north"
        )

        self.assertEqual(
            state["lastAwsSuccessfulCamera"],
            "north"
        )

        self.assertEqual(
            self.mockSession.call_count,
            20
        )

        self.assertEqual(
            self.client.close.call_count,
            20
        )

        self.assertEqual(len(self.uploads), 40)
        self.assertEqual(len(self.httpRequests), 40)

        self.assertEqual(
            set(self.objects),
            {
                EAST_OBJECT,
                NORTH_OBJECT,
                CURRENT_OBJECT
            }
        )

        self.assertEqual(
            self.objects[CURRENT_OBJECT],
            self.objects[NORTH_OBJECT]
        )

        self.mockSleep.assert_not_called()

        self.assertRuntimeFiles()


if __name__ == "__main__":
    unittest.main()
