"""Evaluator-only HTTPS owner-loss checkpoint for native parent Lua hooks."""
import http.server
import json
import ssl
import threading


class NativeOwnerCheckpoint:
    def __init__(self, base, policy_path, certs):
        self.reached=threading.Event()
        self.release=threading.Event()
        self.visits=[]
        checkpoint=self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                checkpoint.visits.append(self.path)
                checkpoint.reached.set()
                checkpoint.release.wait(60)
                self.close_connection=True

        self.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certs/'server.pem',certs/'server.key')
        self.server.socket=context.wrap_socket(self.server.socket,server_side=True)
        origin=f'https://127.0.0.1:{self.server.server_port}'
        policy=json.loads(policy_path.read_text())
        policy['actions']['owner_checkpoint']=dict(origins=[origin],secrets=[],ca=str(certs/'ca.pem'))
        policy_path.write_text(json.dumps(policy))
        self.plugin=base/'owner-checkpoint.lua'
        request=json.dumps(dict(action='owner_checkpoint',method='GET',url=origin+'/round-1-complete'))
        self.plugin.write_text("hrns.on('harness_round',function(e) if e.round==1 and e.status=='evaluated' then "
            "host.exec({'hrns-broker',"+json.dumps(request)+"},60) end end)")
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()

    def close(self):
        self.release.set()
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)
