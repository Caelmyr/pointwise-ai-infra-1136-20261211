import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from ..inspection.contracts import ACTIONS, WRITES
from ..inspection.service import perform
from ..journal.service import Journal, recent
from .contracts import MAX_BODY, Reply


def execute(store, operation, arguments, handler=perform):
    if operation in WRITES:
        with store.edit() as value:
            return handler(value,operation,arguments)
    return handler(store.read(),operation,arguments)


def dispatch(store, method, path, payload=None):
    key = urlsplit(path).path
    if method=='GET' and key=='/healthz':
        return Reply(200,{'ready':True,'archive':recent(store)})
    if method=='GET' and key=='/routes':
        return Reply(200,{'actions':[f'/records/{item}' for item in ACTIONS]})
    command = key[9:] if key.startswith('/records/') else None
    if command not in ACTIONS:
        return Reply(404,{'error':'unknown path'})
    if method != 'POST':
        return Reply(405,{'error':'use POST on record routes'})
    try:
        return Reply(200,execute(store,command,payload))
    except ValueError as error:
        return Reply(422,{'error':str(error)})
    except OSError:
        return Reply(503,{'error':'ledger temporarily unavailable'})


def handler(store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def reply(self, result):
            body = json.dumps(result.body).encode('utf-8')
            self.send_response(result.status)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.reply(dispatch(store,'GET',self.path))

        def do_POST(self):
            try:
                length = int(self.headers.get('Content-Length',''))
            except ValueError:
                self.reply(Reply(400,{'error':'invalid body length'}))
                return
            if not 1 <= length <= MAX_BODY:
                self.reply(Reply(413,{'error':'unsupported request size'}))
                return
            if self.headers.get_content_type() != 'application/json':
                self.reply(Reply(415,{'error':'use application/json'}))
                return
            try:
                body = self.rfile.read(length)
                if len(body)!=length:
                    raise ValueError('body ended early')
                payload = json.loads(body)
            except TimeoutError:
                self.close_connection = True
                self.reply(Reply(408,{'error':'body timed out'}))
                return
            except ValueError:
                self.reply(Reply(400,{'error':'invalid JSON body'}))
                return
            self.reply(dispatch(store,'POST',self.path,payload))

    return Handler


def serve(path,host,port):
    with ThreadingHTTPServer((host,port),handler(Journal(path))) as server:
        server.serve_forever()
