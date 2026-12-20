"""Shared atomic persistence for settings.json and MangoHud.conf."""
import os
import tempfile


class ValidationError(ValueError):
    """The settings are not acceptable; nothing was written."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))

class ConflictError(RuntimeError):
    """settings.json changed on disk since it was loaded; nothing was written."""

class SaveError(OSError):
    """settings.json could not be written (for example a read-only checkout)."""

def _read(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except FileNotFoundError:
        return None

def _replace(path, payload, raw):
    """Write `payload` over `path` atomically if the file still holds `raw`."""
    path = os.path.realpath(path)  # replace the real file, never a symlink to it
    name = os.path.basename(path)
    if _read(path) != raw:
        raise ConflictError(f"{name} changed on disk since it was loaded")
    temp = None
    try:
        mode = os.stat(path).st_mode & 0o777 if raw is not None else 0o644
        fd, temp = tempfile.mkstemp(prefix=f".{name}.", dir=os.path.dirname(path))
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp, mode)
        os.replace(temp, path)
    except OSError as error:
        if temp and os.path.exists(temp):
            os.unlink(temp)
        raise SaveError(f"cannot write {path}: {error.strerror or error}") from error
    return payload
