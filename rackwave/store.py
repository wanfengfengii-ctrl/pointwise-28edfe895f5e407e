from threading import Lock

from .budget import PayloadVolume
from .compact import compact
from .cursor import ReadPoint
from .flush import flush
from .geometry import DEFAULT_CAPACITY, check_key
from .ingest import Ingest
from .layout import Layout
from .recovery import recover
from .visible import find, range_at_head


class Store:
    def __init__(self, directory, capacity=DEFAULT_CAPACITY, *, compact_short_write=None):
        self._state = Lock()
        self._maintenance = Lock()
        self._closed = False
        self._layout = Layout(directory)
        self._volume = PayloadVolume(self._layout.packs, capacity)
        self._catalog, self._runs, self._log = recover(self._layout, self._volume)
        self._ingest = Ingest(self._volume, self._log)
        self._compact_short_write = compact_short_write
        self._points = set()
        self._moved = {}  # (key, sequence) -> Entry after a compaction relocation
        self._generation = 0

    def _ensure_open(self):
        if self._closed:
            raise RuntimeError('recording store closed')

    def _attach(self, point):
        with self._state:
            self._points.add(point)

    def _detach(self, point):
        with self._state:
            self._points.discard(point)

    def _locate(self, key, sequence, fallback, generation=None):
        """Resolve the current byte location of a frozen entry."""
        moved = self._moved.get((key, sequence))
        if moved is not None:
            return moved
        if generation is not None and generation == self._generation:
            # The point's reference was resolved after this compaction started.
            return fallback
        return find(self._runs, self._log.pending, key, sequence) or fallback

    def put(self, key, chunks, size):
        with self._state:
            self._ensure_open()
            return self._ingest.put(key, chunks, size)

    def flush(self):
        return flush(self)

    def snapshot(self, lower=None, upper=None):
        for bound in (lower, upper):
            if bound is not None:
                check_key(bound)
        with self._state:
            self._ensure_open()
            entries = range_at_head(self._runs, self._log.pending, lower, upper)
        return ReadPoint(self, entries)

    def compact(self, pause=None):
        return compact(self, pause)

    def payload_usage(self):
        return self._volume.usage()

    def close(self):
        with self._maintenance, self._state:
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
