import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from getWeather import (
    cleanupOrphanedWeatherCacheFiles,
    saveWeatherCache,
    synchronizeWeatherCacheDirectory
)


class TestWeatherCacheCleanup(unittest.TestCase):

    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)

        self.directory = Path(self.workspace.name)
        self.cache = self.directory / "lastWeather.json"

        self.config = {
            "cache_file": str(self.cache)
        }

    def createFile(self, name, content="test"):
        path = self.directory / name
        path.write_text(content, encoding="utf-8")
        return path

    def cleanup(self):
        return cleanupOrphanedWeatherCacheFiles(
            self.config
        )

    def test_removes_single_orphan(self):
        orphan = self.createFile(
            ".lastWeather.json.abc123.tmp"
        )

        self.assertEqual(self.cleanup(), 1)
        self.assertFalse(orphan.exists())

    def test_removes_multiple_orphans(self):
        first = self.createFile(
            ".lastWeather.json.abc123.tmp"
        )
        second = self.createFile(
            ".lastWeather.json.xyz789.tmp"
        )

        self.assertEqual(self.cleanup(), 2)
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())

    def test_preserves_active_cache(self):
        self.cache.write_text("original")

        self.assertEqual(self.cleanup(), 0)
        self.assertEqual(
            self.cache.read_text(),
            "original"
        )

    def test_preserves_camera_state(self):
        state = self.createFile("cameraState.json")

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(state.exists())

    def test_preserves_camera_state_temporary_file(self):
        state = self.createFile(
            ".cameraState.json.abc123.tmp"
        )

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(state.exists())

    def test_preserves_application_lock(self):
        lock = self.createFile("park-cam.lock")

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(lock.exists())

    def test_preserves_validation_image(self):
        image = self.createFile(
            "validation-east.jpeg"
        )

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(image.exists())

    def test_preserves_unidentified_temporary_file(self):
        temporary = self.createFile("tmpabc123")

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(temporary.exists())

    def test_preserves_incorrect_suffix(self):
        backup = self.createFile(
            ".lastWeather.json.abc123.backup"
        )

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(backup.exists())

    def test_preserves_empty_identifier(self):
        file = self.createFile(
            ".lastWeather.json..tmp"
        )

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(file.exists())

    def test_preserves_matching_directory(self):
        directory = (
            self.directory /
            ".lastWeather.json.abc123.tmp"
        )
        directory.mkdir()

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(directory.is_dir())

    def test_preserves_symbolic_link(self):
        target = self.createFile("protected.json")

        link = (
            self.directory /
            ".lastWeather.json.abc123.tmp"
        )
        link.symlink_to(target)

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(link.is_symlink())
        self.assertTrue(target.exists())

    def test_preserves_broken_symbolic_link(self):
        link = (
            self.directory /
            ".lastWeather.json.abc123.tmp"
        )
        link.symlink_to(
            self.directory / "missing.json"
        )

        self.assertEqual(self.cleanup(), 0)
        self.assertTrue(link.is_symlink())

    def test_missing_directory_is_nonfatal(self):
        self.config["cache_file"] = str(
            self.directory /
            "missing" /
            "lastWeather.json"
        )

        self.assertEqual(self.cleanup(), 0)

    def test_unlink_failure_is_nonfatal(self):
        orphan = self.createFile(
            ".lastWeather.json.abc123.tmp"
        )

        with patch.object(
            Path,
            "unlink",
            side_effect=PermissionError
        ):
            self.assertEqual(self.cleanup(), 0)

        self.assertTrue(orphan.exists())

    def test_cleanup_synchronizes_directory(self):
        self.createFile(
            ".lastWeather.json.abc123.tmp"
        )

        with patch(
            "getWeather.synchronizeWeatherCacheDirectory"
        ) as synchronize:

            self.assertEqual(self.cleanup(), 1)

            synchronize.assert_called_once_with(
                self.directory
            )

    def test_empty_cleanup_does_not_synchronize(self):
        with patch(
            "getWeather.synchronizeWeatherCacheDirectory"
        ) as synchronize:

            self.assertEqual(self.cleanup(), 0)
            synchronize.assert_not_called()

    def test_cleanup_sync_failure_is_nonfatal(self):
        orphan = self.createFile(
            ".lastWeather.json.abc123.tmp"
        )

        with patch(
            "getWeather.synchronizeWeatherCacheDirectory",
            side_effect=OSError
        ):
            self.assertEqual(self.cleanup(), 1)

        self.assertFalse(orphan.exists())

    def test_save_uses_identifiable_temporary_filename(self):
        weather = {"temperature": 32}

        with patch(
            "getWeather.os.replace"
        ) as replace:

            saveWeatherCache(weather, self.config)

            replace.assert_called_once()

            temporary, destination = (
                replace.call_args.args
            )

            self.assertTrue(
                temporary.name.startswith(
                    ".lastWeather.json."
                )
            )

            self.assertTrue(
                temporary.name.endswith(".tmp")
            )

            self.assertEqual(
                temporary.parent,
                self.directory
            )

            self.assertEqual(destination, self.cache)
            self.assertFalse(temporary.exists())

    def test_save_replaces_cache_and_synchronizes(self):
        weather = {"temperature": 32}

        self.cache.write_text("old cache")

        with patch(
            "getWeather.synchronizeWeatherCacheDirectory",
            wraps=synchronizeWeatherCacheDirectory
        ) as synchronize:

            saveWeatherCache(weather, self.config)

            synchronize.assert_called_once_with(
                self.directory
            )

        self.assertEqual(
            json.loads(self.cache.read_text()),
            weather
        )

        self.assertEqual(
            list(self.directory.iterdir()),
            [self.cache]
        )


if __name__ == "__main__":
    unittest.main()
