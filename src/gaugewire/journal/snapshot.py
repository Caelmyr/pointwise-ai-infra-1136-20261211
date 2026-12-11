import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .contracts import JournalError, MAX_SNAPSHOT, SCHEMA


def validate(state):
    if state == {}:
        return state
    if not isinstance(state,dict) or state.get('schema') != SCHEMA:
        raise JournalError('invalid ledger schema')
    for container in ('batches','runs','issues','headers'):
        if not isinstance(state.get(container),dict):
            raise JournalError(f'invalid {container} record')
    revision = state.get('revision')
    if type(revision) is not int or revision < 0:
        raise JournalError('invalid revision')
    if set(state['issues']) != set(state['headers']):
        raise JournalError('issuance index disagrees with packet store')
    active = state.get('active')
    if active is not None and (not isinstance(active,dict) or active.get('batch') not in state['batches']):
        raise JournalError('invalid active calibration record')
    index_run(state)
    return state


def read(path):
    try:
        with path.open('rb') as stream:
            raw = stream.read(MAX_SNAPSHOT+1)
    except FileNotFoundError:
        return {}
    if len(raw)>MAX_SNAPSHOT:
        raise JournalError('ledger exceeds byte limit')
    try:
        return validate(json.loads(raw))
    except (UnicodeError,json.JSONDecodeError) as err:
        raise JournalError('invalid ledger JSON') from err


def write(path,value):
    raw = json.dumps(validate(value),sort_keys=True,ensure_ascii=True,separators=(',', ':'),allow_nan=False).encode('ascii')
    if len(raw)>MAX_SNAPSHOT:
        raise JournalError('ledger exceeds byte limit')
    partial = None
    try:
        with NamedTemporaryFile(dir=path.parent,suffix='.log.part',delete=False) as handle:
            partial = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        partial.replace(path)
    finally:
        if partial is not None:
            partial.unlink(missing_ok=True)


def index_run(state):
    """Validate persisted references without decoding archived packets."""
    for key,receipt in state['headers'].items():
        run,slash,segment=key.partition('/')
        plan=state['runs'].get(run)
        if not slash or not isinstance(plan,dict) or segment not in plan.get('segments',{}):
            raise JournalError('issued segment has no matching schedule')
        when=receipt.get('revision') if isinstance(receipt,dict) else None
        if type(when) is not int or not 0<=when<=state['revision']:
            raise JournalError('issued packet references invalid revision')
        if receipt.get('run')!=run or receipt.get('segment')!=segment:
            raise JournalError('issued packet references invalid identity')
