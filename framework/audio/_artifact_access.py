"""Private, per-session artifact ownership. Never expose the store or file handles."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import errno
import io
import logging
import os
from pathlib import Path
import stat
from threading import Lock
from uuid import uuid4

from ..voice_artifacts import VoiceArtifactId, _write_content
from .voice_output import VoiceArtifactRef

_LOG = logging.getLogger("framework.audio.voice_output")
_NAMES = Lock()
_UNAVAILABLE = "Voice artifact is unavailable in this session."


class _Changed(OSError):
    """A name no longer identifies the registered object."""


class _Unknown(OSError):
    """The filesystem cannot establish the required identity."""


if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _create = _kernel.CreateFileW
    _create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _create.restype = wintypes.HANDLE
    _get = _kernel.GetFileInformationByHandleEx
    _set = _kernel.SetFileInformationByHandle
    for func in (_get, _set):
        func.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        func.restype = wintypes.BOOL
    _volume = _kernel.GetVolumeInformationByHandleW
    _volume.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD,
                        ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
                        ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD]
    _volume.restype = wintypes.BOOL
    _close = _kernel.CloseHandle
    _close.argtypes = [wintypes.HANDLE]
    _close.restype = wintypes.BOOL

    class _FileId(ctypes.Structure):
        _fields_ = [("volume", ctypes.c_uint64), ("file_id", ctypes.c_ubyte * 16)]

    def _win_handle(path, *, directory=False, delete=False, create=False, read=False):
        # FILE_READ_ATTRIBUTES, DELETE, GENERIC_WRITE; never follow a reparse point.
        access = 0x80 | (0x10000 if delete else 0) | (0x40000000 if create else 0)
        if read:
            access |= 0x80000000
        flags = 0x200000 | (0x02000000 if directory else 0)
        handle = _create(str(path), access, 7, None, 1 if create else 3, flags, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        return handle

    def _win_identity(handle):
        info = _FileId()
        if not _get(handle, 18, ctypes.byref(info), ctypes.sizeof(info)):
            raise _Unknown()
        identifier = bytes(info.file_id)
        if not any(identifier):
            raise _Unknown()
        return info.volume, identifier

    def _win_capability(path):
        # Check the existing ancestor without creating a probe file. This cannot
        # establish DELETE permission or disposition success for a future file.
        if not all(callable(f) for f in (_create, _get, _set, _close, _volume)):
            raise _Unknown()
        handle = _win_handle(path, directory=True)
        try:
            identity = _win_identity(handle)
            flags = wintypes.DWORD()
            filesystem = ctypes.create_unicode_buffer(32)
            if not _volume(handle, None, 0, None, None, ctypes.byref(flags),
                           filesystem, len(filesystem)):
                raise _Unknown()
            # FILE_SUPPORTS_OPEN_BY_FILE_ID, and a known file-ID implementation.
            if not flags.value & 0x01000000 or filesystem.value not in ("NTFS", "ReFS"):
                raise _Unknown()
            return identity
        finally:
            _win_close(handle)

    def _win_delete(handle):
        disposition = ctypes.c_ubyte(1)
        if not _set(handle, 4, ctypes.byref(disposition), ctypes.sizeof(disposition)):
            raise ctypes.WinError(ctypes.get_last_error())

    def _win_close(handle):
        if not _close(handle):
            raise ctypes.WinError(ctypes.get_last_error())


def _check_platform():
    if os.name == "nt":
        return
    if (os.name != "posix" or not hasattr(os, "O_NOFOLLOW")
            or not {os.open, os.stat, os.unlink, os.mkdir}.issubset(os.supports_dir_fd)
            or os.stat not in os.supports_follow_symlinks):
        raise _Unknown()


def _check_kind(st, directory=False):
    if (getattr(st, "st_file_attributes", 0) & 0x400
            or not (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode))):
        raise _Changed()


def _fd_identity(fd):
    st = os.fstat(fd)
    _check_kind(st)
    if os.name == "nt":
        return _win_identity(msvcrt.get_osfhandle(fd))
    if not st.st_ino:
        raise _Unknown()
    return st.st_dev, st.st_ino


def _stamp(fd):
    st = os.fstat(fd)
    return st.st_size, st.st_mtime_ns


@contextmanager
def _directory(path):
    _check_kind(path.lstat(), directory=True)
    if os.name == "nt":
        handle = _win_handle(path, directory=True)
        try:
            yield _win_identity(handle), None
        finally:
            _win_close(handle)
    else:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            st = os.fstat(fd)
            if not st.st_ino:
                raise _Unknown()
            yield (st.st_dev, st.st_ino), fd
        finally:
            os.close(fd)


class _Location:
    """Pin the existing ancestor before SDK use and the final parent before writing."""

    def __init__(self, root: Path):
        self.root = root
        self.known = {}
        self.preexisting = set()

    def preflight(self):
        _check_platform()
        with _NAMES:
            self._check_parents(create=False)
            self.preexisting.update(self.known)
            if os.name == "nt":
                ancestor = next(p for p in (self.root, *self.root.parents) if p in self.known)
                if _win_capability(ancestor) != self.known[ancestor]:
                    raise _Changed()

    def _check_parents(self, *, create):
        for path in (*reversed(self.root.parents), self.root):
            if not path.exists():
                if path in self.known:
                    raise _Changed()
                if not create:
                    return
                with _directory(path.parent) as (parent, fd):
                    if parent != self.known[path.parent]:
                        raise _Changed()
                    if fd is None:
                        path.mkdir(exist_ok=True)
                    else:
                        try:
                            os.mkdir(path.name, dir_fd=fd)
                        except FileExistsError:
                            pass
            with _directory(path) as (identity, _):
                if self.known.setdefault(path, identity) != identity:
                    raise _Changed()
                if create and path.parent != path and identity[0] != self.known[path.parent][0]:
                    # A mount point already observed during preflight is allowed.
                    if path not in self.preexisting:
                        raise _Changed()

    @contextmanager
    def parent(self, *, create=False):
        with _NAMES:
            self._check_parents(create=create)
            with _directory(self.root) as (identity, fd):
                if self.known.get(self.root) != identity:
                    raise _Changed()
                yield fd


class _OwnedFile:
    def __init__(self, location, name):
        self.location = location
        self.name = name
        self.identity = None
        self.stamp = None
        self.created = False
        self.unsafe = None

    @property
    def path(self):
        return self.location.root / self.name

    def create(self):
        with self.location.parent(create=True) as fd:
            if fd is None:
                handle = _win_handle(self.path, create=True, delete=True)
                self.created = True
                try:
                    self.identity = _win_identity(handle)
                    descriptor = msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY)
                except Exception:
                    try:
                        _win_delete(handle)
                        self.created = False
                    except OSError:
                        self.unsafe = "identity_unknown"
                    finally:
                        _win_close(handle)
                    raise
            else:
                descriptor = os.open(self.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                     0o600, dir_fd=fd)
                self.created = True
                try:
                    self.identity = _fd_identity(descriptor)
                except Exception:
                    self.unsafe = "identity_unknown"
                    os.close(descriptor)
                    raise
        try:
            return os.fdopen(descriptor, "wb", buffering=0)
        except Exception:
            os.close(descriptor)
            raise

    def _verify(self, descriptor):
        if _fd_identity(descriptor) != self.identity:
            raise _Changed()
        if self.stamp is not None and _stamp(descriptor) != self.stamp:
            raise _Changed()

    def _open(self, fd):
        if fd is None:
            _check_kind(self.path.lstat())
            handle = _win_handle(self.path, read=True)
            try:
                if _win_identity(handle) != self.identity:
                    raise _Changed()
                descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
            except Exception:
                try:
                    _win_close(handle)
                except OSError:
                    self.unsafe = "release_failed"
                raise
            try:
                stream = os.fdopen(descriptor, "rb")
            except Exception:
                self._release_fd(descriptor)
                raise
        else:
            _check_kind(os.stat(self.name, dir_fd=fd, follow_symlinks=False))
            descriptor = os.open(self.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd)
            try:
                stream = os.fdopen(descriptor, "rb")
            except Exception:
                self._release_fd(descriptor)
                raise
        try:
            self._verify(stream.fileno())
        except Exception:
            self._release_stream(stream)
            raise
        return stream

    def _release_fd(self, descriptor):
        try:
            os.close(descriptor)
        except OSError:
            self.unsafe = "release_failed"

    def _release_stream(self, stream):
        try:
            stream.close()
        except Exception:
            if not getattr(stream, "closed", False):
                self.unsafe = "release_failed"
            raise
        if not stream.closed:
            self.unsafe = "release_failed"
            raise OSError("Voice artifact close failed.")

    def open(self):
        if self.unsafe:
            raise _Unknown()
        stream = None
        try:
            with self.location.parent() as fd:
                stream = self._open(fd)
            return stream
        except Exception:
            if stream is not None:
                self._release_stream(stream)
            raise

    def remove(self):
        if self.unsafe:
            return self.unsafe
        if not self.created:
            return "absent"
        with self.location.parent() as fd:
            if fd is None:
                st = self.path.lstat()
                _check_kind(st)
                handle = _win_handle(self.path, delete=True)
                try:
                    if _win_identity(handle) != self.identity:
                        raise _Changed()
                    if self.stamp is not None and (st.st_size, st.st_mtime_ns) != self.stamp:
                        raise _Changed()
                    _win_delete(handle)
                finally:
                    _win_close(handle)
                try:
                    self.path.lstat()
                except FileNotFoundError:
                    return "deleted"
                return "io_error"
            with self._open(fd) as stream:
                current = os.stat(self.name, dir_fd=fd, follow_symlinks=False)
                if (current.st_dev, current.st_ino) != self.identity:
                    raise _Changed()
                os.unlink(self.name, dir_fd=fd)
            return "deleted"


def _remove(owned):
    try:
        result = owned.remove()
    except FileNotFoundError:
        return "absent"
    except _Changed:
        return "identity_changed"
    except _Unknown:
        return "identity_unknown"
    except OSError as exc:
        if getattr(exc, "winerror", None) in (32, 33) or exc.errno in (errno.EBUSY, errno.EINTR):
            return "busy"
        return "denied" if isinstance(exc, PermissionError) else "io_error"
    except Exception:
        return "io_error"
    return result if isinstance(result, str) else "unclassified_false"


@dataclass
class _Entry:
    owned: _OwnedFile
    readers: int = 0
    deleting: bool = False
    expired: bool = False


class _Store:
    def __init__(self, root):
        self.location = _Location(root)
        self.entries = {}
        self.reserved = set()
        self.lock = Lock()

    def reserve(self, key):
        with self.lock:
            if key in self.entries or key in self.reserved:
                raise FileExistsError()
            self.reserved.add(key)

    def release(self, key):
        with self.lock:
            self.reserved.discard(key)


class _Request:
    """The provider receives only this request's store capability."""

    _session_request = True

    def __init__(self, store, real_tts_enabled):
        self.real_tts_enabled = real_tts_enabled
        self.backend = store
        self.key = self.owned = self.ref = None
        self.correlation = uuid4().hex
        self.terminal = False
        self.recovery = False

    def store(self, content, *, audio_format=None, content_type=None, expires_at=None):
        if self.key is not None or self.terminal or audio_format != "mp3":
            raise ValueError("Invalid audio handoff.")
        key = VoiceArtifactId.new()
        self.backend.reserve(key)
        self.key = key
        self.owned = _OwnedFile(self.backend.location, key + ".mp3")
        stream = self.owned.create()
        try:
            _write_content(stream, content)
            stream.flush()
        finally:
            try:
                stream.close()
            finally:
                if not stream.closed:
                    self.owned.unsafe = "release_failed"
        # File timestamps can change when the last writer closes on Windows.
        with self.owned.open() as reader:
            self.owned.stamp = _stamp(reader.fileno())
        self.ref = VoiceArtifactRef.from_id(
            str(key), audio_format=audio_format, content_type=content_type,
            expires_at=expires_at, public_metadata={"ownership": "framework"},
        )
        return self.ref

    def finish(self, result, closed):
        if self.terminal:
            raise RuntimeError("Request already completed.")
        self.terminal = True
        if (not closed and result.is_generated and self.ref is not None
                and result.audio_artifact_ref is self.ref):
            self.backend.entries[self.key] = _Entry(self.owned)
            self.owned = None
        elif self.owned is not None and self.owned.created:
            self.recovery = True

    def release(self, session):
        if not self.terminal or self.backend is None:
            return
        backend, self.backend = self.backend, None
        try:
            if self.recovery:
                self.recovery = False
                outcome = _remove(self.owned)
                attempts = 1
                if outcome == "busy":
                    attempts += 1
                    outcome = _remove(self.owned)
                if outcome not in ("deleted", "absent") or attempts == 2:
                    session._diagnose(self.correlation, outcome, attempts)
        finally:
            if self.key is not None:
                backend.release(self.key)
            self.owned = self.ref = None


def _lookup(session, artifact):
    if session.is_closed:
        raise RuntimeError("Voice output session is closed.")
    if not isinstance(artifact, VoiceArtifactRef):
        raise TypeError("Expected a VoiceArtifactRef.")
    store = session._artifact_store
    if store and type(artifact.artifact_id) is str:
        entry = store.entries.get(artifact.artifact_id)
        if entry and not entry.expired and not entry.deleting:
            return entry
    return None


def _delete(session, artifact):
    with session._lock:
        entry = _lookup(session, artifact)
        if entry is None or entry.readers or entry.owned.unsafe:
            return False
        entry.deleting = True
    result = "io_error"
    try:
        result = _remove(entry.owned)
        return result == "deleted"
    finally:
        with session._lock:
            entry.expired = result in ("deleted", "absent", "identity_changed")
            entry.deleting = False


class _ReaderContext:
    """A single-use context, including after a failed first entry."""

    def __init__(self, session, artifact):
        self._context = _reader(session, artifact)
        self._state = "new"
        self._lock = Lock()

    def __enter__(self):
        with self._lock:
            if self._state != "new":
                raise RuntimeError("Voice artifact context has already been used.")
            self._state = "entering"
        try:
            stream = self._context.__enter__()
        except BaseException:
            self._state = "finished"
            self._context = None
            raise
        self._state = "entered"
        return stream

    def __exit__(self, exc_type, exc, tb):
        with self._lock:
            if self._state != "entered":
                raise RuntimeError("Voice artifact context is not active.")
            self._state = "finished"
            context, self._context = self._context, None
        return context.__exit__(exc_type, exc, tb)


@contextmanager
def _reader(session, artifact):
    with session._lock:
        entry = _lookup(session, artifact)
        if entry is None:
            raise FileNotFoundError(_UNAVAILABLE)
        if entry.owned.unsafe:
            raise OSError("Voice artifact could not be opened.")
        entry.readers += 1
    try:
        error = None
        try:
            stream = _ReadOnly(entry.owned.open(), entry.owned, session)
        except (FileNotFoundError, _Changed):
            with session._lock:
                entry.expired = True
            error = FileNotFoundError(_UNAVAILABLE)
        except Exception:
            error = OSError("Voice artifact could not be opened.")
        if error is not None:
            if entry.owned.unsafe == "release_failed":
                session._diagnose(uuid4().hex, "release_failed", 1, delivered=True)
            raise error
        try:
            yield stream
        except BaseException:
            try:
                stream.close()
            except OSError:
                pass
            raise
        else:
            stream.close()
    finally:
        with session._lock:
            entry.readers -= 1


class _ReadOnly:
    """A non-detachable facade, invalidated even when closing the file fails."""

    __slots__ = ("_stream", "_owned", "_session")
    mode = "rb"

    def __init__(self, stream, owned, session):
        self._session = session
        self._stream = stream
        self._owned = owned

    @property
    def closed(self):
        return self._stream is None

    def _require_open(self):
        if self.closed:
            raise ValueError("I/O operation on closed voice artifact.")

    def _call(self, method, *args):
        self._require_open()
        try:
            return getattr(self._stream, method)(*args)
        except TypeError:
            error = TypeError("Invalid voice artifact argument.")
        except (ValueError, OverflowError):
            error = ValueError("Invalid voice artifact argument.")
        except Exception:
            message = {"seek": "Voice artifact seek failed.",
                       "tell": "Voice artifact position unavailable."}.get(method, "Voice artifact read failed.")
            error = OSError(message)
        raise error

    def read(self, size=-1):
        return self._call("read", size)

    def read1(self, size=-1):
        return self._call("read1", size)

    def readinto(self, buffer):
        return self._call("readinto", buffer)

    def readinto1(self, buffer):
        return self._call("readinto1", buffer)

    def readline(self, size=-1):
        return self._call("readline", size)

    def readlines(self, hint=-1):
        return self._call("readlines", hint)

    def peek(self, size=0):
        return self._call("peek", size)

    def seek(self, offset, whence=0):
        self._require_open()
        if isinstance(offset, int) and isinstance(whence, int):
            if whence == os.SEEK_SET and offset < 0:
                raise ValueError("Invalid voice artifact position.")
            if whence == os.SEEK_CUR and self.tell() + offset < 0:
                raise ValueError("Invalid voice artifact position.")
            if whence == os.SEEK_END and self._owned.stamp[0] + offset < 0:
                raise ValueError("Invalid voice artifact position.")
        return self._call("seek", offset, whence)

    def tell(self):
        return self._call("tell")

    def __iter__(self):
        self._require_open()
        return self

    def __next__(self):
        line = self.readline()
        if not line:
            raise StopIteration
        return line

    def readable(self):
        self._require_open()
        return True

    seekable = readable

    def writable(self):
        self._require_open()
        return False

    isatty = writable

    def flush(self):
        self._require_open()

    def _unsupported(self, *args, **kwargs):
        raise io.UnsupportedOperation("Read-only voice artifact.")

    write = writelines = truncate = fileno = detach = _unsupported

    def __enter__(self):
        self._require_open()
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            self.close()
        except OSError:
            if exc_type is None:
                raise
        return False

    def close(self):
        if self.closed:
            return
        stream, self._stream = self._stream, None
        session, self._session = self._session, None
        try:
            self._owned._release_stream(stream)
            return
        except Exception:
            pass
        session._diagnose(uuid4().hex, "release_failed", 1, delivered=True)
        raise OSError("Voice artifact close failed.")
