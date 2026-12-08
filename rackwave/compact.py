from .pack import copy_pack
from .run import Run
from .visible import latest, sealed_entries


def _pair(item):
    return item.key, item.sequence


def compact(store, pause=None):
    with store._maintenance:
        with store._state:
            store._ensure_open()
            inputs = store._runs
            if not inputs:
                return None
            old_packs = {item.pack for item in sealed_entries(inputs)}
            foreground = {item.pack for item in store._log.pending}
            head = latest(inputs, store._log.pending)
            selected = [item for item in head.values() if item.pack in old_packs]
            # Everything an open read point may still ask for, resolved to the
            # bytes it would read right now.
            references = {}
            for point in list(store._points):
                for key, sequence, fallback in point.references():
                    references[(key, sequence)] = store._locate(key, sequence, fallback)
            stable = {_pair(item) for item in selected} | {
                _pair(item) for item in store._log.pending}
            deleting = old_packs - foreground
            relocated = [item for pair, item in references.items()
                         if item.pack in deleting and pair not in stable]

        output = None
        output_pack = None
        rows = []
        try:
            rows = list(selected) + relocated
            if rows:
                output_pack, rows = copy_pack(store._volume, rows)
                output = Run.write(store._layout.runs, rows)
            if pause is not None:
                pause()
        except Exception:
            if output is not None:
                output.remove(store._layout.runs)
            if output_pack is not None:
                store._volume.remove(output_pack)
            raise

        extra = None
        extra_pack = None
        try:
            with store._state:
                copied = {_pair(item): item for item in rows}
                late = {}
                for point in list(store._points):
                    for key, sequence, fallback in point.references():
                        pair = (key, sequence)
                        if pair in copied:
                            continue
                        entry = store._locate(key, sequence, fallback)
                        if entry.pack in deleting:
                            late[pair] = entry
                if late:
                    # A read point opened while the compaction was paused may
                    # still hold a version that is not visible at the head.
                    extra_pack, extra_rows = copy_pack(store._volume, list(late.values()))
                    extra = Run.write(store._layout.runs, extra_rows)
                    copied.update((_pair(item), item) for item in extra_rows)
                names = tuple(run.name for run in (output, extra) if run is not None)
                store._catalog.publish(names, store._catalog.head.through, store._compact_short_write)
                store._runs = tuple(run for run in (output, extra) if run is not None)
                store._moved = dict(copied)
                store._generation += 1
                for name in sorted(deleting):
                    store._volume.remove(name)
        except Exception:
            if extra is not None:
                extra.remove(store._layout.runs)
            if extra_pack is not None:
                store._volume.remove(extra_pack)
            raise

        for run in inputs:
            run.remove(store._layout.runs)
        return output.name if output is not None else None
