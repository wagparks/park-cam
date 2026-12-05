
import unittest
from copy import deepcopy

from cameraManager import (
    CameraConfigurationError,
    validateCameraConfigurations,
    selectNextCamera
)


class TestCameraRotation(unittest.TestCase):

    def makeCameras(self, names, disabled=()):

        return validateCameraConfigurations([
            {
                "name": name,
                "enabled": name not in disabled,
                "userid": "test-user",
                "password": "test-password",
                "ipAddress": "192.0.2.10",
                "awsUploadImageName": f"images/{name}.jpeg"
            }
            for name in names
        ])


    def getSequence(self, cameras, count, lastCamera=None):

        sequence = []

        for _ in range(count):

            camera = selectNextCamera(cameras, lastCamera)

            lastCamera = camera["name"]
            sequence.append(lastCamera)

        return sequence


    def test_single_camera_rotation(self):

        cameras = self.makeCameras(["east"])

        self.assertEqual(
            self.getSequence(cameras, 5),
            ["east"] * 5
        )


    def test_two_camera_rotation(self):

        cameras = self.makeCameras(["east", "north"])

        self.assertEqual(
            self.getSequence(cameras, 6),
            ["east", "north"] * 3
        )


    def test_three_camera_rotation(self):

        names = ["east", "north", "west"]

        cameras = self.makeCameras(names)

        self.assertEqual(
            self.getSequence(cameras, 9),
            names * 3
        )


    def test_five_camera_rotation(self):

        names = ["east", "north", "west", "south", "pond"]

        cameras = self.makeCameras(names)

        self.assertEqual(
            self.getSequence(cameras, 15),
            names * 3
        )


    def test_disabled_camera_skipped(self):

        cameras = self.makeCameras(
            ["east", "north", "west"],
            disabled=["north"]
        )

        self.assertEqual(
            self.getSequence(cameras, 6),
            ["east", "west"] * 3
        )


    def test_multiple_disabled_cameras(self):

        cameras = self.makeCameras(
            ["east", "north", "west", "south"],
            disabled=["north", "west"]
        )

        self.assertEqual(
            self.getSequence(cameras, 6),
            ["east", "south"] * 3
        )


    def test_only_one_enabled_camera(self):

        cameras = self.makeCameras(
            ["east", "north", "west"],
            disabled=["east", "west"]
        )

        self.assertEqual(
            self.getSequence(cameras, 5),
            ["north"] * 5
        )


    def test_first_camera_disabled(self):

        cameras = self.makeCameras(
            ["east", "north", "west"],
            disabled=["east"]
        )

        camera = selectNextCamera(cameras)

        self.assertEqual(camera["name"], "north")


    def test_last_camera_disabled(self):

        cameras = self.makeCameras(
            ["east", "north", "west"],
            disabled=["west"]
        )

        camera = selectNextCamera(cameras, "north")

        self.assertEqual(camera["name"], "east")


    def test_previous_camera_now_disabled(self):

        cameras = self.makeCameras(
            ["east", "north", "west"],
            disabled=["north"]
        )

        camera = selectNextCamera(cameras, "north")

        self.assertEqual(camera["name"], "west")


    def test_previous_camera_removed(self):

        cameras = self.makeCameras(["east", "west"])

        camera = selectNextCamera(cameras, "north")

        self.assertEqual(camera["name"], "east")


    def test_camera_added(self):

        cameras = self.makeCameras(
            ["east", "north", "west"]
        )

        camera = selectNextCamera(cameras, "north")

        self.assertEqual(camera["name"], "west")


    def test_configuration_order_preserved(self):

        names = ["west", "east", "north"]

        cameras = self.makeCameras(names)

        self.assertEqual(
            self.getSequence(cameras, 6),
            names * 2
        )


    def test_rotation_wraparound(self):

        cameras = self.makeCameras(
            ["east", "north", "west"]
        )

        camera = selectNextCamera(cameras, "west")

        self.assertEqual(camera["name"], "east")


    def test_no_cameras_available(self):

        with self.assertRaises(CameraConfigurationError):

            selectNextCamera([])


    def test_all_cameras_disabled(self):

        cameras = self.makeCameras(["east", "north"])

        for camera in cameras:
            camera["enabled"] = False

        with self.assertRaises(CameraConfigurationError):

            selectNextCamera(cameras)


    def test_configuration_not_modified(self):

        cameras = self.makeCameras(
            ["east", "north", "west"]
        )

        original = deepcopy(cameras)

        self.getSequence(cameras, 10)

        self.assertEqual(cameras, original)


    def test_selected_camera_configuration_preserved(self):

        cameras = self.makeCameras(["east", "north"])

        camera = selectNextCamera(cameras, "east")

        self.assertEqual(camera, cameras[1])


if __name__ == "__main__":
    unittest.main()