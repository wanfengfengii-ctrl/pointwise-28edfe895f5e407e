from .pack import copy_pack
from .run import Run
from .visible import latest, sealed_entries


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

        output = None
        output_pack = None
        try:
            if selected:
                output_pack, rows = copy_pack(store._volume, selected)
                output = Run.write(store._layout.runs, rows)
            if pause is not None:
                pause()
        except Exception:
            if output is not None:
                output.remove(store._layout.runs)
            if output_pack is not None:
                store._volume.remove(output_pack)
            raise

        with store._state:
            for name in sorted(old_packs - foreground):
                store._volume.remove(name)
            names = (output.name,) if output is not None else ()
            store._catalog.publish(names, store._catalog.head.through, store._compact_short_write)
            store._runs = (output,) if output is not None else ()

        for run in inputs:
            run.remove(store._layout.runs)
        return output.name if output is not None else None
