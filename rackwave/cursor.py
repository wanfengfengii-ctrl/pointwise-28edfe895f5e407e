from threading import Lock

from .geometry import CHUNK, check_size
from .pack import read_piece
from .piece import Piece


class ReadPoint:
    def __init__(self, volume, entries):
        self._volume = volume
        self._scan = self._walk(tuple(entries))
        self._lock = Lock()
        self._closed = False
        next(self._scan)

    def _walk(self, entries):
        limit = yield None
        for entry in entries:
            offset = 0
            while offset < entry.size:
                count = min(limit, entry.size - offset)
                data = read_piece(self._volume, entry, offset, count)
                offset += count
                limit = yield Piece(entry.key, offset - count, data, entry.peak, offset == entry.size)
        while True:
            yield None

    def read(self, limit=CHUNK):
        check_size(limit)
        if limit > CHUNK:
            raise ValueError('read limit exceeds 64 KiB')
        with self._lock:
            if self._closed:
                raise RuntimeError('read point closed')
            return self._scan.send(limit)

    def close(self):
        with self._lock:
            self._closed = True
            self._scan.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
