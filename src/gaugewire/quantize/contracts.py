from dataclasses import dataclass


STEPS = (2, 4)
MISSING_CODE = -128
LIMIT = 127


class EncodeError(ValueError):
    """Unsupported quantizer settings."""


@dataclass(frozen=True)
class Dial:
    center: int
    step: int

    def wire(self):
        return [self.center, self.step]


@dataclass(frozen=True)
class ErrorRow:
    id: str
    raw: int
    unbounded_code: int
    bounded_code: int
    error: int
    tolerance: int

    def wire(self):
        return {'id': self.id, 'raw': self.raw, 'code': self.bounded_code,
                'unbounded_code': self.unbounded_code, 'error': self.error, 'tolerance': self.tolerance}


@dataclass(frozen=True)
class GridNeighbors:
    raw: int
    lower: int
    upper: int
    next_code: int

    def wire(self):
        return {'reading':self.raw,'lower_grid':self.lower,'upper_grid':self.upper,'rounded_code':self.next_code}
