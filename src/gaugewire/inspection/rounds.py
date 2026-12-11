from ..intake.service import fields, ident
from ..journal.service import for_run, open_segments, packet_info, save_issue
from ..receiver.service import decode, encode, info, outcome, read, report
from .contracts import DeskError


def lookup(collection, ident, label):
    if ident not in collection:
        raise DeskError(f'unknown {label}: {ident}')
    return collection[ident]


def locate(state, run, segment):
    entry = lookup(state['runs'],run,'run')
    return lookup(entry['segments'],segment,'segment')


def keys(args, segment=False):
    run = ident(fields(args,'run')['run'],'run')
    if segment:
        part = ident(fields(args,'segment')['segment'],'segment')
        return run, part
    return run


def issue(state, run, segment, calibration, step, rows):
    packet = {'center':calibration['center'], 'step':step, 'batch':calibration['batch'],
              'rows':rows,'run':run,'segment':segment}
    blob = encode(packet)
    details = dict(info(blob), header=[packet['center'],step], counts=outcome(packet), revision=state['revision'])
    save_issue(state,f'{run}/{segment}',blob,details)
    return {'packet':blob}


def delivery(state, args, received):
    run, segment = keys(args,True)
    blob, metadata = packet_info(state,run,segment)
    if info(blob)['sha256'] != metadata['sha256']:
        raise DeskError('issued packet digest does not match ledger')
    if received:
        return read(decode(blob),args.get('header'))
    return {'packet':blob}


def history(state,run):
    rows = for_run(state,run)
    return {'packets':rows,'formats':[list(key) for key in sorted({tuple(record['header']) for record in rows})]}


def reconcile(state,run,segment):
    schedule=locate(state,run,segment)
    blob,receipt=packet_info(state,run,segment)
    compared=report(blob,schedule)
    if compared['packet']['sha256']!=receipt['sha256']:
        raise DeskError('issued packet digest does not match ledger')
    compared['receipt']=receipt
    return compared


def run_summary(state,run):
    published=history(state,run)
    waiting=open_segments(state,run)
    counts={'ready':0,'missing':0,'review':0}
    for packet in published['packets']:
        for category in counts:
            counts[category]+=packet['counts'][category]
    return dict(published,waiting=waiting,states=counts)


def unissued_rows(state,run):
    plan=lookup(state['runs'],run,'run')['segments']
    waiting=open_segments(state,run)
    return {segment:plan[segment] for segment in waiting}


def copy_status(state,run,segment):
    blob, receipt=packet_info(state,run,segment)
    unpacked=info(blob)
    return {'verified':unpacked['sha256']==receipt['sha256'],'expected':receipt['sha256'],
            'observed':unpacked,'header':receipt['header']}
