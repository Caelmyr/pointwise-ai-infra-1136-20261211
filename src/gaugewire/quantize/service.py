from .contracts import MISSING_CODE, STEPS
from .lattice import check, clip, decode_code, intervals, make_dial, neighbors, raw_code, round_grid


def choose(rows, center):
    return STEPS[0]


def encode(rows, center, step):
    dial = make_dial(center, step)
    result = []
    for ident, reading, grade in rows:
        if reading is None:
            result.append({'id': ident, 'code': MISSING_CODE, 'state': 'missing'})
        else:
            result.append({'id': ident, 'code': clip(raw_code(reading, dial)), 'state': 'ready'})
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
