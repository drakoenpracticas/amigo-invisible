"""Start the preview with fictional, temporary data only."""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from wsgiref.simple_server import make_server, WSGIRequestHandler
from app import make_app, connect, encode, draw_pairs

DEMO_USERS = [
    ("Alba", "alba@example.test", "Un cuaderno bonito, calcetines divertidos o té de canela."),
    ("Diego", "diego@example.test", "Una novela de misterio, café en grano o un juego de cartas."),
    ("Nora", "nora@example.test", "Una planta pequeña, brochas de acuarela o chocolate negro."),
    ("Lucas", "lucas@example.test", "Un cómic, café de especialidad o un rompecabezas."),
]
DEMO_PASSWORD = "solo-para-la-demo!"

class Quiet(WSGIRequestHandler):
    def log_request(self,*args,**kwargs):
        pass

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT","3000")))
    parser.add_argument("--strictPort", action="store_true")
    args=parser.parse_args()
    with TemporaryDirectory(prefix="drako-demo-") as work:
        path=Path(work)/"demo.sqlite3"
        app=make_app(path,secure_cookie=False)
        with connect(path) as db:
            db.execute("INSERT INTO person(name,email,password,admin) VALUES(?,?,?,1)", ("Demo", "organizacion@example.test", encode(DEMO_PASSWORD)))
            db.executemany("INSERT INTO person(name,email,password,wishes) VALUES(?,?,?,?)",[(n,e,encode(DEMO_PASSWORD),w) for n,e,w in DEMO_USERS])
            ids=[p["id"] for p in db.execute("SELECT id FROM person WHERE admin=0 ORDER BY id")]
            db.executemany("INSERT INTO draw VALUES(?,?)",draw_pairs(ids))
        with make_server(args.host,args.port,app,handler_class=Quiet) as server:
            print(f"Demo de Drako escuchando en el puerto {args.port}",flush=True)
            server.serve_forever()

if __name__=="__main__":
    main()
