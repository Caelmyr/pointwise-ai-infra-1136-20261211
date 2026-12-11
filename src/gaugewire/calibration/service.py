from .contracts import CalibrationError
from .distribution import combined, interval_buckets, leaves, mass_at, outside, quantiles, ranks, source_window


def middle(rows):
    return ranks(sorted(rows), [(1,2)])[0]


def calibrate(shards):
    # The center belongs to the whole batch of valid weighted samples, never
    # to an average of per-shard medians.  `middle` is the weighted lower
    # median: for an even population it keeps the earlier of the two middle
    # samples (rank (total-1)//2 in expanded-sample order).  Merging first
    # makes the result independent of how the batch is cut into shards, of
    # bin/row arrival order and of legal identical retransmissions.
    return middle(combined(shards))


def characterize(shards):
    merged = combined(shards)
    evidence = quantiles(merged).wire() if merged else None
    return {'per_shard_midpoint': leaves(shards), 'profile': evidence,
            'weight_by_shard': {name: sum(n for _,n in bins) for name,bins in sorted(shards.items())}}


def coverage(shards, band):
    if not isinstance(band, list) or len(band) != 2 or any(type(value) is not int for value in band):
        raise CalibrationError('coverage requires integer bounds')
    return outside(combined(shards), *band)


def center_window(center, tolerance, step):
    if type(tolerance) is not int or tolerance < 0 or type(step) is not int or step <= 0:
        raise CalibrationError('invalid tolerance window')
    radius = step * 127 + tolerance
    return [center-radius, center+radius]


def overlap(shards, reference, step):
    """Summarize calibration mass near and beyond a receiver's dial range."""
    merged = combined(shards)
    result = {'coordinates': len(merged), 'input_range': [merged[0][0],merged[-1][0]] if merged else None}
    for grade, error in [('fine', 1), ('survey', 2)]:
        band = center_window(reference, error, step)
        result[grade] = dict(outside(merged, *band), window=band)
    return result


def distribution_view(shards, edges):
    if not isinstance(edges,list) or not 2 <= len(edges) <= 256 or any(type(edge) is not int for edge in edges):
        raise CalibrationError('profile requires 2 to 256 integer edges')
    merged = combined(shards)
    report = interval_buckets(merged,edges)
    report['total'] = sum(count for _,count in merged)
    return report


def center_check(shards, reference):
    merged = combined(shards)
    mass = mass_at(merged,reference)
    if not mass['population']:
        return dict(mass, index=None, owns_median=False)
    index = (mass['population']-1)//2
    return dict(mass,index=index,owns_median=mass['below']<=index<mass['below']+mass['equal'])


def references(shards, marks):
    if not isinstance(marks,list) or not 1<=len(marks)<=32:
        raise CalibrationError('expected a short list of rational rank positions')
    ordered=[]
    for pair in marks:
        if not isinstance(pair,list) or len(pair)!=2:
            raise CalibrationError('expected rational rank position')
        ordered.append(tuple(pair))
    merged=combined(shards)
    values=ranks(merged,ordered)
    return {'positions':[{'fraction':list(fraction),'value':value} for fraction,value in zip(ordered,values)],
            'population':sum(count for _,count in merged)}


def coverage_detail(shards,band):
    totals=coverage(shards,band)
    return {'bounds':band,'totals':totals,'sources':source_window(shards,*band)}
