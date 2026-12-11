from dataclasses import dataclass


WRITES = ('load','calibrate','queue','issue')
READS = ('read','receive','status','profile','coverage','itinerary','review','reading','revisions','frequency',
         'histogram','median-check','grid','audit','packet-row','ranks','calibration-use','packet-range','round-review','coverage-detail','verify-copy','receiver-band')
ACTIONS = WRITES + READS


class DeskError(ValueError):
    """Inspection operation cannot be performed."""


@dataclass(frozen=True)
class Calibration:
    center: int
    batch: str
    revision: int

    def wire(self):
        return {'center':self.center,'batch':self.batch,'revision':self.revision}
