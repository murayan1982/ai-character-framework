import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from pathlib import Path

from config import calibration
from framework.text_generation_settings import (
    InvalidGenerationSettings,
    TextGenerationSettings,
    UnsupportedGenerationLimit,
    validate_output_limit,
)


class TextGenerationSettingsTests(unittest.TestCase):
    def test_default_and_none_preserve_implicit_limit(self):
        default = TextGenerationSettings()
        self.assertEqual(default, TextGenerationSettings(max_output_tokens=None))
        self.assertEqual(default.max_output_tokens, 1000)
        self.assertIs(default.max_output_tokens_explicit, False)
        self.assertEqual(default.response_mode, "character")

    def test_explicit_limits_and_raw_mode(self):
        for value in (1, 1000, 8192):
            with self.subTest(value=value):
                settings = TextGenerationSettings(max_output_tokens=value, response_mode="raw")
                self.assertEqual(settings.max_output_tokens, value)
                self.assertIs(settings.max_output_tokens_explicit, True)
                self.assertEqual(settings.response_mode, "raw")

    def test_invalid_limits(self):
        for value in (0, -1, True, False, "8192", 8192.0, "", [], {}):
            with self.subTest(value=value), self.assertRaises(InvalidGenerationSettings):
                TextGenerationSettings(max_output_tokens=value)

    def test_invalid_modes(self):
        for mode in (None, "", "RAW", "Character", " raw ", "other", True, 1, 1.5, [], {}):
            with self.subTest(mode=mode), self.assertRaises(InvalidGenerationSettings):
                TextGenerationSettings(response_mode=mode)

    def test_only_explicit_requests_add_a_capability_check(self):
        validate_output_limit(TextGenerationSettings(), supported_max=999)
        with self.assertRaises(UnsupportedGenerationLimit):
            validate_output_limit(TextGenerationSettings(max_output_tokens=1000), supported_max=999)

    def test_candidate_boundaries_without_clamping(self):
        for limit in (65536, 128000):
            with self.subTest(limit=limit):
                exact = TextGenerationSettings(max_output_tokens=limit)
                validate_output_limit(exact, supported_max=limit)
                over = TextGenerationSettings(max_output_tokens=limit + 1)
                with self.assertRaises(UnsupportedGenerationLimit):
                    validate_output_limit(over, supported_max=limit)
                self.assertEqual(over.max_output_tokens, limit + 1)
                validate_output_limit(over, supported_max=limit + 1)

    def test_invalid_resolved_limit(self):
        settings = TextGenerationSettings(max_output_tokens=1)
        for limit in (None, True, 0, -1, "8192", 8192.0):
            with self.subTest(limit=limit), self.assertRaises(UnsupportedGenerationLimit):
                validate_output_limit(settings, supported_max=limit)

    def test_frozen_and_explicit_flag_cannot_be_injected(self):
        settings = TextGenerationSettings()
        for field in ("max_output_tokens", "max_output_tokens_explicit", "response_mode"):
            with self.subTest(field=field), self.assertRaises(FrozenInstanceError):
                setattr(settings, field, None)
        with self.assertRaises(TypeError):
            TextGenerationSettings(max_output_tokens=8192, max_output_tokens_explicit=False)

    def test_alternating_and_concurrent_instances(self):
        def build(raw):
            if raw:
                return TextGenerationSettings(max_output_tokens=8192, response_mode="raw")
            return TextGenerationSettings()

        inputs = [False, True] * 32
        sequential = list(map(build, inputs))
        with ThreadPoolExecutor(max_workers=4) as pool:
            concurrent = list(pool.map(build, inputs))
        for raw, first, second in zip(inputs, sequential, concurrent):
            self.assertIsNot(first, second)
            self.assertEqual(first, second)
            self.assertEqual(first.max_output_tokens, 8192 if raw else 1000)
            self.assertIs(first.max_output_tokens_explicit, raw)
            self.assertEqual(first.response_mode, "raw" if raw else "character")
        self.assertEqual(calibration.MAX_TOKENS_NORMAL, 1000)

    def test_errors_do_not_render_inputs(self):
        class Trap:
            def __repr__(self):
                raise AssertionError("repr called")

        secret = "fake-private-prompt"
        for value in (Trap(), secret):
            for key in ("max_output_tokens", "response_mode"):
                with self.assertRaises(InvalidGenerationSettings) as caught:
                    TextGenerationSettings(**{key: value})
                self.assertNotIn(secret, str(caught.exception))
            with self.assertRaises(UnsupportedGenerationLimit) as caught:
                validate_output_limit(TextGenerationSettings(), supported_max=value)
            self.assertNotIn(secret, str(caught.exception))

    def test_clean_import_and_root_manifest(self):
        code = """
import json
import sys
from pathlib import Path
import framework.text_generation_settings

forbidden = ("openai", "google.genai", "xai_sdk", "elevenlabs", "pyvts",
             "pyaudio", "speech_recognition", "dotenv", "config.secrets")
for name in forbidden:
    assert name not in sys.modules, name
manifest = json.loads(Path("docs/v600_root_public_api_manifest.json").read_text(encoding="utf-8"))
assert len(framework.__all__) == 127
assert sorted(framework.__all__) == sorted(manifest["root_public_exports"])
"""
        subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=Path(__file__).resolve().parents[1],
            check=True,
        )
