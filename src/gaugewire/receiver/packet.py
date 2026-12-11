import json

from ..intake.service import fields, ident
from ..quantize.service import decode_code, make_dial
from .contracts import MAX_BLOB, PacketError


def validate(packet):
    fields(packet, 'run','segment','batch','center','step','rows')
    for name in ('run','segment','batch'):
        ident(packet[name], name)
    make_dial(packet['center'], packet['step'])
    records = packet['rows']
    if not isinstance(records,list) or len(records)>1024:
        raise PacketError('invalid packet row count')
    seen = set()
    for row in records:
        fields(row,'id','state','code')
        key = ident(row['id'],'reading id')
        if key in seen:
            raise PacketError('duplicate packet row')
        seen.add(key)
        state, code = row['state'], row['code']
        if state == 'ready':
            if type(code) is not int or not -127 <= code <= 127:
                raise PacketError('invalid ready code')
        elif state == 'missing':
            if type(code) is not int or code != -128:
                raise PacketError('missing sentinel does not match state')
        elif state == 'review':
            if code is not None:
                raise PacketError('review row must not have a code')
        else:
            raise PacketError('unknown packet row state')
    return packet


def canonical(packet):
    return json.dumps(validate(packet), sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def decode_wire(raw):
    if not raw or len(raw)>MAX_BLOB:
        raise PacketError('invalid packet length')
    try:
        return validate(json.loads(raw))
    except (UnicodeError,json.JSONDecodeError) as err:
        raise PacketError('invalid packet JSON') from err


def reconstruct(packet):
    dial = make_dial(packet['center'],packet['step'])
    return [dict(record, value=decode_code(dial,record['code']) if record['state']=='ready' else None)
            for record in packet['rows']]


def match_schedule(packet,schedule):
    output=reconstruct(validate(packet))
    expected={name:(amount,grade) for name,amount,grade in schedule}
    actual={row['id']:row for row in output}
    rows=[]
    for name,(amount,grade) in expected.items():
        row=actual.get(name)
        if row is None:
            rows.append({'id':name,'status':'not_in_packet'})
            continue
        error=None
        if row['state']=='ready' and amount is not None:
            error=abs(amount-row['value'])
        rows.append({'id':name,'status':row['state'],'reading':amount,'grade':grade,
                     'recovered':row['value'],'error':error})
    return {'rows':rows,'unplanned':sorted(actual.keys()-expected.keys())}
