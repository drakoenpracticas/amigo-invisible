"""Amigo Invisible · Drako. Python 3.10+, no third-party dependencies."""
import argparse
from datetime import datetime, timezone
from getpass import getpass
import hashlib
from hmac import compare_digest
from html import escape
from http.cookies import SimpleCookie, CookieError
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.parse import parse_qs

ROOT = Path(__file__).parent
DAY = 86400
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
DUMMY = "0"*32 + ":" + "0"*128

SCHEMA = """
CREATE TABLE IF NOT EXISTS person(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 password TEXT, admin INTEGER NOT NULL DEFAULT 0, wishes TEXT NOT NULL DEFAULT '',
 invite TEXT UNIQUE, invite_until INTEGER
);
CREATE TABLE IF NOT EXISTS session(
 token TEXT PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES person(id),
 csrf TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS draw(
 giver INTEGER PRIMARY KEY REFERENCES person(id),
 recipient INTEGER NOT NULL UNIQUE REFERENCES person(id), CHECK(giver<>recipient)
);
CREATE TABLE IF NOT EXISTS tries (
 key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires INTEGER NOT NULL
);
"""

def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db

def init(path):
    fd = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
    os.close(fd)
    with connect(path) as db:
        db.executescript(SCHEMA)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def encode(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()

def matches(password, stored):
    candidate = stored or DUMMY
    return compare_digest(encode(password, candidate.split(":")[0]), candidate) and bool(stored)

def password_ok(value):
    return 12 <= len(value) <= 128

def draw_pairs(ids, rng=None):
    if len(ids) < 3 or len(set(ids)) != len(ids):
        raise ValueError("Se necesitan al menos tres participantes distintos.")
    rng = rng or secrets.SystemRandom()
    recipients = list(ids)
    while True:
        rng.shuffle(recipients)
        if all(a != b for a,b in zip(ids, recipients)):
            return list(zip(ids, recipients))

def page(title, content, nav=""):
    return f"""<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)} · Amigo Invisible</title>
<link rel="stylesheet" href="/style.css"><body><header><div class="wrap bar">
<a class="brand" href="/">🎁 <span>Amigo Invisible<small>UN PROYECTO DE DRAKO</small></span></a>{nav}</div></header>
<main class="wrap">{content}</main><footer class="wrap">HECHO POR DRAKO <span>·</span> El secreto se queda en el grupo.</footer></body></html>"""

def csrf_field(csrf):
    return f'<input type="hidden" name="csrf" value="{escape(csrf)}">'

def button_form(path, csrf, label, cls=""):
    return f'<form method="post" action="{path}">{csrf_field(csrf)}<button class="{cls}">{label}</button></form>'

def nav(csrf):
    return button_form("/salir", csrf, "Salir", "ghost")

def info(title, message, href="/", label="Volver"):
    return page(title, f'<section class="panel narrow"><h1>{escape(title)}</h1><p>{escape(message)}</p><a class="button" href="{href}">{label}</a></section>')

def login(csrf, error=""):
    banner = f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    return page("Entrar", f"""<section class="panel narrow"><p class="eyebrow">EL CLUB DEL REGALO SECRETO</p>
<h1>Regala sin pistas.</h1><p>Entra para ver las ideas del grupo y descubrir a quién te toca regalar.</p>{banner}
<form method="post" action="/entrar">{csrf_field(csrf)}<label>Correo<input type="email" name="email" autocomplete="username" required maxlength="254"></label>
<label>Contraseña<input type="password" name="password" autocomplete="current-password" maxlength="128" required></label>
<button>Entrar</button></form><p class="muted">¿Es tu primera vez? Abre la invitación que te pasó la persona que organiza el sorteo.</p></section>""")

def activate(person, csrf, token, error=""):
    banner = f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    return page("Activar cuenta", f"""<section class="panel narrow"><p class="eyebrow">INVITACIÓN AL GRUPO</p>
<h1>Hola, {escape(person["name"])}.</h1><p>Crea una contraseña para tu cuenta. Después podrás volver a entrar con tu correo.</p>{banner}
<form method="post" action="/activar">{csrf_field(csrf)}<input type="hidden" name="token" value="{escape(token)}">
<label>Contraseña<input name="password" type="password" autocomplete="new-password" minlength="12" maxlength="128" required></label>
<p class="muted">Usa al menos 12 caracteres.</p><button>Activar mi cuenta</button></form></section>""")

def dashboard(db, person, csrf, flash=""):
    admin = person["admin"]
    people = db.execute("SELECT id,name,wishes,password IS NOT NULL AS ready FROM person WHERE admin=0 ORDER BY name,id").fetchall()
    drawn = bool(db.execute("SELECT 1 FROM draw LIMIT 1").fetchone())
    count = sum(p["ready"] for p in people)
    notice = f'<p class="notice" role="status">{escape(flash)}</p>' if flash else ""
    if admin:
        status = "Sorteo hecho" if drawn else "Preparando el sorteo"
        items = "".join(f'<li><span>{escape(p["name"])}</span><small>{"Cuenta activa" if p["ready"] else "Pendiente"}</small></li>' for p in people)
        invite_form = "" if drawn else f"""<h2>Invita a alguien</h2><form method="post" action="/invitar">{csrf_field(csrf)}
        <label>Nombre<input name="name" maxlength="60" required></label>
        <label>Correo<input name="email" type="email" maxlength="254" required></label><button>Crear invitación</button></form>"""
        draw_button = (button_form("/sortear",csrf,"Hacer el sorteo") if not drawn and len(people) >= 3 and count == len(people) else "")
        hint = "Cada persona verá solo a quién le toca." if drawn else "Necesitas al menos 3 personas y que todas activen su cuenta. Una vez hecho el sorteo no se puede repetir desde la app."
        body = f"""<div class="intro"><p class="eyebrow">PANEL DE ORGANIZACIÓN</p><h1>{status}</h1><p>{hint}</p></div>{notice}
        <div class="grid"><section class="panel"><h2>El grupo</h2><p class="muted">{count} de {len(people)} cuentas activas</p><ul>{items}</ul>{draw_button}</section>
        <section class="panel">{invite_form or '<h2>Asignaciones privadas</h2><p>El panel no muestra quién regala a quién.</p>'}</section></div>"""
    else:
        assigned = db.execute("""SELECT p.name,p.wishes FROM draw d JOIN person p ON d.recipient=p.id WHERE d.giver=?""",(person["id"],)).fetchone()
        result = (f'<p class="eyebrow">TE TOCA REGALAR A</p><h2>{escape(assigned["name"])}</h2><p class="wishes">{escape(assigned["wishes"] or "Aún no ha escrito sus preferencias.")}</p>'
                  if assigned else '<p class="eyebrow">SORTEO PENDIENTE</p><h2>El sobre sigue cerrado.</h2><p>Cuando se haga el sorteo, solo tú podrás ver aquí a quién te toca regalar.</p>')
        friends = "".join(f'<article class="card"><h3>{escape(p["name"])}</h3><p class="wishes">{escape(p["wishes"] or "Aún no hay ideas.")}</p></article>' for p in people if p["id"] != person["id"] and p["ready"])
        body = f"""<div class="intro"><p class="eyebrow">TU ESPACIO PRIVADO</p><h1>Hola, {escape(person["name"])}.</h1></div>{notice}
        <div class="grid"><section class="panel result">{result}</section><section class="panel">
        <h2>Mis ideas de regalo</h2><p>El resto del grupo podrá leer estas ideas, no tu resultado.</p>
        <form method="post" action="/preferencias">{csrf_field(csrf)}
        <label for="wishes">¿Qué te haría ilusión?</label><textarea id="wishes" name="wishes" rows="4" maxlength="1000">{escape(person["wishes"])}</textarea>
        <button>Guardar mis ideas</button></form></section></div>
        <section class="group"><h2>Ideas del grupo</h2><div class="grid cards">{friends or '<p class="muted">Aún no hay otros participantes activos.</p>'}</div></section>"""
    return page("Mi grupo", body, nav(csrf))

def make_app(path, *, secure_cookie=True):
    init(path)
    def app(env, start):
        method = env.get("REQUEST_METHOD","GET")
        route = env.get("PATH_INFO","/")
        now = int(time.time())
        out = []
        def cookie(name, value, max_age):
            secure = "; Secure" if secure_cookie else ""
            out.append(("Set-Cookie", f"{name}={value}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure}"))
        def reply(status, body="", content_type="text/html; charset=utf-8"):
            raw = body.encode()
            start(status, out + [("Content-Type",content_type), ("Content-Length",str(len(raw))),
                    ("Cache-Control","no-store"), ("X-Content-Type-Options","nosniff"),
                    ("Referrer-Policy","no-referrer"), ("X-Frame-Options","DENY"),
                    ("Content-Security-Policy","default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")])
            return [raw]
        def redirect(location="/"):
            out.append(("Location",location))
            return reply("303 See Other")
        def err(status, title, words):
            return reply(status,info(title,words))
        if route == "/style.css" and method == "GET":
            return reply("200 OK", (ROOT/"style.css").read_text(encoding="utf-8"),"text/css; charset=utf-8")
        try:
            cookies = SimpleCookie(env.get("HTTP_COOKIE",""))
        except CookieError:
            cookies = {}
        def get_cookie(name):
            v = cookies.get(name)
            return v.value if v and TOKEN.fullmatch(v.value) else ""
        session_token = get_cookie("ai_session")
        guest = get_cookie("ai_csrf")
        with connect(path) as db:
            session = db.execute("""SELECT p.*,s.csrf FROM session s JOIN person p ON p.id=s.person_id
                                WHERE s.token=? AND s.expires>?""",(digest(session_token), now)).fetchone() if session_token else None
            if method == "GET":
                if route == "/":
                    if session:
                        return reply("200 OK",dashboard(db, session, session["csrf"]))
                    guest = guest or secrets.token_urlsafe(32)
                    cookie("ai_csrf", guest, 3600)
                    return reply("200 OK",login(guest))
                if route == "/activar":
                    if session:
                        return redirect()
                    token = parse_qs(env.get("QUERY_STRING","")).get("token",[""])[0]
                    person = db.execute("SELECT name FROM person WHERE invite=? AND invite_until>? AND password IS NULL",(digest(token),now)).fetchone() if TOKEN.fullmatch(token) else None
                    if not person:
                        return err("404 Not Found","Invitación no disponible","Ese enlace ha caducado o ya se ha utilizado.")
                    guest = guest or secrets.token_urlsafe(32)
                    cookie("ai_csrf",guest,3600)
                    return reply("200 OK",activate(person,guest,token))
                return err("404 Not Found","Página no encontrada","No existe esta página.")
            if method != "POST":
                return err("405 Method Not Allowed","Operación no disponible","Ese método no está permitido.")
            try:
                size = int(env.get("CONTENT_LENGTH") or "0")
                if not 0 < size <= 16000:
                    raise ValueError()
                if env.get("CONTENT_TYPE","").split(";")[0] != "application/x-www-form-urlencoded":
                    raise ValueError()
                form = parse_qs(env["wsgi.input"].read(size).decode(), keep_blank_values=True, max_num_fields=12)
            except (ValueError,UnicodeError):
                return err("400 Bad Request","Formulario no válido","Vuelve a intentarlo.")
            def val(key):
                return form.get(key,[""])[0]
            csrf = session["csrf"] if session else guest
            offered = val("csrf")
            if not csrf or not TOKEN.fullmatch(offered) or not compare_digest(offered,csrf):
                return err("403 Forbidden","Formulario caducado","Recarga la página y vuelve a intentarlo.")
            def sign_in(person_id):
                token = secrets.token_urlsafe(32)
                db.execute("DELETE FROM session WHERE expires<=?",(now,))
                db.execute("INSERT INTO session VALUES(?,?,?,?)",(digest(token),person_id,secrets.token_urlsafe(32),now+7*DAY))
                cookie("ai_session",token,7*DAY)
                cookie("ai_csrf","",0)
                return redirect()
            if route == "/entrar" and not session:
                email = val("email").strip().lower()[:254]
                password = val("password")
                keys = [digest("ip:"+env.get("REMOTE_ADDR","")), digest("email:"+email)]
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM tries WHERE expires<=?",(now,))
                for key in keys:
                    rec = db.execute("SELECT count FROM tries WHERE key=?",(key,)).fetchone()
                    if rec and rec["count"] >= 20:
                        return reply("429 Too Many Requests",login(csrf,"Demasiados intentos. Prueba en unos minutos."))
                for key in keys:
                    db.execute("INSERT INTO tries VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1",(key,now+600))
                db.commit()
                person = db.execute("SELECT id,password FROM person WHERE email=?",(email,)).fetchone()
                if len(password)>128 or not matches(password, person["password"] if person else None):
                    return reply("401 Unauthorized",login(csrf,"El correo o la contraseña no coinciden."))
                return sign_in(person["id"])
            if route == "/activar" and not session:
                token = val("token")
                if not TOKEN.fullmatch(token):
                    return err("404 Not Found","Invitación no disponible","Comprueba el enlace.")
                person = db.execute("SELECT id,name FROM person WHERE invite=? AND invite_until>? AND password IS NULL",(digest(token),now)).fetchone()
                if not person:
                    return err("404 Not Found","Invitación no disponible","Ese enlace ha caducado o ya se ha utilizado.")
                password = val("password")
                if not password_ok(password):
                    return reply("400 Bad Request",activate(person,csrf,token,"La contraseña debe tener entre 12 y 128 caracteres."))
                result = db.execute("UPDATE person SET password=?,invite=NULL,invite_until=NULL WHERE id=? AND invite=? AND invite_until>? AND password IS NULL",(encode(password),person["id"],digest(token),now))
                if result.rowcount != 1:
                    return err("409 Conflict","Invitación no disponible","Ese enlace ya se ha utilizado.")
                return sign_in(person["id"])
            if not session:
                return err("401 Unauthorized","Entra para continuar","Necesitas una cuenta activa.")
            if route == "/salir":
                db.execute("DELETE FROM session WHERE token=?",(digest(session_token),))
                cookie("ai_session","",0)
                return redirect()
            if route == "/preferencias" and not session["admin"]:
                wishes = val("wishes").strip()
                if len(wishes)>1000:
                    return err("400 Bad Request","El texto es demasiado largo","Puedes escribir hasta 1.000 caracteres.")
                db.execute("UPDATE person SET wishes=? WHERE id=?",(wishes,session["id"]))
                updated = db.execute("SELECT * FROM person WHERE id=?",(session["id"],)).fetchone()
                return reply("200 OK",dashboard(db,updated,csrf,"Tus ideas se han guardado."))
            if route in {"/invitar","/sortear"}:
                if not session["admin"]:
                    return err("403 Forbidden","Solo para organización","No tienes permiso para esta acción.")
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT 1 FROM draw LIMIT 1").fetchone():
                    return err("409 Conflict","Sorteo cerrado","El grupo ya se ha sorteado.")
                if route == "/invitar":
                    name, email = val("name").strip(),val("email").strip().lower()
                    if not (1 <= len(name) <= 60 and len(email)<=254 and EMAIL.fullmatch(email)):
                        return err("400 Bad Request","Datos no válidos","Revisa el nombre y el correo.")
                    if db.execute("SELECT 1 FROM person WHERE email=?",(email,)).fetchone():
                        return err("409 Conflict","Ese correo ya existe","Usa un correo distinto para cada cuenta.")
                    token=secrets.token_urlsafe(32)
                    db.execute("INSERT INTO person(name,email,invite,invite_until) VALUES(?,?,?,?)",(name,email,digest(token),now+3*DAY))
                    link="/activar?token="+token
                    return reply("200 OK",page("Invitación creada",f'<section class="panel narrow"><h1>Invitación para {escape(name)}</h1><p>Comparte este enlace solo con esa persona. Caduca en 3 días y se puede usar una sola vez.</p><label>Enlace de invitación<input readonly value="{link}"></label><p class="muted">Añade delante la dirección de tu servidor si compartes la invitación fuera de este navegador.</p><a class="button" href="/">Volver al grupo</a></section>',nav(csrf)))
                players=db.execute("SELECT id,password IS NOT NULL AS ready FROM person WHERE admin=0").fetchall()
                if len(players)<3 or not all(p["ready"] for p in players):
                    return err("409 Conflict","El grupo aún no está listo","Necesitas al menos tres cuentas activas y ninguna pendiente.")
                db.executemany("INSERT INTO draw VALUES(?,?)",draw_pairs([p["id"] for p in players]))
                return redirect()
            return err("404 Not Found","Página no encontrada","No existe esta página.")
    return app

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--db", default="amigo.sqlite3")
    commands=parser.add_subparsers(dest="cmd",required=True)
    admin=commands.add_parser("crear-admin")
    admin.add_argument("correo"); admin.add_argument("--nombre",default="Organización")
    serve=commands.add_parser("demo-local")
    serve.add_argument("--port",default=8765,type=int)
    args=parser.parse_args()
    if args.cmd=="crear-admin":
        email=args.correo.lower().strip()
        if not EMAIL.fullmatch(email) or not 1<=len(args.nombre.strip())<=60:
            parser.error("Nombre o correo no válido.")
        password=getpass("Contraseña (mínimo 12 caracteres): ")
        if not password_ok(password) or getpass("Repite la contraseña: ")!=password:
            parser.error("La contraseña no es válida o no coincide.")
        init(args.db)
        with connect(args.db) as db:
            if db.execute("SELECT 1 FROM person WHERE admin=1").fetchone():
                parser.error("Ya hay una cuenta de organización en esa base de datos.")
            db.execute("INSERT INTO person(name,email,password,admin) VALUES(?,?,?,1)",(args.nombre.strip(),email,encode(password)))
        print("Cuenta de organización creada.")
    else:
        from wsgiref.simple_server import make_server, WSGIRequestHandler
        class Quiet(WSGIRequestHandler):
            def log_request(self,*args,**kwargs):
                pass
        with make_server("127.0.0.1",args.port,make_app(args.db,secure_cookie=False),handler_class=Quiet) as server:
            print(f"Demo local: http://127.0.0.1:{args.port}",flush=True)
            server.serve_forever()

if __name__=="__main__":
    main()
