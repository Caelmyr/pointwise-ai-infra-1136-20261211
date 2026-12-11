import base64
import binascii
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile

from .contracts import MAX_BLOB, PacketError, PacketSummary
from .packet import canonical, decode_wire, match_schedule, reconstruct, validate


def encode(packet):
    return base64.b64encode(canonical(packet)).decode('ascii')


def transmit(blob):
    if not isinstance(blob,str) or len(blob)>(MAX_BLOB+2)//3*4:
        raise PacketError('invalid transport length')
    try:
        return base64.b64decode(blob, validate=True)
    except (binascii.Error,ValueError) as err:
        raise PacketError('invalid transport encoding') from err


def decode(blob):
    return decode_wire(transmit(blob))


def read(packet, expected=None):
    validate(packet)
    header = [packet['center'],packet['step']]
    if expected is not None and (not isinstance(expected,list) or len(expected)!=2 or
                                 any(type(x) is not int for x in expected) or expected != header):
        raise PacketError('receiver dial does not match issued packet')
    return {'header': header, 'rows': reconstruct(packet)}


def info(blob):
    raw = transmit(blob)
    packet = decode_wire(raw)
    return PacketSummary(hashlib.sha256(raw).hexdigest(),len(raw),packet['run'],packet['segment'],packet['batch']).wire()


def copy(blob, destination):
    raw = transmit(blob)
    decode_wire(raw)
    target = Path(destination)
    temporary = None
    try:
        with NamedTemporaryFile(dir=target.parent,suffix='.gwr.part',delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(raw)
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def open_packet(path, header=None):
    with Path(path).open('rb') as handle:
        raw = handle.read(MAX_BLOB+1)
    return read(decode_wire(raw),header)


def outcome(packet):
    counts = {'ready':0,'missing':0,'review':0}
    for row in reconstruct(validate(packet)):
        counts[row['state']] += 1
    return counts


def report(blob,schedule):
    packet=decode(blob)
    reviewed=match_schedule(packet,schedule)
    reviewed['header']=[packet['center'],packet['step']]
    reviewed['packet']=info(blob)
    reviewed['states']=outcome(packet)
    return reviewed


def select(blob,reading):
    packet=decode(blob)
    for row in reconstruct(packet):
        if row['id']==reading:
            return dict(row,header=[packet['center'],packet['step']])
    raise PacketError('packet does not contain that reading')


def extrema(blob):
    outputs=read(decode(blob))
    existing=[row for row in outputs['rows'] if row['state']=='ready']
    if not existing:
        return {'header':outputs['header'],'low':None,'high':None,'ready':0,'span':None}
    minimum=min(existing,key=lambda row:(row['value'],row['id']))
    maximum=max(existing,key=lambda row:(row['value'],row['id']))
    return {'header':outputs['header'],'low':dict(minimum),'high':dict(maximum),
            'ready':len(existing),'span':maximum['value']-minimum['value']}


def recover_band(blob, lower, upper):
    if type(lower) is not int or type(upper) is not int or lower>upper:
        raise PacketError('invalid receiver measurement band')
    issued=read(decode(blob))
    valid=[]
    skipped={'outside':0,'missing':0,'review':0}
    for row in issued['rows']:
        category=row['state']
        if category!='ready':
            skipped[category]+=1
        elif lower<=row['value']<=upper:
            valid.append(row)
        else:
            skipped['outside']+=1
    return {'header':issued['header'],'band':[lower,upper],'rows':valid,'skipped':skipped}
