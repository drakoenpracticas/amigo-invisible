import io
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from app import make_app, connect, draw_pairs, encode


class Browser:
    def __init__(self, app):
        self.app, self.cookies = app, {}

    def request(self, url="/", **form):
        path, _, query=url.partition("?")
        data=urlencode(form).encode()
        env={}
        setup_testing_defaults(env)
        env.update(PATH_INFO=path, QUERY_STRING=query, REQUEST_METHOD="POST" if form else "GET",
            CONTENT_LENGTH=str(len(data)), CONTENT_TYPE="application/x-www-form-urlencoded",
            HTTP_COOKIE="; ".join(k+"="+v for k,v in self.cookies.items()))
        env["wsgi.input"]=io.BytesIO(data)
        def start(status, headers, exc_info=None):
            self.status=int(status.split()[0])
            self.headers=headers
            for key, value in headers:
                if key.lower()=="set-cookie":
                    name, token=value.split(";",1)[0].split("=",1)
                    self.cookies[name]=token
        stream = self.app(env, start)
        try:
            self.html=b"".join(stream).decode()
        finally:
            stream.close()
        self.csrf=(re.findall(r'name="csrf" value="([^"]+)',self.html) or [""])[0]
        return self.html

    def post(self,path,**form):
        assert self.csrf, "Load the page containing this form first."
        return self.request(path,csrf=self.csrf,**form)


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"test.sqlite3"
        self.app=validator(make_app(self.path, secure_cookie=False))
        self.password="regalos-para-el-equipo"
        with connect(self.path) as db:
            db.execute("INSERT INTO person(name,email,password,admin) VALUES(?,?,?,1)",("Organización","organizacion@example.test",encode(self.password)))
        self.admin=Browser(self.app)
        self.admin.request()
        self.admin.post("/entrar",email="organizacion@example.test",password=self.password)
        self.assertEqual(self.admin.status,303)

    def invite(self,name):
        self.admin.request()
        body=self.admin.post("/invitar",name=name,email=f"{name.lower()}@example.test")
        self.assertEqual(self.admin.status,200)
        return re.search(r'/activar\?token=[A-Za-z0-9_-]+',body).group()

    def activate(self, link):
        person=Browser(self.app)
        person.request(link)
        self.assertEqual(person.status,200)
        token=link.split("=",1)[1]
        person.post("/activar",token=token,password=self.password)
        self.assertEqual(person.status,303)
        return person

    def test_from_invitation_to_private_draw(self):
        people={}
        for name in ("Alba","Diego","Nora"):
            link=self.invite(name)
            person=people[name]=self.activate(link)
            self.assertEqual(person.request().count("El sobre sigue cerrado"),1)
            person.post("/preferencias",wishes="Ideas de "+name)
            self.assertIn("Tus ideas se han guardado",person.html)
            fresh=Browser(self.app)
            fresh.request(link)
            self.assertEqual(fresh.status,404)
        self.admin.request()
        self.admin.post("/sortear")
        self.assertEqual(self.admin.status,303)
        self.assertIn("Sorteo hecho",self.admin.request())
        self.assertNotIn("TE TOCA REGALAR A",self.admin.html)
        targets=[]
        for name, person in people.items():
            body=person.request()
            target=re.search(r'TE TOCA REGALAR A</p><h2>([^<]+)',body).group(1)
            self.assertIn(target,people)
            self.assertNotEqual(target,name)
            self.assertEqual(body.count("TE TOCA REGALAR A"),1)
            self.assertIn("Ideas de "+target,body)
            self.assertNotIn("@example.test",body)
            targets.append(target)
        self.assertEqual(set(targets),set(people))
        self.admin.post("/sortear")
        self.assertEqual(self.admin.status,409)

    def test_pending_signup_blocks_draw(self):
        for name in ("Alba","Diego","Nora"):
            link=self.invite(name)
            if name!="Nora":
                self.activate(link)
        self.admin.request()
        self.admin.post("/sortear")
        self.assertEqual(self.admin.status,409)

    def test_login_logout_and_anonymous_view(self):
        person=self.activate(self.invite("Alba"))
        person.request()
        person.post("/salir")
        self.assertEqual(person.status,303)
        self.assertIn("Regala sin pistas",person.request())
        self.assertNotIn("Ideas del grupo",person.html)
        person.post("/entrar",email="alba@example.test",password=self.password)
        self.assertEqual(person.status,303)
        self.assertIn("Hola, Alba",person.request())

    def test_members_cannot_organize(self):
        person=self.activate(self.invite("Alba"))
        person.request()
        person.post("/sortear")
        self.assertEqual(person.status,403)

    def test_pairing_has_no_self_match_and_unique_targets(self):
        for n in range(3,31):
            ids=list(range(n))
            pairs=draw_pairs(ids)
            self.assertEqual({y for x,y in pairs},set(ids))
            self.assertTrue(all(x!=y for x,y in pairs))

if __name__=="__main__":
    unittest.main()
