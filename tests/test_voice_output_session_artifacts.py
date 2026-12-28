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


# FW-611-03: the original class above retains the seven VM-5l execution IDs.
from contextlib import contextmanager
import errno
import io
import logging
from threading import Barrier, Thread, enumerate as threads

from framework.audio import _artifact_access as access
from framework.audio import _provider_adapter as provider
from framework.audio import voice_output as output
from framework import voice_artifacts as artifacts


class _Paused:
    """A one-shot rendezvous with an explicit release, even on assertion failure."""
    def __init__(self):
        self.arrived = Event()
        self.resume = Event()

    def wait(self):
        self.arrived.set()
        if not self.resume.wait(5):
            raise AssertionError("worker did not receive release")

    def reached(self):
        if not self.arrived.wait(5):
            raise AssertionError("worker did not reach rendezvous")


class VoiceOutputArtifactContractTests(unittest.TestCase):
    AUDIO = VoiceOutputSessionArtifactTests.AUDIO
    make_session = VoiceOutputSessionArtifactTests.make_session
    speak = VoiceOutputSessionArtifactTests.speak

    def setUp(self):
        VoiceOutputSessionArtifactTests.setUp(self)
        self.enterContext(patch.dict(os.environ, {
            "FRAMEWORK_VOICE_OUTPUT_ARTIFACT_DIR": "",
        }))
        self.sessions = []
        self.handled = []
        self.initial_threads = set(threads())
        self.log = self.enterContext(patch.object(access._LOG, "log"))
        self.addCleanup(self._verify)
        self.addCleanup(self._check_reservations)

    def _check_reservations(self):
        for store in self.sessions:
            self.assertFalse(store.reserved)
            self.assertTrue(all(not e.readers and not e.deleting for e in store.entries.values()))

    def _verify(self):
        self.assertEqual(set(threads()) - self.initial_threads, set())
        if not getattr(self, "unavailable", False):
            self.assertEqual(self.convert.call_count, self.expected)
        remaining = [p for p in self.root.rglob("*") if p.is_file() or p.is_symlink()]
        print("OBSERVED", self.id(), "SDK", self.convert.call_count, "files", len(remaining),
              "handles", len(self.handled))
        self.assertEqual(len(remaining), self.remaining)
        for handle in self.handled:
            handle.close()
        for path in remaining:
            path.unlink()
        self.assertTrue(all(handle.closed for handle in self.handled))
        self.assertFalse(any(p.is_file() or p.is_symlink() for p in self.root.rglob("*")))
        print("FIXTURE_CLEAN", self.id(), "files=0 handles=0 workers=0 reservations=0")

    def _session(self, **kwargs):
        session = self.make_session(**kwargs)
        original = session._finish

        def finish(request, operation, result):
            if operation and operation.backend and operation.backend not in self.sessions:
                self.sessions.append(operation.backend)
            return original(request, operation, result)

        session._finish = finish
        return session

    def _artifact(self):
        session = self._session()
        return session, self.speak(session).audio_artifact_ref

    def _delete(self, session, ref):
        self.assertTrue(session.delete_artifact(ref))

    def _failed(self, result, *, closed=False):
        self.assertFalse(result.audio_ready)
        self.assertEqual(result.request_state, "failed")
        self.assertIsNone(result.audio_artifact_ref)
        self.assertIsNone(result.audio_url)
        self.assertEqual(result.public_metadata.get("public_error_code") == "session_closed", closed)

    @contextmanager
    def _pause(self, owner, method, action, *, after=False, when=None):
        gate = _Paused()
        original = getattr(owner, method)

        def blocked(*args, **kwargs):
            if when is not None and not when(*args, **kwargs):
                return original(*args, **kwargs)
            if not after:
                gate.wait()
            value = original(*args, **kwargs)
            if after:
                gate.wait()
            return value

        with patch.object(owner, method, blocked), ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(action)
            try:
                gate.reached()
                print("SYNC", self.id(), method, "after" if after else "before")
                yield future
            finally:
                gate.resume.set()
            future.result(timeout=5)

    def _diagnostic(self, classification, attempts=1):
        self.log.assert_called_once()
        call = self.log.call_args
        self.assertEqual(call.kwargs["extra"]["classification"], classification)
        self.assertEqual(call.kwargs["extra"]["attempts"], attempts)
        self.assertNotIn(str(self.root), repr(call))
        self.assertNotIn("offline-fixture", repr(call))
        self.assertTrue(call.kwargs["extra"]["correlation"])

    def _case_N01(self, variant):
        choices = [self.root / name for name in ("explicit", "environment", "project", "temp")]
        os.environ["FRAMEWORK_VOICE_OUTPUT_ARTIFACT_DIR"] = str(choices[1]) if variant < 2 else " "
        project = choices[2] if variant < 3 else None
        root = [choices[0], choices[1], choices[2] / "temp" / "voice_output",
                choices[3] / "ai-character-framework" / "voice_output"][variant]
        with patch.object(provider.tempfile, "gettempdir", return_value=str(choices[3])):
            session = self._session(artifact_dir=choices[0] if variant == 0 else None,
                                    project_root=project)
            first = self.speak(session).audio_artifact_ref
            os.environ["FRAMEWORK_VOICE_OUTPUT_ARTIFACT_DIR"] = str(self.root / "new")
            with chdir(self.root):
                second = self.speak(session).audio_artifact_ref
            self.assertEqual(len(list(root.glob("*.mp3"))), 2)
            self._delete(session, first)
            self._delete(session, second)

    def _case_N02(self, variant):
        path = self.root / "unused"
        session = self._session(artifact_dir=path)
        if variant == 0:
            ref = VoiceArtifactRef.from_id("unknown")
            with self.assertRaises(FileNotFoundError):
                with session.open_artifact(ref):
                    self.fail()
            self.assertFalse(session.delete_artifact(ref))
        else:
            if variant in (2, 3):
                os.environ[provider._PROVIDER_ENV if variant == 2 else provider._PROVIDER_EXECUTION_ENV] = ""
            request = VoiceOutputRequest(" " if variant == 1 else "fixture",
                                         requested_audio_format="wav" if variant == 4 else "mp3")
            self.assertEqual(session.speak(request).request_state,
                             ("", "rejected", "unavailable", "skipped", "rejected")[variant])
        self.assertIsNone(session._artifact_store)
        self.assertFalse(path.exists())

    def _case_N03(self, variant):
        session = self._session(artifact_dir=None)
        os.environ[provider._ARTIFACT_DIR_ENV] = str(self.root / "first")
        self.convert.side_effect = [OSError("fixture"), iter([self.AUDIO])]
        self._failed(session.create_output("first"))
        os.environ[provider._ARTIFACT_DIR_ENV] = str(self.root / "second")
        ref = self.speak(session).audio_artifact_ref
        self.assertEqual(len(list((self.root / "first").glob("*"))), 1)
        self._delete(session, ref)

    def _case_N04(self, variant):
        session, ref = self._artifact()
        other = VoiceArtifactRef.from_id(ref.artifact_id, audio_format="wav", public_metadata={"x": "y"})
        with session.open_artifact(other) as audio:
            self.assertEqual(audio.read(), self.AUDIO)
        self.assertEqual(ref.audio_format, "mp3")
        self._delete(session, other)

    def _case_N05(self, variant):
        session = self._session()
        for error in (TypeError, RuntimeError):
            context = session.open_artifact("wrong")
            with self.assertRaises(error):
                with context:
                    self.fail()
            with self.assertRaises(error):
                session.delete_artifact("wrong")
            session.close()

    def _case_N06(self, variant):
        session, ref = self._artifact()
        context = session.open_artifact(ref)
        with context as audio:
            self.assertEqual(audio.read(0), b"")
            data = bytearray(3)
            self.assertEqual(audio.readinto(data), 3)
            self.assertEqual(audio.tell(), 3)
            self.assertEqual(audio.readline(), self.AUDIO[3:])
            with self.assertRaises(ValueError):
                audio.seek(-1)
            for method in (audio.write, audio.truncate):
                with self.assertRaises(UnsupportedOperation):
                    method(b"bad")
            audio.close()
            audio.close()
            with self.assertRaises(ValueError):
                audio.read()
            self.assertFalse(session.delete_artifact(ref))
        with self.assertRaises(RuntimeError):
            with context:
                self.fail()
        self._delete(session, ref)

    def _case_N07(self, variant):
        session, ref = self._artifact()
        path = next(self.root.glob("*.mp3"))
        path.unlink()
        if variant == 1:
            path.write_bytes(b"replacement")
        elif variant == 2:
            target = self.root / "foreign"
            target.write_bytes(b"foreign")
            try:
                path.symlink_to(target)
            except OSError:
                target.unlink()
                self.remaining = 0
                self.skipTest("OS does not allow symlinks")
        self._missing(session, ref)
        if variant == 1:
            self.assertEqual(path.read_bytes(), b"replacement")

    def _missing(self, session, ref):
        with self.assertRaises(FileNotFoundError):
            with session.open_artifact(ref):
                self.fail()
        self.assertFalse(session.delete_artifact(ref))

    def _case_N08(self, variant):
        session, ref = self._artifact()
        path = next(self.root.glob("*.mp3"))
        other = self.root / "replacement"
        other.write_bytes(b"replacement")
        with session.open_artifact(ref) as audio:
            try:
                other.replace(path)
            except PermissionError:
                other.unlink()
                self.remaining = 0
            self.assertEqual(audio.read(), self.AUDIO)
        self.assertEqual(session.delete_artifact(ref), self.remaining == 0)

    def _case_N09(self, variant):
        session = self._session()
        key = artifacts.VoiceArtifactId.new()
        with patch.object(artifacts.VoiceArtifactId, "new", return_value=key):
            if variant == 0:
                path = self.root / (key + ".mp3")
                path.write_bytes(b"foreign")
                self._failed(session.create_output("collision"))
                self.assertEqual(path.read_bytes(), b"foreign")
            else:
                barrier = Barrier(2, timeout=5)
                self.convert.side_effect = lambda **kw: (barrier.wait(), [self.AUDIO])[1]
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(session.create_output, "collision") for _ in range(2)]
                    results = [f.result(timeout=5) for f in futures]
                self.assertEqual(sum(r.is_generated for r in results), 1)
                self._delete(session, next(r.audio_artifact_ref for r in results if r.is_generated))

    @contextmanager
    def _n10a_fault(self, target):
        injected = []

        def deny(site, args, kwargs, parent=None):
            error = PermissionError(errno.EACCES, "fixture")
            injected.append(error)
            print("N10a fault", site, "args", args, "kwargs", kwargs,
                  "parent", parent, "exception", repr(error), "count", len(injected))
            raise error

        if os.name == "nt":
            original = Path.mkdir

            def mkdir(path, *args, **kwargs):
                if path == target:
                    deny("Path.mkdir", (str(path), *args), kwargs)
                return original(path, *args, **kwargs)

            injection = patch.object(Path, "mkdir", autospec=True, side_effect=mkdir)
        else:
            original = access.os
            parent = target.parent.stat()
            expected = (parent.st_dev, parent.st_ino)

            class DirectoryFault:
                def __getattr__(self, name):
                    return getattr(original, name)

                def mkdir(self, name, *args, **kwargs):
                    fd = kwargs.get("dir_fd")
                    if name == target.name and fd is not None:
                        actual = os.fstat(fd)
                        identity = (actual.st_dev, actual.st_ino)
                        if identity == expected:
                            deny("os.mkdir", (name, *args), kwargs, identity)
                    return original.mkdir(name, *args, **kwargs)

            scoped = DirectoryFault()
            # Preserve the native capability check for the delegated mkdir.
            if original.mkdir in original.supports_dir_fd:
                scoped.supports_dir_fd = original.supports_dir_fd | {scoped.mkdir}
            injection = patch.object(access, "os", scoped)

        with injection:
            yield
        self.assertEqual(len(injected), 1, "N10a fault injection must occur exactly once")

    def _case_N10(self, variant):
        target = self.root / "new"
        session = self._session(artifact_dir=target)
        injection = (patch.object(access._OwnedFile, "create", side_effect=PermissionError())
                     if variant else self._n10a_fault(target))
        with injection, patch.object(access._OwnedFile, "remove") as remove:
            self._failed(session.create_output("fixture"))
            remove.assert_not_called()

    def _case_N11(self, variant):
        session = self._session()
        if variant == 0:
            def chunks():
                yield self.AUDIO
                raise OSError("fixture")
            self.convert.side_effect = lambda **kw: chunks()
            self._failed(session.create_output("fixture"))
        elif variant in (1, 2, 3):
            method = ("write", "flush", "close")[variant - 1]
            original = access._OwnedFile.create

            def broken(owned):
                stream = original(owned)
                proxy = Mock(wraps=stream)
                if method == "write":
                    proxy.write.return_value = 0
                elif method == "flush":
                    proxy.flush.side_effect = OSError()
                else:
                    def fail_close():
                        stream.close()
                        proxy.closed = True
                        raise OSError()
                    proxy.close.side_effect = fail_close
                proxy.closed = False
                if method != "close":
                    def close():
                        stream.close()
                        proxy.closed = True
                    proxy.close.side_effect = close
                return proxy

            with patch.object(access._OwnedFile, "create", broken):
                self._failed(session.create_output("fixture"))
        else:
            target, method = (VoiceArtifactRef, "from_id") if variant == 4 else (access._OwnedFile, "open")
            with patch.object(target, method, side_effect=OSError()):
                self._failed(session.create_output("fixture"))

    def _case_N12(self, variant):
        session = self._session()
        original = output.VoiceOutputResult

        def fail_generated(*args, **kwargs):
            if kwargs.get("request_state") == "generated":
                raise OSError("fixture")
            return original(*args, **kwargs)

        with patch.object(output, "VoiceOutputResult", side_effect=fail_generated):
            self._failed(session.create_output("fixture"))

    def _case_N13(self, variant):
        session, ref = self._artifact()
        args = {"return_value": False} if not variant else {"side_effect": PermissionError()}
        with patch.object(access._OwnedFile, "remove", **args) as remove:
            self.assertFalse(session.delete_artifact(ref))
            remove.assert_called_once()
        self._delete(session, ref)

    def _read_failure(self, method):
        session, ref = self._artifact()
        cause = OSError("private " + str(self.root))
        if method == "open":
            with patch.object(access._OwnedFile, "open", side_effect=cause), self.assertRaises(OSError) as error:
                with session.open_artifact(ref):
                    self.fail()
        else:
            with session.open_artifact(ref) as stream:
                action = {"readinto1": lambda: stream.readinto1(bytearray(2)),
                          "seek": lambda: stream.seek(0), "next": lambda: next(stream)}
                op = action.get(method, getattr(stream, method, None))
                with patch.object(stream._stream, "readline" if method == "next" else method,
                                  side_effect=cause), self.assertRaises(OSError) as error:
                    op()
        self.assertNotIn("private", repr(error.exception))
        self.assertIsNone(error.exception.__cause__)
        self.assertIsNone(error.exception.__context__)
        self._delete(session, ref)

    def _case_N14(self, variant):
        self._read_failure(("open", "read", "seek", "tell")[variant])

    def _case_N15(self, variant):
        session, ref = self._artifact()
        with self.assertRaises(ValueError if not variant else OSError):
            with session.open_artifact(ref) as stream:
                raw = stream._stream
                close = raw.close
                def bad_close():
                    close()
                    raise OSError("private")
                self.enterContext(patch.object(raw, "close", bad_close))
                if not variant:
                    raise ValueError("host")
        self._diagnostic("release_failed")
        self._delete(session, ref)

    def _case_N16(self, variant):
        session = self._session()
        with self._pause(access._Request, "release", lambda: self.speak(session)):
            session.close()

    def _case_N17(self, variant):
        session = self._session()
        with self._pause(access._Request, "store", lambda: session.create_output("fixture"),
                         after=bool(variant)) as future:
            session.close()
        self._failed(future.result(), closed=True)

    def _case_N18(self, variant):
        session, ref = self._artifact()
        barrier = Barrier(3, timeout=5)
        done = Event()

        def convert(**kw):
            barrier.wait()
            if not done.wait(5):
                raise AssertionError("missing release")
            return [self.AUDIO]

        self.convert.side_effect = convert
        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = [pool.submit(session.create_output, "fixture") for _ in range(2)]
            try:
                barrier.wait()
                session.close()
            finally:
                done.set()
            for job in pending:
                self._failed(job.result(timeout=5), closed=True)
        self.assertEqual(next(self.root.glob("*.mp3")).stem, ref.artifact_id)

    def _case_N19(self, variant):
        session, ref = self._artifact()
        if not variant:
            context = session.open_artifact(ref)
            with self._pause(access._OwnedFile, "open", context.__enter__) as future:
                self.assertFalse(session.delete_artifact(ref))
            self.assertEqual(future.result().read(), self.AUDIO)
            context.__exit__(None, None, None)
            self._delete(session, ref)
        else:
            with self._pause(access._OwnedFile, "remove", lambda: session.delete_artifact(ref)) as future:
                self._missing(session, ref)
            self.assertTrue(future.result())
            self.assertFalse(session.delete_artifact(ref))

    def _case_N20(self, variant):
        session, ref = self._artifact()
        barrier = Barrier(2, timeout=5)
        first_done = Event()
        gate = _Paused()

        def reader(last):
            with session.open_artifact(ref):
                barrier.wait()
                if last:
                    self.assertTrue(first_done.wait(5))
                    gate.wait()
            if not last:
                first_done.set()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(reader, last) for last in (False, True)]
            try:
                gate.reached()
                self.assertFalse(session.delete_artifact(ref))
            finally:
                gate.resume.set()
            for job in jobs:
                job.result(timeout=5)
        self._delete(session, ref)

    def _case_N21(self, variant):
        session, ref = self._artifact()
        def read():
            with session.open_artifact(ref) as stream:
                return stream.read()

        with self._pause(access._OwnedFile, "open", read) as future:
            session.close()
        self.assertEqual(future.result(), self.AUDIO)
        with self.assertRaises(RuntimeError):
            with session.open_artifact(ref):
                self.fail()
        with self.assertRaises(RuntimeError):
            session.delete_artifact(ref)

    def _case_N22(self, variant):
        session = self._session()
        barrier = Barrier(2, timeout=5)
        def finish(method):
            barrier.wait()
            method()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(finish, method) for method in (session.close, session.dispose)]
            for job in jobs:
                job.result(timeout=5)
        session.close()
        self.assertTrue(session.is_closed)
        self.assertIsNotNone(session.last_close_result)

    def _late(self, session, effect):
        with self._pause(access._Request, "store", lambda: session.create_output("fixture"), after=True) as future:
            session.close()
            effect()
        self._failed(future.result(), closed=True)

    def _case_N23(self, variant):
        session = self._session()
        original = access._OwnedFile.remove
        def remove(owned):
            if not variant and mock.call_count == 2:
                return original(owned)
            raise OSError(errno.EBUSY, "fixture")

        with patch.object(access._OwnedFile, "remove", autospec=True, side_effect=remove) as mock:
            self._late(session, lambda: None)
            self.assertEqual(mock.call_count, 2)
        self._diagnostic("busy" if variant else "deleted", 2)

    def _case_N24(self, variant):
        session = self._session()
        if not variant:
            with patch.object(access._OwnedFile, "remove", side_effect=PermissionError()):
                self._late(session, lambda: None)
            self._diagnostic("denied")
        else:
            def effect():
                path = next(self.root.glob("*.mp3"))
                if variant == 1:
                    path.unlink()
                else:
                    other = self.root / "replacement"
                    other.write_bytes(b"replacement")
                    other.replace(path)

            self._late(session, effect)
            if variant == 2:
                self._diagnostic("identity_changed")
            else:
                self.log.assert_not_called()

    def _case_N25(self, variant):
        session, ref = self._artifact()
        gate = _Paused()
        def chunks():
            yield self.AUDIO
            gate.wait()
            raise OSError("fixture")
        self.convert.side_effect = lambda **kw: chunks()
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(session.create_output, "fixture")
            try:
                gate.reached()
                with session.open_artifact(ref) as audio:
                    self.assertEqual(audio.read(), self.AUDIO)
                session.close()
            finally:
                gate.resume.set()
            self._failed(job.result(timeout=5), closed=True)

    def _case_N26(self, variant):
        session = self._session()
        self.log.side_effect = RuntimeError("fixture")
        with patch.object(access._OwnedFile, "remove", return_value=False):
            self._late(session, lambda: None)
        self.assertEqual(session._cleanup_count, 1)
        self.assertEqual(session._last_cleanup[0], "unclassified_false")

    def _case_N27(self, variant):
        injected = artifacts.FileVoiceArtifactStore(self.root) if not variant else None
        adapter = provider.create_voice_output_adapter(
            real_tts_enabled=True, project_root=self.root, artifact_dir=self.root, artifact_store=injected)
        if injected:
            self.assertIs(adapter._artifact_store, injected)
        result = adapter.synthesize(VoiceOutputRequest("fixture"))
        self.assertTrue(result.is_generated)
        self.assertTrue(adapter._artifact_store.delete(result.audio_artifact_ref))

    def _case_N28(self, variant):
        session = self._session()
        result = VoiceOutputResult("generated", True, "mp3", audio_url="https://example.invalid/audio")
        with patch.object(provider, "create_voice_output_adapter",
                          return_value=Mock(synthesize=Mock(return_value=result))):
            self.assertIs(session.create_output("fixture"), result)

    def _case_N29(self, variant):
        from tests import test_end_to_end_stale_control_b as realtime

        store = artifacts.FileVoiceArtifactStore(self.root)
        adapter = provider.create_voice_output_adapter(
            real_tts_enabled=True, project_root=self.root, artifact_store=store)
        gate = realtime._RecordingGate()
        context = realtime._text_context(gate)
        stage = realtime.CancelableProviderNeutralVoiceSynthesisStage(
            adapter, artifact_store=store, generation_gate=gate)

        def synthesize():
            return stage.start(context=context, request=VoiceOutputRequest("fixture")).result

        if variant == 2:
            def broken():
                yield self.AUDIO
                raise OSError("fixture")
            self.convert.side_effect = lambda **kw: broken()
            self._failed(synthesize())
            self.assertFalse(store._records)
            return
        if variant == 1:
            with self._pause(adapter, "synthesize", synthesize) as pending:
                gate.advance(realtime.GenerationAdvanceReason.INTERRUPT)
            self.assertEqual(pending.result().request_state, "stale")
            self.assertFalse(pending.result().has_audio_handoff)
        else:
            result = synthesize()
            self.assertTrue(result.is_generated)
            self.assertEqual(store.resolve(result.audio_artifact_ref).generation_id, context.generation_id)
            store.invalidate_generation(context.generation_id)
        record, = [stored.record for stored in store._records.values()]
        self.assertEqual(record.state, artifacts.VoiceArtifactState.INVALIDATED)
        self._missing(self._session(), record.ref)
        self.assertTrue(store.delete(record.ref))

    def _case_N30(self, variant):
        session = self._session()

        def adapter(**kwargs):
            def synthesize(request):
                kwargs["artifact_store"].store(self.AUDIO, audio_format="mp3")
                return VoiceOutputResult("generated", True, "mp3", audio_url="https://example.invalid/")
            return SimpleNamespace(synthesize=synthesize)

        with patch.object(provider, "create_voice_output_adapter", side_effect=adapter):
            self._failed(session.create_output("fixture"))

    def _case_N31(self, variant):
        session, ref = self._artifact()
        with self.assertRaises(OSError):
            with session.open_artifact(ref) as stream:
                raw = stream._stream
                self.handled.append(raw)
                stream._stream = Mock(closed=False, close=Mock(side_effect=OSError("fixture")))
        self.assertTrue(stream.closed)
        self.assertFalse(raw.closed)
        with self.assertRaises(OSError):
            with session.open_artifact(ref):
                self.fail()
        self.assertFalse(session.delete_artifact(ref))
        self._diagnostic("release_failed")

    def _case_N32(self, variant):
        session = self._session()
        with patch.object(access, "_check_platform", side_effect=access._Unknown()):
            self._failed(session.create_output("fixture"))

    def _case_N33(self, variant):
        session = self._session()
        self.convert.side_effect = OSError("failure")
        with self._pause(session, "_finish", lambda: session.create_output("fixture")) as job:
            session.close()
        self._failed(job.result(), closed=True)

    def _case_N34(self, variant):
        try:
            raise LookupError("host")
        except LookupError as host:
            session, ref = self._artifact()
            with self.assertRaises(OSError) as error:
                if not variant:
                    with patch.object(access._OwnedFile, "open", side_effect=OSError("internal")):
                        with session.open_artifact(ref):
                            self.fail()
                else:
                    with session.open_artifact(ref) as audio:
                        with patch.object(audio._stream, "read", side_effect=OSError("internal")):
                            audio.read()
            self.assertNotIn("internal", repr(error.exception))
            self.assertNotIn("private", repr(error.exception))
            self._delete(session, ref)

    def _case_N35(self, variant):
        session, ref = self._artifact()
        key = (provider._PROVIDER_EXECUTION_ENV, provider._PROVIDER_ENV)[variant]
        os.environ[key] = ""
        self.assertEqual(session.create_output("fixture").request_state, ("skipped", "unavailable")[variant])
        self._delete(session, ref)

    def _case_N36(self, variant):
        session = self._session(artifact_dir=None)
        key = (provider._PROVIDER_EXECUTION_ENV, provider._PROVIDER_ENV)[variant]
        value = os.environ[key]
        os.environ[provider._ARTIFACT_DIR_ENV] = str(self.root / "first")
        with self._pause(access._Location, "preflight", lambda: session.create_output("fixture")) as pending:
            os.environ[key] = ""
        self.assertEqual(pending.result().request_state, ("skipped", "unavailable")[variant])
        self.convert.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse(session._artifact_store.entries)
        os.environ[key] = value
        os.environ[provider._ARTIFACT_DIR_ENV] = str(self.root / "second")
        with chdir(self.root):
            ref = self.speak(session).audio_artifact_ref
        self.assertTrue((self.root / "first").is_dir())
        self._delete(session, ref)

    def _case_N37(self, variant):
        os.environ[provider._ARTIFACT_DIR_ENV] = str(self.root / "shared") if variant == 1 else ""
        session = self._session(artifact_dir=self.root / "dedicated" if not variant else None,
                                project_root=self.root if variant == 2 else None)
        if variant:
            (self.root / "foreign").write_bytes(b"other")
        with patch.object(provider.tempfile, "gettempdir", return_value=str(self.root)), \
                patch.object(access._OwnedFile, "remove", side_effect=PermissionError()):
            self._late(session, lambda: None)
        self._diagnostic("denied")
        self.assertIsNone(session._artifact_store)
        if variant:
            self.assertEqual((self.root / "foreign").read_bytes(), b"other")
            (self.root / "foreign").unlink()

    def _case_N38(self, variant):
        session = self._session()
        with patch.object(access._OwnedFile, "remove", return_value=False) as remove:
            self._late(session, lambda: None)
            remove.assert_called_once()
        self._diagnostic("unclassified_false")

    def _case_N39(self, variant):
        session = self._session()
        target, method = (VoiceArtifactRef, "from_id") if not variant else (access._OwnedFile, "open")
        gate = _Paused()

        def fail(*args, **kwargs):
            gate.wait()
            raise OSError("fixture")

        with patch.object(target, method, side_effect=fail), ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(session.create_output, "fixture")
            try:
                gate.reached()
                key, = session._artifact_store.reserved
                self._missing(session, VoiceArtifactRef(str(key)))
            finally:
                gate.resume.set()
            self._failed(future.result(timeout=5))

    def _case_N40(self, variant):
        session, ref = self._artifact()
        original = provider.create_voice_output_adapter

        def broken_adapter(**kwargs):
            adapter = original(**kwargs)
            synthesize = adapter.synthesize

            def fail_after_registration(request):
                synthesize(request)
                raise OSError("fixture")

            adapter.synthesize = fail_after_registration
            return adapter

        with patch.object(provider, "create_voice_output_adapter", broken_adapter), \
                self._pause(access._Request, "release", lambda: session.create_output("fixture"),
                            when=lambda op, *args: op.recovery) as job:
            key, = session._artifact_store.reserved
            self._missing(session, VoiceArtifactRef(str(key)))
            self.assertIn(ref.artifact_id, session._artifact_store.entries)
            session.close()
        self._failed(job.result())
        self.assertEqual(next(self.root.glob("*.mp3")).stem, ref.artifact_id)

    def _case_N41(self, variant):
        session = self._session()
        self.convert.side_effect = lambda **kw: iter([self.AUDIO, None])
        with self._pause(session, "_finish", lambda: session.create_output("fixture"),
                         after=not variant) as job:
            session.close()
        self._failed(job.result(), closed=bool(variant))

    def _case_N42(self, variant):
        session, ref = self._artifact()
        with session.open_artifact(ref) as stream:
            it, read = iter(stream), stream.read
            if not variant:
                stream.close()
                self.assertFalse(session.delete_artifact(ref))
        for method in (read, lambda: next(it), stream.tell, stream.readable):
            with self.assertRaises(ValueError):
                method()
        self.assertTrue(stream.closed)
        stream.close()
        self._delete(session, ref)

    def _case_N43(self, variant):
        session, ref = self._artifact()
        with session.open_artifact(ref) as stream:
            self.assertTrue(stream.readable() and stream.seekable())
            self.assertFalse(stream.isatty() or stream.writable())
            self.assertEqual(stream.mode, "rb")
            self.assertEqual(stream.peek(1)[:3], b"ID3")
            self.assertEqual(stream.tell(), 0)
            self.assertEqual(stream.read1(1), b"I")
            self.assertEqual(stream.readinto1(bytearray(2)), 2)
            self.assertEqual(stream.readlines(), [self.AUDIO[3:]])
            self.assertEqual(stream.seek(0), 0)
            self.assertEqual(list(stream), [self.AUDIO])
            stream.flush()
            for name in ("raw", "buffer", "name"):
                self.assertFalse(hasattr(stream, name))
            for op in (stream.detach, stream.fileno, stream.writelines, stream.write, stream.truncate):
                with self.assertRaises(UnsupportedOperation):
                    op()
        self._delete(session, ref)

    def _case_N44(self, variant):
        self._read_failure(("read1", "readinto1", "peek", "readline", "readlines", "next")[variant])

    def _case_N45(self, variant):
        session = self._session()
        if os.name != "nt":
            self.unavailable = True
            self.remaining = 0
            self.skipTest("Windows handle failure injection")
        original = access._win_identity
        def fail_file(handle):
            if list(self.root.glob("*.mp3")):
                raise access._Unknown()
            return original(handle)

        with patch.object(access, "_win_identity", fail_file), \
                patch.object(access, "_win_delete", side_effect=PermissionError() if variant else access._win_delete):
            self._failed(session.create_output("fixture"))
        if variant:
            self._diagnostic("identity_unknown")

    def _case_N46(self, variant):
        session = self._session(artifact_dir=self.root / "parent")
        ref = self.speak(session).audio_artifact_ref
        path = next(self.root.rglob("*.mp3"))
        if variant == 0:
            path.parent.rename(self.root / "moved")
            path.parent.mkdir()
            path.write_bytes(b"new")
        elif variant == 1:
            path.unlink()
            self._missing(session, ref)
            path.write_bytes(b"new")
        else:
            path.unlink()
            target = self.root / "foreign"
            target.write_bytes(b"foreign")
            try:
                path.symlink_to(target)
            except OSError:
                target.unlink()
                self.remaining = 0
                self.skipTest("OS does not allow symlinks")
        self._missing(session, ref)

    def _case_N47(self, variant):
        if os.name != ("nt", "posix")[variant]:
            self.unavailable = True
            self.skipTest("other OS")
        session, ref = self._artifact()
        self.assertTrue(session._artifact_store.location.known)
        with session.open_artifact(ref) as stream:
            self.assertEqual(stream.read(), self.AUDIO)
        self._delete(session, ref)

    def _case_N48(self, variant):
        session = self._session()
        if variant == 0 and os.name == "nt":
            with patch.object(access, "_set", None):
                self._failed(session.create_output("fixture"))
        else:
            with patch.object(os, "name", "posix"), patch.object(os, "supports_dir_fd", set()):
                with self.assertRaises(access._Unknown):
                    access._check_platform()
            with patch.object(access, "_check_platform", side_effect=access._Unknown()):
                self._failed(session.create_output("fixture"))

    def _case_N49(self, variant):
        session = self._session(artifact_dir=self.root / "new" / "child")
        if not variant:
            self._delete(session, self.speak(session).audio_artifact_ref)
        else:
            with self._pause(access._OwnedFile, "create", lambda: session.create_output("fixture")) as job:
                moved = self.root.parent / (self.root.name + "-moved")
                self.root.rename(moved)
                self.root.mkdir()
                self.addCleanup(moved.rmdir)
            self._failed(job.result())

    def _case_N50(self, variant):
        session, ref = self._artifact()
        with patch.object(access._OwnedFile, "open", side_effect=access._Unknown()), \
                patch.object(access._OwnedFile, "remove", side_effect=access._Unknown()):
            with self.assertRaises(OSError):
                with session.open_artifact(ref):
                    self.fail()
            self.assertFalse(session.delete_artifact(ref))

    def _case_H01(self, variant):
        session, ref = self._artifact()
        if not variant:
            with self._pause(access._OwnedFile, "remove", lambda: session.delete_artifact(ref)) as job:
                session.close()
            self.assertTrue(job.result())
        else:
            session.close()
        with self.assertRaises(RuntimeError):
            session.delete_artifact(ref)

    def _case_H02(self, variant):
        session, ref = self._artifact()
        original = access._OwnedFile._release_stream

        def fail_release(owned, stream):
            self.handled.append(stream)
            with patch.object(stream, "close", side_effect=OSError("private")):
                original(owned, stream)

        with patch.object(access._OwnedFile, "_verify", side_effect=OSError("private")), \
                patch.object(access._OwnedFile, "_release_stream", fail_release):
            with self.assertRaises(OSError) as error:
                with session.open_artifact(ref):
                    self.fail()
        self.assertNotIn("private", repr(error.exception))
        self.assertIsNone(error.exception.__context__)
        self.assertFalse(session.delete_artifact(ref))
        self.assertFalse(self.handled[0].closed)
        self._diagnostic("release_failed")

    def _case_R01(self, variant):
        session, ref = self._artifact()
        context = session.open_artifact(ref)
        if variant == 0:
            with context:
                pass
        else:
            if variant == 2:
                session.close()
            with self.assertRaises(RuntimeError if variant == 2 else OSError):
                with patch.object(access._OwnedFile, "open", side_effect=OSError("fixture")):
                    with context:
                        self.fail()
        with self.assertRaisesRegex(RuntimeError, "already been used"):
            with context:
                self.fail()
        if variant != 2:
            self._delete(session, ref)

    def _case_R02(self, variant):
        session, ref = self._artifact()
        with session.open_artifact(ref) as audio:
            audio.read(1)
            for offset, whence in ((-1, os.SEEK_SET), (-2, os.SEEK_CUR),
                                   (-len(self.AUDIO)-1, os.SEEK_END)):
                with self.assertRaises(ValueError):
                    audio.seek(offset, whence)
                self.assertEqual(audio.tell(), 1)
        self._delete(session, ref)

    def _case_R03(self, variant):
        session, ref = self._artifact()
        with self.assertRaisesRegex(LookupError, "host"):
            with session.open_artifact(ref) as audio:
                raw = audio._stream
                original = raw.close

                def fail():
                    original()
                    raise OSError("private")

                with patch.object(raw, "close", fail):
                    with audio:
                        raise LookupError("host")
        self._diagnostic("release_failed")
        self._delete(session, ref)

    def _case_R04(self, variant):
        session = self._session()
        with patch.object(access, "_win_capability", side_effect=access._Unknown()):
            self._failed(session.create_output("fixture"))
        self.assertFalse(list(self.root.iterdir()))

    def _case_R05(self, variant):
        session, ref = self._artifact()
        path = next(self.root.glob("*.mp3"))
        entry = session._artifact_store.entries[ref.artifact_id]
        self.assertTrue(entry.owned.location.known[self.root])
        self.assertTrue(entry.owned.identity)
        original = access._win_delete
        verified = []

        def check(handle):
            self.assertEqual(access._win_identity(handle), entry.owned.identity)
            verified.append(handle)
            original(handle)

        with patch.object(access, "_win_delete", check):
            self._delete(session, ref)
        self.assertEqual(len(verified), 1)
        self.assertFalse(path.exists())
        self.assertFalse(session.delete_artifact(ref))

    def _case_R06(self, variant):
        session, ref = self._artifact()
        path = next(self.root.glob("*.mp3"))
        with patch.object(access, "_win_delete", return_value=None):
            self.assertFalse(session.delete_artifact(ref))
        self.assertTrue(path.exists())
        self._delete(session, ref)


def _add_case(spec, variant, calls, remaining):
    def case(self):
        self.expected = calls
        self.remaining = remaining
        getattr(self, "_case_" + spec[:3])(variant)
    case.__name__ = "test_" + spec
    setattr(VoiceOutputArtifactContractTests, case.__name__, case)


# Each parameter has its own executable ID, including intentional residuals.
_CASES = {
    "N01": (2222, 0), "N02": ("00000", 0), "N03": (2, 0), "N04": (1, 0), "N05": (0, 0),
    "N06": (1, 0), "N07": (111, "012"), "N08": (1, 1), "N09": (12, "10"), "N10": (11, 0),
    "N11": (111111, 0), "N12": (1, 0), "N13": (11, 0), "N14": (1111, 0), "N15": (11, 0),
    "N16": (1, 1), "N17": (11, 0), "N18": (3, 1), "N19": (11, 0), "N20": (1, 0),
    "N21": (1, 1), "N22": (0, 0), "N23": (11, "01"), "N24": (111, "101"), "N25": (2, 1),
    "N26": (1, 1), "N27": (11, 0), "N28": (0, 0), "N29": (111, 0), "N30": (0, 0),
    "N31": (1, 1), "N32": (0, 0), "N33": (1, 0), "N34": (11, 0), "N35": (11, 0),
    "N36": (11, 0), "N37": (1111, 1), "N38": (1, 1), "N39": (11, 0), "N40": (2, 1),
    "N41": (11, 0), "N42": (11, 0), "N43": (1, 0), "N44": (111111, 0), "N45": (11, "01"),
    "N46": (111, "212"), "N47": (11, 0), "N48": ("00", 0), "N49": (11, 0), "N50": (1, 1),
    "H01": (11, "01"), "H02": (1, 1),
    "R01": (111, "001"), "R02": (1, 0), "R03": (1, 0),
    "R04": (0, 0), "R05": (1, 0), "R06": (1, 0),
}

for _key, (_calls, _remaining) in _CASES.items():
    for _variant, _count in enumerate(str(_calls)):
        _suffix = chr(97 + _variant) if len(str(_calls)) > 1 else ""
        _residual = int(_remaining[_variant]) if isinstance(_remaining, str) else _remaining
        _add_case(_key + _suffix, _variant, int(_count), _residual)
