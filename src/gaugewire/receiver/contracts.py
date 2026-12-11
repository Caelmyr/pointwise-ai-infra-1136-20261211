from dataclasses import dataclass


MAX_BLOB = 1_000_000


class PacketError(ValueError):
    """Invalid or incompatible inspection packet."""


@dataclass(frozen=True)
class PacketSummary:
    digest: str
    size: int
    run: str
    segment: str
    batch: str

    def wire(self):
        return {'sha256': self.digest, 'bytes': self.size, 'run': self.run,
                'segment': self.segment, 'batch': self.batch}
