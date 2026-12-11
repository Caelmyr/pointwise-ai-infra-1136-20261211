from ..calibration.service import calibrate, center_check, characterize, coverage, coverage_detail, distribution_view, overlap, references
from ..intake.service import bounded, coordinate, fields, filter_schedule, ident, ingest, itinerary, overview as inventory, segments, selected, shard_readings
from ..journal.service import calibration_use, fresh, overview, packet_info, revisions
from ..quantize.service import choose, compare_steps, encode, explain, full_review, lattice_report
from ..receiver.service import extrema, recover_band, select
from .contracts import ACTIONS, Calibration, DeskError, WRITES
from .rounds import copy_status, delivery, issue, keys, locate, lookup, reconcile, run_summary, unissued_rows


def material(state, run, segment):
    current = state['active']
    if current is None:
        raise DeskError('no active calibration')
    return current, locate(state,run,segment)


def perform(state, action, args):
    fields(args)
    if action not in ACTIONS:
        raise DeskError('unknown action')
    if not state:
        state.update(fresh())
    if action in WRITES:
        return change(state,action,args)
    return query(state,action,args)


def change(state, action, args):
    if action in ('load','calibrate'):
        batch = ident(fields(args,'batch')['batch'],'batch')
        if action == 'load':
            fields(args,'shard','bins')
            changed = ingest(state['batches'].setdefault(batch,{}),args['shard'],args['bins'])
            state['revision'] += changed
            return {'batch':batch,'changed':changed,'revision':state['revision']}
        center = calibrate(lookup(state['batches'],batch,'batch'))
        state['revision'] += 1
        state['active'] = Calibration(center,batch,state['revision']).wire()
        return state['active']
    run = keys(args)
    if action == 'queue':
        if run in state['runs']:
            raise DeskError('run already exists')
        arranged = segments(fields(args,'segments')['segments'])
        state['runs'][run] = {'segments':arranged}
        return {'run':run,'segments':len(arranged)}
    _, segment = keys(args,True)
    if f'{run}/{segment}' in state['issues']:
        return delivery(state,args,False)
    tuning, rows = material(state,run,segment)
    step = choose(rows,tuning['center'])
    return issue(state,run,segment,tuning,step,encode(rows,tuning['center'],step))


def query(state, action, args):
    if action == 'status':
        return overview(state)
    if action == 'revisions':
        return {'revisions':revisions(state),'active':state['active']}
    if action in ('read','receive'):
        return delivery(state,args,action=='receive')
    if action in ('profile','coverage','frequency','histogram','median-check','coverage-detail','ranks','calibration-use'):
        batch = ident(fields(args,'batch')['batch'],'batch')
        shards = lookup(state['batches'],batch,'batch')
        if action == 'coverage':
            return coverage(shards,fields(args,'band')['band'])
        if action == 'coverage-detail':
            return coverage_detail(shards,fields(args,'band')['band'])
        if action == 'frequency':
            point=coordinate(fields(args,'point')['point'])
            return dict(shard_readings(shards,point),inventory=inventory(shards))
        if action == 'histogram':
            return distribution_view(shards,fields(args,'edges')['edges'])
        if action == 'ranks':
            return references(shards,fields(args,'fractions')['fractions'])
        if action == 'calibration-use':
            return {'batch':batch,'formats':calibration_use(state,batch)}
        if action == 'median-check':
            point=coordinate(fields(args,'point')['point'])
            return center_check(shards,point)
        stats = characterize(shards)
        if 'step' in args and stats['profile'] is not None:
            step = bounded(args['step'],2,4,'diagnostic step')
            stats['spread'] = overlap(shards,stats['profile']['middle'],step)
        return stats
    if action == 'grid':
        current=state['active']
        if current is None:
            raise DeskError('no active calibration')
        fields(args,'step','grade')
        return lattice_report(current['center'],args['step'],args['grade'])
    run = keys(args)
    entry = lookup(state['runs'],run,'run')
    if action == 'itinerary':
        if 'grades' in args:
            planned=filter_schedule(entry['segments'],args['grades'])
        else:
            planned=itinerary(entry['segments'])
        return dict(run_summary(state,run),planned=planned)
    if action == 'round-review':
        active=state['active']
        if active is None:
            raise DeskError('no active calibration')
        work=unissued_rows(state,run)
        return {'batch':active['batch'],'segments':list(work),'options':full_review(work,active['center'])}
    if action == 'reading':
        record=selected(entry['segments'],fields(args,'reading')['reading'])
        if 'step' in args and state['active'] is not None:
            return explain(record,state['active']['center'],args['step'])
        return record
    _, segment = keys(args,True)
    if action == 'verify-copy':
        return copy_status(state,run,segment)
    if action == 'audit':
        return reconcile(state,run,segment)
    if action in ('packet-row','packet-range','receiver-band'):
        delivery(state,args,False)
        blob,_=packet_info(state,run,segment)
        if action == 'receiver-band':
            bounds=fields(args,'lower','upper')
            return recover_band(blob,bounds['lower'],bounds['upper'])
        if action == 'packet-range':
            return extrema(blob)
        return select(blob,ident(fields(args,'reading')['reading'],'reading id'))
    active, rows = material(state,run,segment)
    return {'batch':active['batch'],'options':compare_steps(rows,active['center'])}
