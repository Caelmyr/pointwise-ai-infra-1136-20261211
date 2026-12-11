from ..intake.contracts import GRADES
from .contracts import Dial, EncodeError, ErrorRow, GridNeighbors, LIMIT, STEPS


def make_dial(center, step):
    if type(center) is not int or not -1_000_000 <= center <= 1_000_000:
        raise EncodeError('dial center out of bounds')
    if type(step) is not int or step not in STEPS:
        raise EncodeError('step does not match receiver')
    return Dial(center, step)


def round_grid(numerator, step):
    lower, residual = divmod(numerator, step)
    if residual*2 < step:
        return lower
    if residual*2 > step:
        return lower+1
    return lower + (lower % 2)


def raw_code(amount, dial):
    return round_grid(amount-dial.center, dial.step)


def clip(code):
    return max(-LIMIT, min(LIMIT, code))


def decode_code(dial, code):
    if type(code) is not int or not -LIMIT <= code <= LIMIT:
        raise EncodeError('invalid measured code')
    return dial.center + code*dial.step


def check(record, dial):
    name, amount, grade = record
    source = raw_code(amount, dial)
    actual = clip(source)
    error = abs(amount - decode_code(dial, actual))
    return ErrorRow(name, amount, source, actual, error, GRADES[grade])


def neighbors(amount,dial):
    quotient,remainder = divmod(amount-dial.center,dial.step)
    lower = dial.center+quotient*dial.step
    upper = lower+dial.step if remainder else lower
    return GridNeighbors(amount,lower,upper,raw_code(amount,dial))


def intervals(dial, grade):
    if grade not in GRADES:
        raise EncodeError('unknown inspection grade')
    tolerance = GRADES[grade]
    ranges = []
    for code in range(-LIMIT,LIMIT+1):
        coordinate = decode_code(dial,code)
        delta_lo = min(tolerance,dial.step//2)
        delta_hi = delta_lo
        if code%2 and dial.step//2 <= tolerance:
            delta_lo -= 1
            delta_hi -= 1
        ranges.append({'code':code,'coordinate':coordinate,'first':coordinate-delta_lo,'last':coordinate+delta_hi})
    return ranges
