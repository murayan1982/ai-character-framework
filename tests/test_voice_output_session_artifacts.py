"""Offline coverage for standalone voice-output artifact ownership."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, chdir
from dataclasses import fields
from io import UnsupportedOperation
import os
from pathlib import Path
import sys
from threading import Event
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from framework import (
    VoiceArtifactRef,
    VoiceOutputRequest,
    VoiceOutputResult,
    create_voice_output_session,
)


class VoiceOutputSessionArtifactTests(unittest.TestCase):
    AUDIO = b"ID3fixture-audio"

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        setup = self.enterContext(ExitStack())
        setup.enter_context(patch.dict(os.environ, {
            "PYTHON_DOTENV_DISABLED": "1",
            "FRAMEWORK_VOICE_OUTPUT_REAL_TTS": "1",
            "FRAMEWORK_VOICE_OUTPUT_ALLOW_PROVIDER_EXECUTION": "1",
            "FRAMEWORK_VOICE_OUTPUT_PROVIDER": "elevenlabs",
        }))
        setup.enter_context(patch("socket.getaddrinfo", side_effect=AssertionError("Network disabled")))
        setup.enter_context(patch("socket.socket.connect", side_effect=AssertionError("Network disabled")))
        setup.enter_context(patch("socket.socket.connect_ex", side_effect=AssertionError("Network disabled")))

        self.convert = Mock(side_effect=lambda **kwargs: iter((self.AUDIO[:3], self.AUDIO[3:])))
        sdk = ModuleType("elevenlabs.client")
        sdk.ElevenLabs = Mock(return_value=SimpleNamespace(
            text_to_speech=SimpleNamespace(convert=self.convert),
        ))
        settings = ModuleType("config.settings")
        settings.ELEVENLABS_API_KEY = "offline-fixture"
        settings.TTS_MODEL_ID = "offline-model"
        settings.VOICE_ID = "offline-voice"
        settings.require_tts_settings = Mock()
        calibration = ModuleType("config.calibration")
        calibration.SIMILARITY_BOOST = 0.5
        calibration.VOICE_STABILITY = 0.5
        calibration.VOICE_STYLE = 0.0
        setup.enter_context(patch.dict(sys.modules, {
            "elevenlabs": ModuleType("elevenlabs"),
            "elevenlabs.client": sdk,
            "config.settings": settings,
            "config.calibration": calibration,
        }))

    def make_session(self, **options):
        return self.enterContext(create_voice_output_session(
            artifact_dir=options.pop("artifact_dir", self.root),
            **options,
        ))

    def speak(self, session):
        result = session.speak(VoiceOutputRequest("Offline fixture"))
        self.assertEqual(result.request_state, "generated")
        self.assertTrue(result.audio_ready)
        self.assertEqual(result.audio_format, "mp3")
        self.assertIsNone(result.audio_url)
        self.assertEqual(result.audio_handoff_kind, "audio_artifact_ref")
        self.assertIsInstance(result.audio_artifact_ref, VoiceArtifactRef)
        return result

    def test_read_stored_bytes_without_exposing_a_path_then_delete(self):
        session = self.make_session()
        result = self.speak(session)
        ref = result.audio_artifact_ref
        self.assertEqual({field.name for field in fields(VoiceOutputResult)}, {
            "request_state", "audio_ready", "audio_format", "audio_url",
            "audio_artifact_ref", "message", "public_metadata",
        })
        self.assertNotIn(str(self.root), repr(result))
        with session.open_artifact(ref) as audio:
            self.assertEqual(audio.read(3), b"ID3")
            self.assertEqual(audio.read(), self.AUDIO[3:])
            self.assertEqual(audio.seek(0), 0)
            self.assertEqual(audio.read(), self.AUDIO)
            self.assertFalse(hasattr(audio, "name"))
            with self.assertRaises(UnsupportedOperation):
                audio.fileno()
            self.assertFalse(audio.writable())
            self.assertFalse(session.delete_artifact(ref))
        self.assertTrue(audio.closed)
        self.assertTrue(session.delete_artifact(ref))
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse(session.delete_artifact(ref))
        with self.assertRaisesRegex(FileNotFoundError, "unavailable in this session"):
            with session.open_artifact(ref):
                self.fail("Deleted artifact was opened")
        self.convert.assert_called_once()

    def test_same_directory_does_not_share_ownership_with_other_sessions(self):
        owner = self.make_session()
        other = self.make_session()
        owned = self.speak(owner).audio_artifact_ref
        foreign = self.speak(other).audio_artifact_ref
        unknown = VoiceArtifactRef.from_id("fw_voice_artifact_" + "0" * 32)
        unsupported_id = VoiceArtifactRef.from_id("another-provider-reference")
        for ref in (foreign, unknown, unsupported_id):
            with self.subTest(ref=ref):
                self.assertFalse(owner.delete_artifact(ref))
                with self.assertRaisesRegex(FileNotFoundError, "unavailable in this session"):
                    with owner.open_artifact(ref):
                        self.fail("Unowned artifact was opened")
        self.assertTrue(owner.delete_artifact(owned))
        self.assertTrue(other.delete_artifact(foreign))

    def test_multiple_artifacts_and_concurrent_read_contexts(self):
        session = self.make_session()
        first = self.speak(session).audio_artifact_ref
        second = self.speak(session).audio_artifact_ref
        with session.open_artifact(first) as outer:
            with session.open_artifact(first) as inner:
                self.assertEqual(inner.read(), self.AUDIO)
                self.assertTrue(session.delete_artifact(second))
            self.assertFalse(session.delete_artifact(first))
            self.assertEqual(outer.read(), self.AUDIO)
        self.assertTrue(session.delete_artifact(first))

    def test_close_before_synthesis_completion_discards_late_artifact(self):
        session = self.make_session()
        started = Event()
        release_provider = Event()
        wrote_audio = Event()

        def blocked_convert(**kwargs):
            started.set()
            if not release_provider.wait(timeout=5):
                raise TimeoutError("Test did not release the provider")
            return stream()

        def stream():
            yield self.AUDIO
            # Reaching here means the real FW store consumed the SDK's bytes.
            if len(list(self.root.glob("*.mp3"))) == 1:
                wrote_audio.set()

        self.convert.side_effect = blocked_convert
        with ThreadPoolExecutor(max_workers=2) as executor:
            pending = executor.submit(session.speak, VoiceOutputRequest("Offline fixture"))
            try:
                self.assertTrue(started.wait(timeout=2))
                executor.submit(session.close).result(timeout=2)
                self.assertTrue(session.is_closed)
                self.assertFalse(pending.done())
            finally:
                release_provider.set()
            result = pending.result(timeout=2)

        self.assertTrue(wrote_audio.is_set())
        self.assertFalse(result.audio_ready)
        self.assertIsNone(result.audio_artifact_ref)
        self.assertIsNone(result.audio_url)
        self.assertEqual(result.audio_handoff_kind, "none")
        self.assertEqual(result.public_metadata["public_error_code"], "session_closed")
        self.assertEqual(list(self.root.glob("*.mp3")), [])

    def test_close_rejects_new_operations_and_preserves_legacy_handoff(self):
        session = self.make_session()
        ref = self.speak(session).audio_artifact_ref
        unopened = session.open_artifact(ref)
        with session.open_artifact(ref) as reader:
            session.close()
            self.assertEqual(reader.read(), self.AUDIO)
            with self.assertRaisesRegex(RuntimeError, "session is closed"):
                with unopened:
                    self.fail("Closed session opened an artifact")
            with self.assertRaisesRegex(RuntimeError, "session is closed"):
                session.delete_artifact(ref)
        self.assertEqual(len(list(self.root.glob("*.mp3"))), 1)

    def test_relative_artifact_dir_is_resolved_when_synthesis_starts(self):
        session = self.make_session(artifact_dir=Path("generated"))
        with chdir(self.root):
            ref = self.speak(session).audio_artifact_ref
        with session.open_artifact(ref) as reader:
            self.assertEqual(reader.read(), self.AUDIO)
        self.assertTrue(session.delete_artifact(ref))
        self.assertEqual(list((self.root / "generated").iterdir()), [])

    def test_disabled_session_creates_no_directory_or_artifact(self):
        artifact_dir = self.root / "untouched"
        session = self.make_session(artifact_dir=artifact_dir, real_tts_enabled=False)
        result = session.create_output("Offline fixture")
        self.assertFalse(result.audio_ready)
        self.assertIsNone(result.audio_artifact_ref)
        self.assertFalse(artifact_dir.exists())
        self.convert.assert_not_called()
