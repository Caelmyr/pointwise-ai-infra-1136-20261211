from collections import Counter
from itertools import accumulate
from bisect import bisect_right

from .contracts import CalibrationError, FrequencyMass, Quantiles


def combined(shards):
    tally = Counter()
    for bins in shards.values():
        for coordinate, amount in bins:
            tally[coordinate] += amount
    return sorted(tally.items())


def ranks(counts, fractions):
    total = sum(weight for _, weight in counts)
    if total <= 0:
        raise CalibrationError('calibration is empty')
    marks = list(accumulate(weight for _, weight in counts))
    results = []
    for numerator, denominator in fractions:
        if type(numerator) is not int or type(denominator) is not int or not 0 <= numerator <= denominator or denominator < 1:
            raise CalibrationError('rank must be in [0,1]')
        position = (total - 1) * numerator // denominator
        results.append(counts[bisect_right(marks, position)][0])
    return results


def quantiles(counts):
    markers = [(1,10), (1,2), (9,10), (1,1)]
    a, b, c, d = ranks(counts, markers)
    return Quantiles(a, b, c, d, sum(amount for _, amount in counts), len(counts))


def outside(rows, lower, upper):
    bins = [0, 0, 0]
    if upper < lower:
        raise CalibrationError('window end precedes start')
    for word, size in rows:
        if word < lower:
            bins[0] += size
        elif word > upper:
            bins[2] += size
        else:
            bins[1] += size
    return {'below': bins[0], 'inside': bins[1], 'above': bins[2]}


def leaves(shards):
    return {name: (ranks(sorted(bins), [(1,2)])[0] if bins else None) for name,bins in sorted(shards.items())}


def mass_at(merged, value):
    before = 0
    equal = 0
    after = 0
    for coordinate,frequency in merged:
        if coordinate < value:
            before += frequency
        elif coordinate == value:
            equal += frequency
        else:
            after += frequency
    return FrequencyMass(before,equal,after).wire()


def interval_buckets(merged, edges):
    """Walk disjoint closed-open bins once and retain off-grid population."""
    if len(edges)<2 or any(left>=right for left,right in zip(edges,edges[1:])):
        raise CalibrationError('profile edges must be strictly increasing')
    buckets = [0]*(len(edges)-1)
    left_tail = 0
    right_tail = 0
    index = 0
    for coordinate, frequency in merged:
        if coordinate < edges[0]:
            left_tail += frequency
            continue
        if coordinate >= edges[-1]:
            right_tail += frequency
            continue
        while coordinate >= edges[index+1]:
            index += 1
        buckets[index] += frequency
    frames = [{'lower':edges[i],'upper':edges[i+1],'frequency':count} for i,count in enumerate(buckets)]
    return {'bins':frames,'below':left_tail,'above_or_equal':right_tail}


def source_window(shards, low, high):
    report=[]
    for source,rows in sorted(shards.items()):
        counts=outside(rows,low,high)
        counts['source']=source
        counts['population']=counts['below']+counts['inside']+counts['above']
        report.append(counts)
    return report
