"""Regression tests for read-only Linux system health collection."""

import tempfile
import unittest

from collections import namedtuple
from pathlib import Path
from unittest.mock import patch

from utilities.raspberrypi import system_health as health


DiskUsage = namedtuple(
    "DiskUsage", ["total", "used", "free"]
)


class TestSystemHealth(unittest.TestCase):
    """Validate individual health metrics and aggregation."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.root = Path(directory.name)
        self.source = self.root / "metric"

    def write_source(self, content):
        self.source.write_text(
            content,
            encoding="ascii",
        )
        return self.source

    def test_valid_uptime(self):
        path = self.write_source("12345.67 98765.43\n")
        self.assertEqual(health.read_uptime(path), 12345)

    def test_zero_uptime(self):
        path = self.write_source("0.00 0.00\n")
        self.assertEqual(health.read_uptime(path), 0)

    def test_invalid_uptime(self):
        for content in (
            "-1.0 0.0\n",
            "nan 0.0\n",
            "inf 0.0\n",
            "-inf 0.0\n",
            "invalid\n",
            "",
            "   \n",
        ):
            with self.subTest(content=content):
                path = self.write_source(content)
                self.assertIsNone(health.read_uptime(path))

    def test_missing_uptime(self):
        self.assertIsNone(
            health.read_uptime(self.source)
        )

    def test_unreadable_uptime(self):
        with patch.object(
            Path,
            "read_text",
            side_effect=PermissionError,
        ):
            self.assertIsNone(
                health.read_uptime(self.source)
            )

    def test_valid_memory(self):
        path = self.write_source(
            "MemTotal:       4096000 kB\n"
            "MemFree:        1024000 kB\n"
            "MemAvailable:   3072000 kB\n"
            "Buffers:          10000 kB\n"
        )

        self.assertEqual(
            health.read_memory(path),
            {
                "total_bytes": 4194304000,
                "available_bytes": 3145728000,
                "used_bytes": 1048576000,
                "used_percent": 25.0,
            },
        )

    def test_memory_field_order(self):
        path = self.write_source(
            "MemAvailable: 750 kB\n"
            "MemTotal: 1000 kB\n"
        )

        result = health.read_memory(path)

        self.assertEqual(result["used_percent"], 25.0)

    def test_memory_utilization_boundaries(self):
        for available, expected in (
            (0, 100.0),
            (1000, 0.0),
        ):
            with self.subTest(available=available):
                path = self.write_source(
                    "MemTotal: 1000 kB\n"
                    f"MemAvailable: {available} kB\n"
                )

                result = health.read_memory(path)

                self.assertEqual(
                    result["used_percent"],
                    expected,
                )

    def test_memory_utilization_rounding(self):
        path = self.write_source(
            "MemTotal: 3 kB\n"
            "MemAvailable: 2 kB\n"
        )

        self.assertEqual(
            health.read_memory(path)["used_percent"],
            33.33,
        )

    def test_invalid_memory_capacity(self):
        for total, available in (
            (0, 0),
            (-1000, 0),
            (1000, -1),
            (1000, 1001),
        ):
            with self.subTest(
                total=total,
                available=available,
            ):
                path = self.write_source(
                    f"MemTotal: {total} kB\n"
                    f"MemAvailable: {available} kB\n"
                )

                self.assertIsNone(
                    health.read_memory(path)
                )

    def test_missing_memory_fields(self):
        for content in (
            "",
            "MemTotal: 1000 kB\n",
            "MemAvailable: 500 kB\n",
            "MemFree: 500 kB\n",
        ):
            with self.subTest(content=content):
                path = self.write_source(content)
                self.assertIsNone(health.read_memory(path))

    def test_duplicate_memory_fields(self):
        for content in (
            "MemTotal: 1000 kB\n"
            "MemTotal: 2000 kB\n"
            "MemAvailable: 500 kB\n",

            "MemTotal: 1000 kB\n"
            "MemAvailable: 500 kB\n"
            "MemAvailable: 600 kB\n",
        ):
            with self.subTest(content=content):
                path = self.write_source(content)
                self.assertIsNone(health.read_memory(path))

    def test_invalid_memory_fields(self):
        for value in (
            "1000 MB",
            "1000",
            "invalid kB",
            "1.5 kB",
            "1000 kB extra",
            "",
        ):
            with self.subTest(value=value):
                path = self.write_source(
                    f"MemTotal: {value}\n"
                    "MemAvailable: 500 kB\n"
                )

                self.assertIsNone(
                    health.read_memory(path)
                )

    def test_missing_memory_source(self):
        self.assertIsNone(
            health.read_memory(self.source)
        )

    def test_unreadable_memory_source(self):
        with patch.object(
            Path,
            "read_text",
            side_effect=PermissionError,
        ):
            self.assertIsNone(
                health.read_memory(self.source)
            )

    def test_valid_temperature(self):
        path = self.write_source("30500\n")

        self.assertEqual(
            health.read_temperature(path),
            30.5,
        )

    def test_temperature_rounding(self):
        path = self.write_source("30506\n")

        self.assertEqual(
            health.read_temperature(path),
            30.51,
        )

    def test_temperature_boundaries(self):
        for value, expected in (
            (-50000, -50.0),
            (0, 0.0),
            (150000, 150.0),
        ):
            with self.subTest(value=value):
                path = self.write_source(f"{value}\n")

                self.assertEqual(
                    health.read_temperature(path),
                    expected,
                )

    def test_invalid_temperature(self):
        for content in (
            "-50001\n",
            "150001\n",
            "30.5\n",
            "nan\n",
            "inf\n",
            "invalid\n",
            "",
        ):
            with self.subTest(content=content):
                path = self.write_source(content)

                self.assertIsNone(
                    health.read_temperature(path)
                )

    def test_missing_temperature(self):
        self.assertIsNone(
            health.read_temperature(self.source)
        )

    def test_unreadable_temperature(self):
        with patch.object(
            Path,
            "read_text",
            side_effect=PermissionError,
        ):
            self.assertIsNone(
                health.read_temperature(self.source)
            )

    def test_invalid_metric_encoding(self):
        self.source.write_bytes(b"\xff\xfe\xfd")

        self.assertIsNone(
            health.read_uptime(self.source)
        )
        self.assertIsNone(
            health.read_memory(self.source)
        )
        self.assertIsNone(
            health.read_temperature(self.source)
        )

    def test_valid_load_average(self):
        with patch.object(
            health.os,
            "getloadavg",
            return_value=(0.25, 0.20, 0.15),
        ):
            self.assertEqual(
                health.read_load_average(),
                {
                    "one_minute": 0.25,
                    "five_minutes": 0.20,
                    "fifteen_minutes": 0.15,
                },
            )

    def test_zero_load_average(self):
        with patch.object(
            health.os,
            "getloadavg",
            return_value=(0.0, 0.0, 0.0),
        ):
            self.assertEqual(
                health.read_load_average(),
                {
                    "one_minute": 0.0,
                    "five_minutes": 0.0,
                    "fifteen_minutes": 0.0,
                },
            )

    def test_invalid_load_average(self):
        for values in (
            (),
            (1.0, 2.0),
            (1.0, 2.0, 3.0, 4.0),
            (-1.0, 0.0, 0.0),
            (float("nan"), 0.0, 0.0),
            (0.0, float("inf"), 0.0),
            (0.0, 0.0, float("-inf")),
        ):
            with self.subTest(values=values):
                with patch.object(
                    health.os,
                    "getloadavg",
                    return_value=values,
                ):
                    self.assertIsNone(
                        health.read_load_average()
                    )

    def test_unavailable_load_average(self):
        for error in (OSError, AttributeError):
            with self.subTest(error=error):
                with patch.object(
                    health.os,
                    "getloadavg",
                    side_effect=error,
                ):
                    self.assertIsNone(
                        health.read_load_average()
                    )

    def test_valid_disk_usage(self):
        with patch.object(
            health.shutil,
            "disk_usage",
            return_value=DiskUsage(
                10000000,
                4000000,
                6000000,
            ),
        ) as collector:
            result = health.read_disk_usage(self.root)

        collector.assert_called_once_with(self.root)

        self.assertEqual(
            result,
            {
                "total_bytes": 10000000,
                "used_bytes": 4000000,
                "free_bytes": 6000000,
                "used_percent": 40.0,
            },
        )

    def test_disk_usage_reserved_space(self):
        with patch.object(
            health.shutil,
            "disk_usage",
            return_value=DiskUsage(
                1000,
                400,
                500,
            ),
        ):
            result = health.read_disk_usage()

        self.assertEqual(result["used_percent"], 40.0)
        self.assertEqual(result["free_bytes"], 500)

    def test_disk_usage_boundaries(self):
        for used, free, expected in (
            (0, 1000, 0.0),
            (1000, 0, 100.0),
        ):
            with self.subTest(used=used, free=free):
                with patch.object(
                    health.shutil,
                    "disk_usage",
                    return_value=DiskUsage(
                        1000, used, free
                    ),
                ):
                    result = health.read_disk_usage()

                self.assertEqual(
                    result["used_percent"],
                    expected,
                )

    def test_disk_usage_rounding(self):
        with patch.object(
            health.shutil,
            "disk_usage",
            return_value=DiskUsage(3, 1, 2),
        ):
            result = health.read_disk_usage()

        self.assertEqual(result["used_percent"], 33.33)

    def test_invalid_disk_usage(self):
        for usage in (
            DiskUsage(0, 0, 0),
            DiskUsage(-1000, 0, 0),
            DiskUsage(1000, -1, 500),
            DiskUsage(1000, 500, -1),
            DiskUsage(1000, 600, 500),
        ):
            with self.subTest(usage=usage):
                with patch.object(
                    health.shutil,
                    "disk_usage",
                    return_value=usage,
                ):
                    self.assertIsNone(
                        health.read_disk_usage()
                    )

    def test_unavailable_disk_usage(self):
        with patch.object(
            health.shutil,
            "disk_usage",
            side_effect=OSError,
        ):
            self.assertIsNone(
                health.read_disk_usage()
            )

    def test_unsupported_platform(self):
        for platform_name in ("Darwin", "Windows"):
            with self.subTest(platform=platform_name):
                with (
                    patch.object(
                        health.platform,
                        "system",
                        return_value=platform_name,
                    ),
                    patch.object(
                        health, "read_uptime"
                    ) as uptime,
                    patch.object(
                        health, "read_memory"
                    ) as memory,
                    patch.object(
                        health, "read_temperature"
                    ) as temperature,
                    patch.object(
                        health, "read_load_average"
                    ) as load,
                    patch.object(
                        health, "read_disk_usage"
                    ) as disk,
                ):
                    with self.assertRaises(
                        health.UnsupportedPlatformError
                    ):
                        health.collect_system_health()

                for collector in (
                    uptime, memory, temperature,
                    load, disk,
                ):
                    collector.assert_not_called()

    def collect_simulated(self, metrics):
        with (
            patch.object(
                health.platform,
                "system",
                return_value="Linux",
            ),
            patch.object(
                health.platform,
                "release",
                return_value="test-kernel",
            ),
            patch.object(
                health.platform,
                "machine",
                return_value="aarch64",
            ),
            patch.object(
                health.socket,
                "gethostname",
                return_value="test-pi",
            ),
            patch.object(
                health,
                "read_uptime",
                return_value=metrics["uptime_seconds"],
            ) as uptime,
            patch.object(
                health,
                "read_load_average",
                return_value=metrics["load_average"],
            ) as load,
            patch.object(
                health,
                "read_memory",
                return_value=metrics["memory"],
            ) as memory,
            patch.object(
                health,
                "read_disk_usage",
                return_value=metrics["root_filesystem"],
            ) as disk,
            patch.object(
                health,
                "read_temperature",
                return_value=metrics[
                    "thermal_zone0_celsius"
                ],
            ) as temperature,
        ):
            result = health.collect_system_health()

        for collector in (
            uptime, load, memory, disk, temperature,
        ):
            collector.assert_called_once_with()

        self.assertEqual(result["hostname"], "test-pi")
        self.assertEqual(result["platform"], "Linux")
        self.assertEqual(
            result["kernel_version"], "test-kernel"
        )
        self.assertEqual(result["architecture"], "aarch64")
        self.assertEqual(result["metrics"], metrics)

        return result

    def complete_metrics(self):
        return {
            "uptime_seconds": 86400,
            "load_average": {
                "one_minute": 0.25,
                "five_minutes": 0.20,
                "fifteen_minutes": 0.15,
            },
            "memory": {
                "total_bytes": 4096000,
                "available_bytes": 3072000,
                "used_bytes": 1024000,
                "used_percent": 25.0,
            },
            "root_filesystem": {
                "total_bytes": 10000000,
                "used_bytes": 4000000,
                "free_bytes": 6000000,
                "used_percent": 40.0,
            },
            "thermal_zone0_celsius": 30.5,
        }

    def test_complete_health_collection(self):
        metrics = self.complete_metrics()

        result = self.collect_simulated(metrics)

        self.assertIs(
            result["collection_complete"], True
        )
        self.assertEqual(
            result["unavailable_metrics"], []
        )

    def test_partial_health_collection(self):
        metrics = self.complete_metrics()

        metrics["memory"] = None
        metrics["thermal_zone0_celsius"] = None

        result = self.collect_simulated(metrics)

        self.assertIs(
            result["collection_complete"], False
        )
        self.assertEqual(
            result["unavailable_metrics"],
            ["memory", "thermal_zone0_celsius"],
        )

    def test_entirely_unavailable_metrics(self):
        metrics = {
            name: None
            for name in self.complete_metrics()
        }

        result = self.collect_simulated(metrics)

        self.assertIs(
            result["collection_complete"], False
        )
        self.assertEqual(
            result["unavailable_metrics"],
            list(metrics),
        )

    def test_zero_metrics_remain_available(self):
        metrics = self.complete_metrics()

        metrics["uptime_seconds"] = 0
        metrics["thermal_zone0_celsius"] = 0.0

        result = self.collect_simulated(metrics)

        self.assertIs(
            result["collection_complete"], True
        )
        self.assertEqual(
            result["unavailable_metrics"], []
        )


if __name__ == "__main__":
    unittest.main()
