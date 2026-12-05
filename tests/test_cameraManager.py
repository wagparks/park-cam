
import json
import tempfile
import unittest

from pathlib import Path

from cameraManager import (
    CameraConfigurationError,
    loadCameraConfigurations,
    validateCameraConfigurations
)


class TestCameraManager(unittest.TestCase):

    def makeCamera(self, name="east", **overrides):

        objectSuffix = (
            name.capitalize()
            if isinstance(name, str) and name
            else "Test"
        )

        camera = {
            "name": name,
            "userid": "test-user",
            "password": "test-password",
            "ipAddress": "192.0.2.10",
            "awsUploadImageName": (
                f"images/currentImage{objectSuffix}.jpeg"
            )
        }

        camera.update(overrides)

        return camera


    def test_single_camera(self):

        cameras = validateCameraConfigurations(
            [self.makeCamera()]
        )

        self.assertEqual(len(cameras), 1)
        self.assertTrue(cameras[0]["enabled"])


    def test_two_cameras(self):

        cameras = validateCameraConfigurations([
            self.makeCamera("east"),
            self.makeCamera("north")
        ])

        self.assertEqual(len(cameras), 2)


    def test_multiple_cameras(self):

        names = ["east", "north", "west", "south", "pond"]

        cameras = validateCameraConfigurations([
            self.makeCamera(name) for name in names
        ])

        self.assertEqual(
            [camera["name"] for camera in cameras],
            names
        )


    def test_default_image_configuration(self):

        camera = validateCameraConfigurations(
            [self.makeCamera()]
        )[0]

        self.assertEqual(camera["image"]["sourceWidth"], 3840)
        self.assertEqual(camera["image"]["sourceHeight"], 2160)

        self.assertEqual(
            camera["image"]["crop"],
            [384, 216, 3456, 1944]
        )


    def test_custom_image_configuration(self):

        imageConfig = {
            "sourceWidth": 1920,
            "sourceHeight": 1080,
            "crop": [192, 108, 1728, 972]
        }

        camera = validateCameraConfigurations([
            self.makeCamera(image=imageConfig)
        ])[0]

        self.assertEqual(camera["image"], imageConfig)


    def test_disabled_camera(self):

        cameras = validateCameraConfigurations([
            self.makeCamera("east"),
            self.makeCamera("north", enabled=False)
        ])

        self.assertTrue(cameras[0]["enabled"])
        self.assertFalse(cameras[1]["enabled"])


    def test_empty_configuration(self):

        with self.assertRaises(CameraConfigurationError):
            validateCameraConfigurations([])


    def test_invalid_configuration_type(self):

        for value in (None, {}, "east", 123):

            with self.subTest(value=value):

                with self.assertRaises(CameraConfigurationError):
                    validateCameraConfigurations(value)


    def test_invalid_camera_entry(self):

        with self.assertRaises(CameraConfigurationError):
            validateCameraConfigurations(["east"])


    def test_all_cameras_disabled(self):

        with self.assertRaises(CameraConfigurationError):

            validateCameraConfigurations([
                self.makeCamera("east", enabled=False),
                self.makeCamera("north", enabled=False)
            ])


    def test_duplicate_camera_names(self):

        with self.assertRaises(CameraConfigurationError):

            validateCameraConfigurations([
                self.makeCamera("east"),
                self.makeCamera("east")
            ])


    def test_case_insensitive_duplicate_names(self):

        with self.assertRaises(CameraConfigurationError):

            validateCameraConfigurations([
                self.makeCamera("east"),
                self.makeCamera("EAST")
            ])


    def test_duplicate_aws_destinations(self):

        with self.assertRaises(CameraConfigurationError):

            validateCameraConfigurations([
                self.makeCamera("east"),
                self.makeCamera(
                    "north",
                    awsUploadImageName="images/currentImageEast.jpeg"
                )
            ])


    def test_reserved_aws_destination(self):

        with self.assertRaises(CameraConfigurationError):

            validateCameraConfigurations([
                self.makeCamera(
                    awsUploadImageName="images/currentImage.jpeg"
                )
            ])


    def test_invalid_aws_destinations(self):

        for value in (
            "",
            None,
            "../image.jpeg",
            "other/image.jpeg",
            "images/image.png",
            "images/../image.jpeg"
        ):

            with self.subTest(value=value):

                with self.assertRaises(CameraConfigurationError):

                    validateCameraConfigurations([
                        self.makeCamera(awsUploadImageName=value)
                    ])


    def test_invalid_camera_names(self):

        for value in ("", None, "../east", "east camera", "east/north"):

            with self.subTest(value=value):

                with self.assertRaises(CameraConfigurationError):

                    validateCameraConfigurations([
                        self.makeCamera(name=value)
                    ])


    def test_missing_required_fields(self):

        for field in (
            "name",
            "userid",
            "password",
            "ipAddress",
            "awsUploadImageName"
        ):

            with self.subTest(field=field):

                camera = self.makeCamera()
                del camera[field]

                with self.assertRaises(CameraConfigurationError):
                    validateCameraConfigurations([camera])


    def test_empty_credentials(self):

        for field in ("userid", "password", "ipAddress"):

            with self.subTest(field=field):

                camera = self.makeCamera()
                camera[field] = ""

                with self.assertRaises(CameraConfigurationError):
                    validateCameraConfigurations([camera])


    def test_invalid_enabled_setting(self):

        for value in (1, 0, "true", None):

            with self.subTest(value=value):

                with self.assertRaises(CameraConfigurationError):

                    validateCameraConfigurations([
                        self.makeCamera(enabled=value)
                    ])


    def test_invalid_image_dimensions(self):

        for value in (0, -1, True, "3840", None):

            with self.subTest(value=value):

                with self.assertRaises(CameraConfigurationError):

                    validateCameraConfigurations([
                        self.makeCamera(
                            image={"sourceWidth": value}
                        )
                    ])


    def test_invalid_crop_coordinates(self):

        for crop in (
            [],
            [0, 0, 100],
            [-1, 0, 100, 100],
            [0, 0, 4000, 2160],
            [100, 100, 50, 50],
            [0, 0, 100.5, 100],
            [0, 0, 100, 0]
        ):

            with self.subTest(crop=crop):

                with self.assertRaises(CameraConfigurationError):

                    validateCameraConfigurations([
                        self.makeCamera(image={"crop": crop})
                    ])


    def test_unknown_image_configuration_field(self):

        with self.assertRaises(CameraConfigurationError):

            validateCameraConfigurations([
                self.makeCamera(image={"unknownField": 123})
            ])


    def test_invalid_image_configuration_type(self):

        with self.assertRaises(CameraConfigurationError):

            validateCameraConfigurations([
                self.makeCamera(image=None)
            ])


    def test_default_crop_is_independent(self):

        cameras = validateCameraConfigurations([
            self.makeCamera("east"),
            self.makeCamera("north")
        ])

        cameras[0]["image"]["crop"][0] = 999

        self.assertEqual(
            cameras[1]["image"]["crop"][0],
            384
        )


    def test_original_configuration_unchanged(self):

        original = self.makeCamera()

        validateCameraConfigurations([original])

        self.assertNotIn("enabled", original)
        self.assertNotIn("image", original)


    def test_load_configuration_file(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "cameras.json"

            path.write_text(
                json.dumps([self.makeCamera()])
            )

            cameras = loadCameraConfigurations(path)

            self.assertEqual(len(cameras), 1)
            self.assertEqual(cameras[0]["name"], "east")


    def test_missing_configuration_file(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "missing.json"

            with self.assertRaises(CameraConfigurationError):
                loadCameraConfigurations(path)


    def test_invalid_json_file(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "cameras.json"
            path.write_text("Invalid JSON")

            with self.assertRaises(CameraConfigurationError):
                loadCameraConfigurations(path)


if __name__ == "__main__":
    unittest.main()