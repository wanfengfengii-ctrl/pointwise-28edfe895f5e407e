import json
from itertools import chain

from .catalog import Catalog
from .durability import sync_directory
from .entry import Entry
from .run import Run
from .visible import sealed_entries
from .wal import WriteAhead


def valid_run(directory, name):
    """An index is usable only when every row in it is complete."""
    try:
        with (directory / name).open('rb') as file:
            rows = json.load(file)
        if not isinstance(rows, list):
            return False
        for item in rows:
            if not isinstance(item, list) or len(item) != 6:
                return False
            Entry.decode(item)
        return True
    except Exception:
        return False


def recover(layout, volume):
    catalog = Catalog(layout.catalog, lambda name: valid_run(layout.runs, name))
    runs = tuple(Run.load(layout.runs, name) for name in catalog.head.runs)
    log = WriteAhead(layout.wal, catalog.head.through)
    packs = {item.pack for item in chain(sealed_entries(runs), log.pending)}
    for name in volume.names() - packs:
        volume.remove(name)
    known_indices = set(catalog.head.runs)
    for file in layout.runs.glob('*.idx'):
        if file.name not in known_indices:
            file.unlink()
    sync_directory(layout.runs)
    return catalog, runs, log
