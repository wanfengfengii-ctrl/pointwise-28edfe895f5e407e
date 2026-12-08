from dataclasses import dataclass

from .errors import BadRecord
from .journal import Journal


@dataclass(frozen=True)
class Revision:
    runs: tuple = ()
    through: int = 0


class Catalog:
    """Ordered, sealed catalog revisions.

    A publication is the last word on which runs and which confirmation
    sequence bound the durable head.  Recovery only trusts a revision whose
    every run index file is present and complete, so a revision sealed after
    its runs (and after their payload packs) were synced is self-sufficient.
    """

    def __init__(self, path, names=None):
        self.journal = Journal(path)
        self.head = Revision()
        candidates = list(reversed(self.journal.recover()))
        known = names or (lambda name: True)
        for record in candidates:
            try:
                revision = Revision(tuple(record['runs']), int(record['through']))
            except (KeyError, TypeError, ValueError) as error:
                raise BadRecord('malformed catalog record') from error
            try:
                if all(known(name) for name in revision.runs):
                    self.head = revision
                    break
            except Exception:
                continue
        if candidates:
            self.journal.seal()

    def publish(self, names, through, short_write=None, seal=True):
        proposal = Revision(tuple(names), through)
        self.journal.append({'runs': proposal.runs, 'through': proposal.through}, short_write)
        if seal:
            self.journal.seal()
        self.head = proposal
