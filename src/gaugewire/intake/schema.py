from .contracts import GRADES, HIGH, InputError, KEY, LOW, MAX_BINS, MAX_READINGS, MAX_SEGMENTS


def fields(value, *names):
    if not isinstance(value, dict):
        raise InputError('expected an object')
    missing = [name for name in names if name not in value]
    if missing:
        raise InputError(f'missing fields: {", ".join(missing)}')
    return value


def ident(value, label='identifier'):
    if not isinstance(value, str) or not KEY.fullmatch(value):
        raise InputError(f'invalid {label}')
    return value


def bounded(value, start, stop, label):
    if type(value) is not int or not start <= value <= stop:
        raise InputError(f'invalid {label}: expected {start}..{stop}')
    return value


def coordinate(value):
    return bounded(value, LOW, HIGH, 'pressure reading')


def histogram(value):
    if not isinstance(value, list) or len(value) > MAX_BINS:
        raise InputError('invalid size of histogram')
    grouped = {}
    for row in value:
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise InputError('histogram row requires reading and count')
        reading = coordinate(row[0])
        count = bounded(row[1], 1, 10**12, 'histogram frequency')
        grouped[reading] = grouped.get(reading, 0) + count
    return [[reading, count] for reading, count in sorted(grouped.items())]


def readings(value):
    if not isinstance(value, list) or len(value) > MAX_READINGS:
        raise InputError('invalid size of readings')
    seen = set()
    output = []
    for row in value:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            raise InputError('reading needs id, value and grade')
        key = ident(row[0], 'reading id')
        amount = None if row[1] is None else coordinate(row[1])
        grade = row[2]
        if not isinstance(grade, str) or grade not in GRADES:
            raise InputError('unknown inspection grade')
        if key in seen:
            raise InputError('duplicate reading id')
        seen.add(key)
        output.append([key, amount, grade])
    return output


def segments(value):
    if not isinstance(value, dict) or not 1 <= len(value) <= MAX_SEGMENTS:
        raise InputError('invalid segment allocation')
    received = set()
    result = {}
    for key, records in value.items():
        name = ident(key, 'segment')
        rows = readings(records)
        for rid, _, _ in rows:
            if rid in received:
                raise InputError('reading id spans multiple segments')
            received.add(rid)
        result[name] = rows
    return result
