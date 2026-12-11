import argparse
import json
from pathlib import Path

from .inspection.contracts import ACTIONS
from .inspection.service import perform
from .journal.service import Journal
from .receiver.service import copy, open_packet
from .transport.service import bench, demo, execute, replay, serve


def main():
    parser = argparse.ArgumentParser(description='Batch pressure gauge calibration and inspection replay')
    parser.add_argument('--log',default='gaugewire.json')
    sub=parser.add_subparsers(dest='action',required=True)
    for action in ACTIONS:
        command=sub.add_parser(action)
        command.add_argument('payload',help='JSON object or @file')
        if action in ('issue','read'):
            command.add_argument('--out',type=Path)
    play=sub.add_parser('play')
    play.add_argument('file',type=Path)
    play.add_argument('--header',nargs=2,type=int)
    sub.add_parser('demo')
    sub.add_parser('bench').add_argument('--size',type=int,default=1000)
    faults=sub.add_parser('fault-replay')
    faults.add_argument('--size',type=int,default=16)
    faults.add_argument('--seed',type=int,default=51)
    http=sub.add_parser('serve')
    http.add_argument('--host',default='127.0.0.1')
    http.add_argument('--port',type=int,default=8080)
    args=parser.parse_args()
    try:
        if args.action=='serve':
            serve(args.log,args.host,args.port)
            return
        if args.action=='demo':
            result=demo()
        elif args.action=='bench':
            result=bench(args.size)
        elif args.action=='fault-replay':
            result=replay(args.size,args.seed)
        elif args.action=='play':
            result=open_packet(args.file,args.header)
        else:
            payload=args.payload
            if payload.startswith('@'):
                payload=Path(payload[1:]).read_text(encoding='utf-8')
            result=execute(Journal(args.log),args.action,json.loads(payload),perform)
            if getattr(args,'out',None) is not None:
                copy(result['packet'],args.out)
        print(json.dumps(result))
    except (KeyError,ValueError,OSError) as error:
        parser.exit(2,f'{error}\n')


if __name__=='__main__':
    main()
