from .contracts import InputError, ReadingGroup, ShardStats
from .schema import bounded, coordinate, fields, histogram, ident, readings, segments


def ingest(shards, key, raw):
    name = ident(key, 'shard')
    bins = histogram(raw)
    if name in shards:
        if shards[name] != bins:
            raise InputError('shard duplicate does not match existing counts')
        return False
    shards[name] = bins
    return True


def overview(shards):
    rows = []
    for label, bins in sorted(shards.items()):
        count = sum(row[1] for row in bins)
        info = ShardStats(len(bins), count, bins[0][0] if bins else None, bins[-1][0] if bins else None)
        rows.append(dict(info.wire(), shard=label))
    return {'sources': rows, 'shards': len(rows), 'readings': sum(row['weight'] for row in rows)}


def itinerary(segments):
    summary = []
    for segment, measures in segments.items():
        by_grade = {'fine': 0, 'survey': 0}
        missing = 0
        for _, reading, grade in measures:
            by_grade[grade] += 1
            missing += reading is None
        summary.append({'segment': segment, 'counts': by_grade, 'missing': missing, 'rows': len(measures), 'extents': group_records(measures)})
    return summary


def selected(rows, query):
    name = ident(query, 'reading id')
    for segment, readings in rows.items():
        for key, amount, grade in readings:
            if key == name:
                return {'segment': segment, 'id': key, 'reading': amount, 'grade': grade}
    raise InputError('reading not scheduled')


def group_records(book):
    ready = {'fine':[], 'survey':[]}
    missing = {'fine':0, 'survey':0}
    for _,value,grade in book:
        if value is None:
            missing[grade] += 1
        else:
            ready[grade].append(value)
    report = {}
    for grade,bucket in ready.items():
        summary = ReadingGroup(len(bucket)+missing[grade],missing[grade],min(bucket,default=None),max(bucket,default=None))
        report[grade] = summary.wire()
    return report


def shard_readings(shards, query):
    value = coordinate(query)
    findings = []
    for label,bins in sorted(shards.items()):
        found = next((count for reading,count in bins if reading==value),0)
        if found:
            findings.append({'shard':label,'frequency':found})
    return {'coordinate':value,'found':findings,'population_at_coordinate':sum(row['frequency'] for row in findings)}


def filter_schedule(book, grades):
    if not isinstance(grades,list) or not grades or any(grade not in ('fine','survey') for grade in grades):
        raise InputError('expected inspection grades')
    targets=frozenset(grades)
    chosen={}
    for segment,rows in book.items():
        selected_rows=[row for row in rows if row[2] in targets]
        if selected_rows:
            chosen[segment]=selected_rows
    return itinerary(chosen)
