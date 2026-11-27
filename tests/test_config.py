
"""Tests for configuration loading.

Run from the project root:
    python -m unittest discover -s tests -v

Each test builds a small temporary copy of the project's config folder, so
tests never touch your real .env file or real settings.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.errors import ConfigError  # noqa: E402
from greenhouse.common.mapping import KNOWN_FIELD_NAMES  # noqa: E402
from greenhouse.common.settings import load_settings  # noqa: E402

GOOD_ENV = {"THINGSPEAK_CHANNEL_ID": "1234567"}


class TempProjectTestCase(unittest.TestCase):
    """Base class: gives each test a temporary project folder with real config copied in."""

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "config").mkdir()

        for name in ("settings.toml", "thingspeak_mapping.toml"):
            shutil.copy(
                PROJECT_ROOT / "config" / name,
                self.root / "config" / name,
            )

    def write(self, relative_path: str, text: str) -> None:
        (self.root / relative_path).write_text(text, encoding="utf-8")

    def error_text(self, environ: dict[str, str]) -> str:
        """Load settings, expect failure, and return the error message."""
        with self.assertRaises(ConfigError) as context:
            load_settings(self.root, environ)
        return str(context.exception)


class ValidConfigurationTests(TempProjectTestCase):

    def test_valid_configuration_loads(self) -> None:
        settings = load_settings(self.root, GOOD_ENV)

        self.assertEqual(settings.app.name, "Smart Greenhouse AI")
        self.assertEqual(settings.app.timezone, "UTC")
        self.assertEqual(settings.app.log_level, "INFO")
        self.assertEqual(settings.thingspeak.channel_id, "1234567")
        self.assertIsNone(settings.thingspeak.read_api_key)
        self.assertEqual(
            settings.paths.database_file,
            self.root / "data" / "greenhouse.db",
        )

    def test_read_key_is_loaded_but_hidden_when_printed(self) -> None:
        env = {
            **GOOD_ENV,
            "THINGSPEAK_READ_API_KEY": "SUPERSECRETKEY",
        }

        settings = load_settings(self.root, env)

        self.assertEqual(
            settings.thingspeak.read_api_key.reveal(),
            "SUPERSECRETKEY",
        )
        self.assertNotIn("SUPERSECRETKEY", repr(settings))
        self.assertNotIn("SUPERSECRETKEY", str(settings.thingspeak))

    def test_values_are_read_from_dot_env_file_and_real_variables_win(self) -> None:
        self.write(
            ".env",
            "THINGSPEAK_CHANNEL_ID=1111\n"
            "THINGSPEAK_READ_API_KEY=filekey\n",
        )

        # clear=True hides any real variables on this computer from the test.
        with mock.patch.dict(os.environ, {}, clear=True):
            settings = load_settings(self.root)

            self.assertEqual(settings.thingspeak.channel_id, "1111")

            os.environ["THINGSPEAK_CHANNEL_ID"] = "2222"
            settings = load_settings(self.root)

            self.assertEqual(settings.thingspeak.channel_id, "2222")
            self.assertEqual(
                settings.thingspeak.read_api_key.reveal(),
                "filekey",
            )


class MissingEnvironmentTests(TempProjectTestCase):

    def test_missing_channel_id_gives_clear_message(self) -> None:
        message = self.error_text({})

        self.assertIn("THINGSPEAK_CHANNEL_ID", message)
        self.assertIn("copy .env.example .env", message)

    def test_placeholder_channel_id_is_rejected(self) -> None:
        message = self.error_text({
            "THINGSPEAK_CHANNEL_ID": "your_channel_id_here"
        })

        self.assertIn("placeholder", message)

    def test_non_numeric_channel_id_is_rejected_without_echoing_it(self) -> None:
        message = self.error_text({
            "THINGSPEAK_CHANNEL_ID": "abc-NOTANUMBER"
        })

        self.assertIn("digits only", message)
        self.assertNotIn("abc-NOTANUMBER", message)

    def test_placeholder_read_key_is_rejected(self) -> None:
        env = {
            **GOOD_ENV,
            "THINGSPEAK_READ_API_KEY": "your_read_api_key_here",
        }

        self.assertIn(
            "THINGSPEAK_READ_API_KEY",
            self.error_text(env),
        )

    def test_secret_never_appears_in_error_messages(self) -> None:
        # Cause an unrelated error while a key is set.
        (self.root / "config" / "settings.toml").unlink()

        message = self.error_text({
            **GOOD_ENV,
            "THINGSPEAK_READ_API_KEY": "SUPERSECRETKEY",
        })

        self.assertNotIn("SUPERSECRETKEY", message)


class TomlProblemTests(TempProjectTestCase):

    def test_missing_settings_file(self) -> None:
        (self.root / "config" / "settings.toml").unlink()

        message = self.error_text(GOOD_ENV)

        self.assertIn("settings file was not found", message)

    def test_malformed_settings_file(self) -> None:
        self.write(
            "config/settings.toml",
            '[app]\nname = "Oops\n',
        )

        self.assertIn("not valid TOML", self.error_text(GOOD_ENV))

    def test_missing_mapping_file(self) -> None:
        (self.root / "config" / "thingspeak_mapping.toml").unlink()

        self.assertIn(
            "mapping file was not found",
            self.error_text(GOOD_ENV),
        )

    def test_malformed_mapping_file(self) -> None:
        self.write(
            "config/thingspeak_mapping.toml",
            "[meta\nmapping_version = 1",
        )

        self.assertIn("not valid TOML", self.error_text(GOOD_ENV))

    def test_missing_section_and_key(self) -> None:
        self.write(
            "config/settings.toml",
            '[app]\nname = "X"\n',
        )

        message = self.error_text(GOOD_ENV)

        self.assertIn("missing 'timezone'", message)
        self.assertIn("needs a [paths] section", message)

    def test_unknown_timezone(self) -> None:
        text = (
            PROJECT_ROOT / "config" / "settings.toml"
        ).read_text(encoding="utf-8")

        self.write(
            "config/settings.toml",
            text.replace('"UTC"', '"Mars/Olympus"'),
        )

        self.assertIn("not recognised", self.error_text(GOOD_ENV))

    def test_invalid_log_level(self) -> None:
        text = (
            PROJECT_ROOT / "config" / "settings.toml"
        ).read_text(encoding="utf-8")

        self.write(
            "config/settings.toml",
            text.replace('"INFO"', '"LOUD"'),
        )

        self.assertIn(
            "log_level must be one of",
            self.error_text(GOOD_ENV),
        )

    def test_all_problems_are_reported_together(self) -> None:
        (self.root / "config" / "settings.toml").unlink()

        with self.assertRaises(ConfigError) as context:
            load_settings(self.root, {})

        self.assertGreaterEqual(
            len(context.exception.problems),
            2,
        )


class MappingTests(TempProjectTestCase):

    def test_shipped_mapping_matches_confirmed_hardware(self) -> None:
        """The shipped mapping must match the confirmed ESP32 firmware."""
        settings = load_settings(PROJECT_ROOT, GOOD_ENV)
        mapping = settings.mapping

        self.assertEqual(mapping.upload_interval_seconds, 20)
        self.assertEqual(set(mapping.fields), set(KNOWN_FIELD_NAMES))

        expected_statuses = {
            "temperature_c": "confirmed",
            "humidity_pct": "confirmed",
            "soil_raw": "not_available",
            "soil_moisture_pct": "confirmed",
            "light_raw": "confirmed",
            "light_status": "pending",
            "rain_raw": "not_available",
            "rain_status": "confirmed",
            "pump_state": "confirmed",
        }

        for name, expected in expected_statuses.items():
            self.assertEqual(
                mapping.fields[name].status,
                expected,
                name,
            )

        expected_fields = {
            "temperature_c": "field2",
            "humidity_pct": "field3",
            "soil_moisture_pct": "field1",
            "light_raw": "field4",
            "rain_status": "field5",
            "pump_state": "field6",
        }

        for name, expected in expected_fields.items():
            self.assertEqual(
                mapping.fields[name].details["thingspeak_field"],
                expected,
            )

        self.assertFalse(mapping.is_fully_pending())

    def test_invalid_status_is_rejected(self) -> None:
        text = (
            PROJECT_ROOT / "config" / "thingspeak_mapping.toml"
        ).read_text(encoding="utf-8")

        text = text.replace(
            'status = "pending"',
            'status = "maybe"',
            1,
        )

        self.write("config/thingspeak_mapping.toml", text)

        self.assertIn(
            "'status' must be one of",
            self.error_text(GOOD_ENV),
        )

    def test_unknown_field_name_is_rejected(self) -> None:
        text = (
            PROJECT_ROOT / "config" / "thingspeak_mapping.toml"
        ).read_text(encoding="utf-8")

        text = text.replace(
            "[fields.soil_raw]",
            "[fields.soil_rwa]",
        )

        self.write("config/thingspeak_mapping.toml", text)

        self.assertIn(
            "unknown field name 'soil_rwa'",
            self.error_text(GOOD_ENV),
        )

    def test_confirmed_field_needs_a_valid_thingspeak_field(self) -> None:
        text = (
            PROJECT_ROOT / "config" / "thingspeak_mapping.toml"
        ).read_text(encoding="utf-8")

        text = text.replace(
            'thingspeak_field = "field2"',
            'thingspeak_field = "pending"',
            1,
        )

        text = text.replace(
            'unit_or_meaning = "Air temperature in degrees Celsius"',
            'unit_or_meaning = "pending"',
            1,
        )

        self.write("config/thingspeak_mapping.toml", text)

        message = self.error_text(GOOD_ENV)

        self.assertIn("field1 ... field8", message)
        self.assertIn("unit_or_meaning", message)

    def test_a_properly_confirmed_field_is_accepted(self) -> None:
        """A confirmed field with valid mapping details is accepted."""
        text = (
            PROJECT_ROOT / "config" / "thingspeak_mapping.toml"
        ).read_text(encoding="utf-8")

        text = text.replace(
            'thingspeak_field = "field2"',
            'thingspeak_field = "field8"',
            1,
        )

        self.write("config/thingspeak_mapping.toml", text)

        mapping = load_settings(self.root, GOOD_ENV).mapping

        self.assertEqual(
            mapping.fields["temperature_c"].details["thingspeak_field"],
            "field8",
        )
        self.assertEqual(
            mapping.fields["temperature_c"].status,
            "confirmed",
        )

    def test_bad_upload_interval_is_rejected(self) -> None:
        text = (
            PROJECT_ROOT / "config" / "thingspeak_mapping.toml"
        ).read_text(encoding="utf-8")

        text = text.replace(
            "upload_interval_seconds = 20",
            "upload_interval_seconds = -5",
            1,
        )

        self.write("config/thingspeak_mapping.toml", text)

        self.assertIn(
            "upload_interval_seconds",
            self.error_text(GOOD_ENV),
        )


if __name__ == "__main__":
    unittest.main()
