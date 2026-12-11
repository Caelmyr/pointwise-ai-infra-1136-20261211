from dataclasses import dataclass


SCHEMA = 1
MAX_SNAPSHOT = 25_000_000


class JournalError(ValueError):
    """An invalid or unreadable inspection ledger."""


@dataclass(frozen=True)
class SnapshotInfo:
    runs: int
    batches: int
    issued: int
    revision: int

    def wire(self):
        return {'runs':self.runs,'batches':self.batches,'issued':self.issued,'revision':self.revision}
