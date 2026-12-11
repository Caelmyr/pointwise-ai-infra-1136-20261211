from .contracts import MISSING_CODE, STEPS
from .lattice import check, clip, decode_code, intervals, make_dial, neighbors, raw_code, round_grid


def is_compliant(item):
    """Whether a graded reading may be delivered as a ready code.

    Two independent gates apply, both evaluated on the *unclipped* nearest
    grid code: the true signed code must stay inside the deliverable range
    ``-127..127`` (clipping an out-of-range code to an endpoint must never
    impersonate a measurement), and the readback error must fit the grade
    allowance (``fine`` 1, ``survey`` 2).
    """
    return item.unbounded_code == item.bounded_code and item.error <= item.tolerance


def choose(rows, center):
    """Deterministic issuance policy for one inspection ticket.

    Both receiver dials (step 2 and step 4, in receiver order) are scored
    with the same compliance gate used when encoding.  The desk issues the
    step that maximizes the number of records delivered as ``ready``.  A tie
    is resolved by keeping the receiver's first/finer step (``2``), so the
    choice is a pure function of the scheduled rows and the center and is
    identical across shard cuts, arrival order and retries.  ``None``
    (device not recorded) is a missing state, not a measurement, and never
    influences the choice.
    """
    reports = compare_steps(rows, center)
    chosen = reports[0]
    for report in reports[1:]:
        if report['counts']['eligible'] > chosen['counts']['eligible']:
            chosen = report
    return chosen['header'][1]


def policy_report(rows, center):
    """Machine-readable explanation of the deterministic desk decision."""
    reports = compare_steps(rows, center)
    return {'rule': 'max_compliant_records_then_finer_step',
            'steps': list(STEPS), 'chosen_step': choose(rows, center),
            'options': reports}


def encode(rows, center, step):
    dial = make_dial(center, step)
    result = []
    for ident, reading, grade in rows:
        if reading is None:
            result.append({'id': ident, 'code': MISSING_CODE, 'state': 'missing'})
            continue
        item = check([ident, reading, grade], dial)
        if is_compliant(item):
            result.append({'id': ident, 'code': item.bounded_code, 'state': 'ready'})
        else:
            # Out of the deliverable code range or beyond the grade error
            # window: no pressure code is issued; the record is handed to
            # the bench for re-measurement (review carries no code).
            result.append({'id': ident, 'code': None, 'state': 'review'})
    return result


def planned_errors(rows, center, step):
    dial = make_dial(center, step)
    details = []
    faults = {'rounding': 0, 'range': 0, 'missing': 0, 'eligible': 0}
    for row in rows:
        if row[1] is None:
            faults['missing'] += 1
            continue
        item = check(row,dial)
        details.append(item.wire())
        if item.unbounded_code != item.bounded_code:
            faults['range'] += 1
        elif item.error > item.tolerance:
            faults['rounding'] += 1
        else:
            faults['eligible'] += 1
    return {'header': dial.wire(), 'counts': faults, 'checks': details}


def compare_steps(rows, center):
    return [planned_errors(rows, center, step) for step in STEPS]


def eligible_ranges(center, step):
    dial = make_dial(center, step)
    return {'lowest': decode_code(dial, -127), 'highest': decode_code(dial, 127), 'step': step,
            'missing_code': MISSING_CODE}


def explain(reading,center,step):
    dial=make_dial(center,step)
    amount,grade=reading['reading'],reading['grade']
    if amount is None:
        return dict(reading,header=dial.wire(),state='missing')
    error=check([reading['id'],amount,grade],dial)
    return dict(reading,header=dial.wire(),grid=neighbors(amount,dial).wire(),
                nominal=error.wire(),valid=error.unbounded_code==error.bounded_code and error.error<=error.tolerance)


def lattice_report(center,step,grade):
    dial=make_dial(center,step)
    mapping=intervals(dial,grade)
    accepts=sum(row['last']-row['first']+1 for row in mapping)
    width=mapping[-1]['last']-mapping[0]['first']+1
    return {'header':dial.wire(),'grade':grade,'accepted':accepts,'gaps':width-accepts,'intervals':mapping}


def full_review(schedule,center):
    """Summarize the audited extent for a run without building any issued packet."""
    rows=[reading for segment in schedule.values() for reading in segment]
    outcome=[]
    for step in STEPS:
        result=planned_errors(rows,center,step)
        by_grade={'fine':0,'survey':0}
        grades={row[0]:row[2] for row in rows}
        ready=[item for item in result['checks']
               if item['unbounded_code']==item['code'] and item['error']<=item['tolerance']]
        for item in ready:
            by_grade[grades[item['id']]]+=1
        outcome.append({'header':result['header'],'counts':result['counts'],'ready_by_grade':by_grade})
    return outcome
