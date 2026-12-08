import os
from contextlib import contextmanager
from threading import RLock

from .durability import sync_directory
from .errors import VolumeFull
from .stream import write_all


class PayloadVolume:
    """Logical payload accounting for one recording directory.

    A payload file counts at its logical length, not at whatever a sparse or
    truncated state happens to occupy on disk.  Unlinking a file does not
    shrink the volume until its last handle closes, so a file deleted while a
    read point still has it open keeps counting.
    """

    def __init__(self, directory, limit):
        if not isinstance(limit, int) or limit < 0:
            raise ValueError('invalid payload capacity')
        self.directory = directory
        self.limit = limit
        self._lock = RLock()
        self._files = {}  # identity -> [path, handle count, logical length, removed]
        self._peak = self._length()

    @staticmethod
    def _identity(stat):
        return stat.st_dev, stat.st_ino

    def _record(self, identity, path):
        record = self._files.get(identity)
        if record is None:
            record = self._files[identity] = [path, 0, 0, False]
        return record

    def _length(self):
        found = {}
        seen = set()
        for path in self.directory.iterdir():
            stat = path.stat()
            identity = self._identity(stat)
            record = self._record(identity, path)
            record[2] = stat.st_size
            record[3] = False
            seen.add(identity)
            found[identity] = record[2]
        for identity, record in list(self._files.items()):
            if identity in seen:
                continue
            if not record[1]:
                del self._files[identity]
                continue
            found[identity] = record[2]
        return sum(found.values())

    @contextmanager
    def open(self, name, mode):
        with self._lock:
            path = self.directory / name
            file = path.open(mode, buffering=0)
            stat = os.fstat(file.fileno())
            record = self._record(self._identity(stat), path)
            record[1] += 1
            record[2] = stat.st_size
            record[3] = False
            self._peak = max(self._peak, self._length())
        try:
            yield file
        finally:
            with self._lock:
                record[1] -= 1
                record[2] = os.fstat(file.fileno()).st_size
                file.close()
                if not record[1] and record[3]:
                    path.unlink(missing_ok=True)
                    self._files.pop(self._identity(stat), None)

    def _current(self, file):
        identity = self._identity(os.fstat(file.fileno()))
        return self._files.get(identity)

    def write(self, file, data):
        with self._lock:
            size = os.fstat(file.fileno()).st_size
            growth = max(0, file.tell() + len(data) - size)
            if self._length() + growth > self.limit:
                raise VolumeFull(f'payload capacity {self.limit} exceeded')
            try:
                write_all(file, data)
                record = self._current(file)
                if record is not None:
                    record[2] = os.fstat(file.fileno()).st_size
            finally:
                self._peak = max(self._peak, self._length())

    def remove(self, name):
        with self._lock:
            path = self.directory / name
            try:
                stat = path.stat()
            except FileNotFoundError:
                return
            identity = self._identity(stat)
            record = self._files.get(identity)
            if record is not None and record[1]:
                record[3] = True  # still held open by a reader: keep counting
            path.unlink(missing_ok=True)
            sync_directory(self.directory)

    def names(self):
        with self._lock:
            return {path.name for path in self.directory.iterdir()}

    def usage(self):
        with self._lock:
            size = self._length()
            self._peak = max(self._peak, size)
            return size, self._peak
