from threading import Lock

from .geometry import CHUNK, check_size
from .pack import read_piece
from .piece import Piece


class ReadPoint:
    """A frozen, key-ordered view of one confirmed recording per key.

    Entries are addressed by (key, sequence) so that a compaction may relocate
    the backing bytes while this point is still open.  Until the point closes,
    compaction copies the bytes it still needs into the surviving run and
    repoints the location table, so the original packs can be released.
    """

    def __init__(self, store, entries):
        self._store = store
        self._rows = tuple((item.key, item.sequence, item) for item in entries)
        self._index = 0
        self._offset = 0
        self._lock = Lock()
        self._closed = False
        self._generation = 0
        store._attach(self)

    def references(self):
        return self._rows

    def read(self, limit=CHUNK):
        check_size(limit)
        if limit > CHUNK:
            raise ValueError('read limit exceeds 64 KiB')
        with self._lock:
            if self._closed:
                raise RuntimeError('read point closed')
            if self._index >= len(self._rows):
                return None
            key, sequence, fallback = self._rows[self._index]
            with self._store._state:
                self._store._ensure_open()
                entry = self._store._locate(key, sequence, fallback, self._generation)
                self._generation = self._store._generation
                count = min(limit, entry.size - self._offset)
                data = read_piece(self._store._volume, entry, self._offset, count)
            offset = self._offset
            self._offset += count
            last = offset + count == entry.size
            if self._offset >= entry.size:
                self._index += 1
                self._offset = 0
            return Piece(key, offset, data, entry.peak, last)

    def close(self):
        with self._lock:
            if not self._closed:
                self._closed = True
                self._store._detach(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
