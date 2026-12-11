from dataclasses import dataclass
import re


KEY = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')
GRADES = {'fine': 1, 'survey': 2}
MAX_BINS = 4096
MAX_SEGMENTS = 64
MAX_READINGS = 1024
LOW = -1_000_000
HIGH = 1_000_000


class InputError(ValueError):
    """Invalid field material or input envelope."""


@dataclass(frozen=True)
class ShardStats:
    bins: int
    weight: int
    low: int | None
    high: int | None

    def wire(self):
        return {'bins': self.bins, 'weight': self.weight, 'low': self.low, 'high': self.high}


@dataclass(frozen=True)
class ReadingGroup:
    count: int
    missing: int
    lowest: int | None
    highest: int | None

    def wire(self):
        return {'count':self.count,'missing':self.missing,'lowest':self.lowest,'highest':self.highest}
