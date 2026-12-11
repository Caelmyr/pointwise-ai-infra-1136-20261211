from contextlib import contextmanager
import fcntl
from pathlib import Path

from .contracts import JournalError, SCHEMA, SnapshotInfo
from .snapshot import read, write


class Journal:
    def __init__(self,path):
        self.path = Path(path)

    def read(self):
        return read(self.path)

    @contextmanager
    def edit(self):
        lock = self.path.with_name(self.path.name+'.lock')
        with lock.open('a+b') as handle:
            fcntl.flock(handle,fcntl.LOCK_EX)
            try:
                data = self.read()
                yield data
                write(self.path,data)
            finally:
                fcntl.flock(handle,fcntl.LOCK_UN)


def fresh():
    return {'schema':SCHEMA,'revision':0,'batches':{},'runs':{},'issues':{},'headers':{},'active':None}


def overview(state):
    result = SnapshotInfo(len(state['runs']),len(state['batches']),len(state['issues']),state['revision']).wire()
    result['active'] = state['active']
    return result


def for_run(state, run):
    prefix = run + '/'
    return [dict(meta, segment=key[len(prefix):]) for key,meta in sorted(state['headers'].items()) if key.startswith(prefix)]


def packet_info(state,run,segment):
    key = f'{run}/{segment}'
    if key not in state['issues']:
        raise JournalError('requested packet has not been issued')
    return state['issues'][key], state['headers'][key]


def save_issue(state,key,blob,receipt):
    if key in state['issues']:
        raise JournalError('issued packet is immutable')
    state['headers'][key] = receipt.copy()
    state['issues'][key] = blob


def open_segments(state,run):
    if run not in state['runs']:
        raise JournalError('requested run is not scheduled')
    planned = state['runs'][run]['segments']
    return [segment for segment in sorted(planned) if f'{run}/{segment}' not in state['issues']]


def revisions(state):
    dates={}
    for key,value in state['headers'].items():
        revision=value['revision']
        bucket=dates.setdefault(revision,{'packets':[],'batches':set()})
        bucket['packets'].append(key)
        if 'batch' in value:
            bucket['batches'].add(value['batch'])
    return [{'revision':n,'packets':sorted(bucket['packets']),'batches':sorted(bucket['batches'])}
            for n,bucket in sorted(dates.items())]


def archive_status(store):
    path=store.path
    try:
        info=path.stat()
    except FileNotFoundError:
        return {'exists':False,'size':0,'updated_ns':None}
    return {'exists':True,'size':info.st_size,'updated_ns':info.st_mtime_ns}


def calibration_use(state,batch):
    grouped={}
    for key,meta in state['headers'].items():
        if meta['batch']!=batch:
            continue
        coordinate=tuple(meta['header'])
        grouped.setdefault(coordinate,[]).append(key)
    return [{'header':list(header),'packets':sorted(packets)} for header,packets in sorted(grouped.items())]


def recent(store):
    details=archive_status(store)
    if details['exists']:
        history=store.read()
        details['revision']=history['revision'] if history else None
    else:
        details['revision']=None
    return details
