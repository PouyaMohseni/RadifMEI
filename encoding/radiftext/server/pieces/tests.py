import json

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from .models import Profile, MAX_PIECES, Book, Gusheh, Piece, PieceVersion, Recording

User = get_user_model()


def mailed_link(kind):
    """The link in the last e-mail sent (#activate=… or #reset=…)."""
    import re
    return re.search(r"/editor/#" + kind + r"=(\S+)", mail.outbox[-1].body).group(1)


def make_account(client, email, password, name=""):
    """Signs up and opens the link e-mailed to the address: the account's token."""
    r = client.post("/api/auth/register", json.dumps({"email": email, "password": password, "name": name}), content_type="application/json")
    assert r.status_code == 200, r.json()
    r = client.post("/api/auth/activate", json.dumps({"link": mailed_link("activate")}), content_type="application/json")
    assert r.status_code == 200, r.json()
    return r.json()["token"]


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class Api(TestCase):
    def setUp(self):
        cache.clear()

    def call(self, method, url, data=None, token=None):
        kw = {"content_type": "application/json"}
        if token:
            kw["HTTP_AUTHORIZATION"] = "Bearer " + token
        r = getattr(self.client, method)("/api/" + url, json.dumps(data) if data is not None else None, **kw)
        return r.status_code, r.json()

    PW = "tar-and-setar-1922"

    def sign_in(self, email, name=""):
        return make_account(self.client, email, self.PW, name), None

    @override_settings(ALLOWED_HOSTS=["radif.simssa.ca", "testserver"], EDITOR_URL="https://radif.music/")
    def test_mailed_link_opens_where_signed_up(self):
        self.client.post("/api/auth/register", {"email": "old@test.org", "password": self.PW}, content_type="application/json",
                         HTTP_HOST="radif.simssa.ca")
        self.assertIn("https://radif.simssa.ca/editor/#activate=", mail.outbox[-1].body)

    @override_settings(EDITOR_URL="https://radif.music/", DEFAULT_FROM_EMAIL="Radif <radif@simssa.ca>")
    def test_sign_up_activates_by_email(self):
        st, out = self.call("post", "auth/register", {"email": "New@Test.org", "password": self.PW, "name": "Nava"})
        self.assertEqual((st, out), (200, {"sent": True, "email": "new@test.org"}))
        m = mail.outbox[-1]
        self.assertEqual((m.to, m.from_email, m.subject), (["new@test.org"], "Radif <radif@simssa.ca>", "Activate your Radif account"))
        self.assertIn("https://radif.music/editor/#activate=", m.body)
        link = mailed_link("activate")
        # not open yet: the right password says so, a wrong one says nothing more
        st, out = self.call("post", "auth/login", {"email": "new@test.org", "password": self.PW})
        self.assertEqual(st, 403)
        self.assertIn("Activate", out["error"])
        self.assertEqual(self.call("post", "auth/login", {"email": "new@test.org", "password": "wrong-one-here"})[0], 401)
        # signing up again sends the link again, the password unchanged
        st, out = self.call("post", "auth/register", {"email": "new@test.org", "password": "another-one-here-9"})
        self.assertEqual((st, len(mail.outbox)), (200, 2))
        self.assertEqual(self.call("post", "auth/activate", {"link": link[:-2] + "zz"})[0], 401)
        st, out = self.call("post", "auth/activate", {"link": link})
        self.assertEqual(st, 200, out)
        self.assertEqual((out["user"]["email"], out["user"]["name"], out["user"]["has_password"]), ("new@test.org", "Nava", True))
        self.assertEqual(self.call("post", "auth/activate", {"link": link})[0], 401)  # once
        self.assertEqual(self.call("post", "auth/activate", {"link": mailed_link("activate")})[0], 401)  # the second one too
        n = len(mail.outbox)
        st, out = self.call("post", "auth/login", {"email": "new@test.org", "password": self.PW})
        self.assertEqual((st, len(mail.outbox)), (200, n))  # signing in sends no e-mail
        self.assertEqual(self.call("post", "auth/register", {"email": "new@test.org", "password": self.PW})[0], 409)

    def test_forgotten_password(self):
        self.sign_in("a@test.org", "Ana")
        n = len(mail.outbox)
        st, out = self.call("post", "auth/forgot", {"email": "nobody@test.org"})
        self.assertEqual((st, out["sent"], len(mail.outbox)), (200, True, n))  # the same answer, no e-mail
        st, out = self.call("post", "auth/forgot", {"email": "A@test.org"})
        self.assertEqual((st, len(mail.outbox), mail.outbox[-1].subject), (200, n + 1, "A new password for Radif"))
        link = mailed_link("reset")
        self.assertEqual(self.call("post", "auth/reset", {"link": link, "password": "short"})[0], 400)
        st, out = self.call("post", "auth/reset", {"link": link, "password": "kamancheh-and-ney-7"})
        self.assertEqual(st, 200, out)
        self.assertEqual(self.call("post", "auth/reset", {"link": link, "password": "kamancheh-and-ney-8"})[0], 401)  # once
        self.assertEqual(self.call("post", "auth/login", {"email": "a@test.org", "password": self.PW})[0], 401)
        self.assertEqual(self.call("post", "auth/login", {"email": "a@test.org", "password": "kamancheh-and-ney-7"})[0], 200)
        # a closed account gets no link that works
        User.objects.filter(email="a@test.org").update(is_active=False)
        self.call("post", "auth/forgot", {"email": "a@test.org"})
        self.assertEqual(len(mail.outbox), n + 1)

    def test_register_and_sign_in(self):
        tok, _ = self.sign_in("a@test.org", "Ana")
        st, me = self.call("get", "me", token=tok)
        self.assertEqual((st, me["name"], me["superuser"]), (200, "Ana", False))
        st, out = self.call("post", "auth/register", {"email": "A@test.org", "password": self.PW})
        self.assertEqual(st, 409)
        st, out = self.call("post", "auth/login", {"email": "a@test.org", "password": "wrong-one-here"})
        self.assertEqual(st, 401)
        st, out = self.call("post", "auth/login", {"email": "A@Test.org", "password": self.PW})
        self.assertEqual(st, 200)
        self.assertEqual(self.call("get", "me")[0], 401)

    def test_proofreading_apart_from_visibility(self):
        from django.contrib.auth import get_user_model
        own, _ = self.sign_in("o@test.org", "Owner")
        su, _ = self.sign_in("s@test.org", "Boss")
        get_user_model().objects.filter(email="s@test.org").update(is_superuser=True)
        st, p = self.call("post", "pieces", {"title": "t", "rt": "C4", "status": "private",
                                             "proof": {"transcriber": "homr + Haiku", "transcription": "C4"}}, token=own)
        self.assertEqual((st, p["proof"]["transcriber"], p["proof"]["proofread"], p["status"]), (200, "homr + Haiku", False, "private"))
        st, out = self.call("patch", "pieces/" + p["id"], {"proof": {"proofread": True}}, token=own)
        self.assertEqual(st, 403)  # only a superuser proofreads
        st, out = self.call("patch", "pieces/" + p["id"], {"rt": "D4", "proof": {"proofread": True, "note": "one note"}}, token=su)
        self.assertEqual((st, out["proof"]["proofread"], out["proof"]["by"], out["proof"]["note"], out["status"]), (200, True, "Boss", "one note", "private"))
        st, out = self.call("patch", "pieces/" + p["id"], {"rt": "E4"}, token=own)
        self.assertEqual(st, 403)  # proofread: a superuser only
        st, out = self.call("get", "pieces/" + p["id"], token=own)
        self.assertEqual((out["editable"], out["proof"]["transcription"]), (False, "C4"))
        st, vs = self.call("get", f"pieces/{p['id']}/versions", token=su)
        self.assertEqual([(v["saved_by"], v["note"]) for v in vs["versions"]][:2], [("Boss", "proofread"), ("Owner", "")])
        # taken back and approved again with the music unchanged: no new versions, the last one says so
        n = len(vs["versions"])
        self.call("patch", "pieces/" + p["id"], {"rt": "D4", "proof": {"proofread": False}}, token=su)
        st, out = self.call("patch", "pieces/" + p["id"], {"rt": "D4", "proof": {"proofread": True}}, token=su)
        self.assertEqual((st, out["proof"]["proofread"]), (200, True))
        st, vs = self.call("get", f"pieces/{p['id']}/versions", token=su)
        self.assertEqual(len(vs["versions"]), n)
        self.assertIn("proofread taken back", vs["versions"][0]["note"])

    def test_a_save_after_someone_elses_is_refused(self):
        a, _ = self.sign_in("a@test.org")
        _, p = self.call("post", "pieces", {"title": "T", "rt": "C4 D4"}, a)
        self.assertEqual(p["version"], 1)
        st, q = self.call("patch", f"pieces/{p['id']}", {"rt": "C4 E4", "base": 1}, a)
        self.assertEqual((st, q["version"]), (200, 2))
        st, out = self.call("patch", f"pieces/{p['id']}", {"rt": "C4 F4", "base": 1}, a)  # started from 1: 2 is newer
        self.assertEqual(st, 409)
        st, out = self.call("patch", f"pieces/{p['id']}", {"rt": "C4 F4", "base": 2}, a)
        self.assertEqual(st, 200)
        User.objects.filter(email="a@test.org").update(is_superuser=True)
        st, vs = self.call("get", f"pieces/{p['id']}/versions", token=a)
        self.assertEqual([(v["n"], v["added"], v["removed"]) for v in vs["versions"]], [(3, 1, 1), (2, 1, 1), (1, 2, 0)])

    def test_assigning_proofreaders(self):
        s, _ = self.sign_in("boss@test.org")
        User.objects.filter(email="boss@test.org").update(is_superuser=True)
        g, _ = self.sign_in("gem@test.org", "Gemini agent")
        Profile.objects.filter(user__email="gem@test.org").update(role=Profile.AGENT)
        _, p = self.call("post", "pieces", {"title": "During", "rt": self.RT, "align": self.AL}, s)
        st, out = self.call("get", "assignments", token=s)
        self.assertEqual((st, [x["email"] for x in out["people"]]), (200, ["gem@test.org"]))
        st, out = self.call("post", "assignments", {"pieces": [p["id"]], "email": "gem@test.org", "assign": True}, s)
        self.assertEqual(out["changed"], 1)
        st, out = self.call("get", "pieces?mine=1&todo=1", token=g)
        self.assertEqual([x["id"] for x in out["editing"]], [p["id"]])
        self.assertEqual(self.call("get", "assignments", token=g)[0], 403)
        st, out = self.call("post", "assignments", {"pieces": [p["id"]], "status": "public"}, s)
        self.assertEqual((st, out["changed"], Piece.objects.get(pk=p["id"]).status), (200, 1, "public"))
        self.assertEqual(self.call("post", "assignments", {"pieces": [p["id"]], "status": "private"}, g)[0], 403)
        self.call("post", "assignments", {"pieces": [p["id"]], "email": "gem@test.org", "assign": False}, s)
        self.assertEqual(self.call("get", "pieces?mine=1&todo=1", token=g)[1]["editing"], [])

    def test_weak_password(self):
        st, out = self.call("post", "auth/register", {"email": "w@test.org", "password": "12345678"})
        self.assertEqual(st, 400)
        st, out = self.call("post", "auth/register", {"email": "w@test.org", "password": "short"})
        self.assertEqual(st, 400)

    def test_too_many_tries(self):
        self.sign_in("a@test.org")
        for _ in range(9):
            self.call("post", "auth/login", {"email": "a@test.org", "password": "nope-nope-nope"})
        st, out = self.call("post", "auth/login", {"email": "a@test.org", "password": self.PW})
        self.assertEqual(st, 429)

    def test_change_password(self):
        tok, _ = self.sign_in("a@test.org")
        st, out = self.call("patch", "me", {"old_password": "wrong", "password": "another-good-one-7"}, tok)
        self.assertEqual(st, 403)
        st, out = self.call("patch", "me", {"old_password": self.PW, "password": "another-good-one-7"}, tok)
        self.assertEqual(st, 200)
        self.assertEqual(self.call("get", "me", token=tok)[0], 401)  # the old token is gone
        self.assertEqual(self.call("get", "me", token=out["token"])[0], 200)

    def test_ten_pieces(self):
        tok, _ = self.sign_in("a@test.org")
        for i in range(MAX_PIECES):
            self.assertEqual(self.call("post", "pieces", {"title": f"p{i}", "rt": "x"}, tok)[0], 200)
        st, out = self.call("post", "pieces", {"title": "eleventh"}, tok)
        self.assertEqual(st, 403)
        self.assertIn("10 pieces", out["error"])

    def test_public_waits_for_a_superuser(self):
        tok, _ = self.sign_in("a@test.org")
        st, p = self.call("post", "pieces", {"title": "Mine", "rt": "x", "status": "public"}, tok)
        self.assertEqual(p["status"], "pending")
        self.assertEqual(self.call("get", "pieces")[1]["pieces"], [])  # not in the menu yet
        su_tok, _ = self.sign_in("boss@test.org")
        User.objects.filter(email="boss@test.org").update(is_superuser=True, is_staff=True)
        st, waiting = self.call("get", "review", token=su_tok)
        self.assertEqual([x["id"] for x in waiting["pieces"]], [p["id"]])
        st, out = self.call("post", f"pieces/{p['id']}/review", {"decision": "approve"}, su_tok)
        self.assertEqual(out["status"], "public")
        self.assertEqual([x["id"] for x in self.call("get", "pieces")[1]["pieces"]], [p["id"]])
        # the owner changes the music: it waits again
        st, out = self.call("patch", f"pieces/{p['id']}", {"rt": "y"}, tok)
        self.assertEqual(out["status"], "pending")

    def test_a_superusers_piece_goes_up_directly(self):
        s, _ = self.sign_in("boss@test.org")
        User.objects.filter(email="boss@test.org").update(is_superuser=True)
        st, p = self.call("post", "pieces", {"title": "Mine", "status": "public"}, s)
        self.assertEqual(p["status"], "public")
        self.assertEqual([x["id"] for x in self.call("get", "pieces")[1]["pieces"]], [p["id"]])

    def test_a_user_cannot_approve(self):
        tok, _ = self.sign_in("a@test.org")
        st, p = self.call("post", "pieces", {"title": "Mine", "status": "public"}, tok)
        self.assertEqual(self.call("post", f"pieces/{p['id']}/review", {"decision": "approve"}, tok)[0], 403)
        self.assertEqual(self.call("get", "review", token=tok)[0], 403)

    def test_private_link_and_others(self):
        a, _ = self.sign_in("a@test.org")
        b, _ = self.sign_in("b@test.org")
        _, p = self.call("post", "pieces", {"title": "Secret", "rt": "x"}, a)
        self.assertEqual(self.call("get", f"pieces/{p['id']}", token=b)[0], 404)
        self.assertEqual(self.call("get", f"pieces/{p['id']}")[0], 404)
        self.call("patch", f"pieces/{p['id']}", {"status": "link"}, a)
        st, got = self.call("get", f"pieces/{p['id']}")
        self.assertEqual((st, got["rt"], got["editable"]), (200, "x", False))
        self.assertEqual(self.call("get", "pieces")[1]["pieces"], [])  # a link piece is never listed
        self.assertEqual(self.call("patch", f"pieces/{p['id']}", {"rt": "hacked"}, b)[0], 403)
        self.assertEqual(self.call("delete", f"pieces/{p['id']}", token=b)[0], 403)
        self.assertEqual(Piece.objects.get(id=p["id"]).rt, "x")

    def test_editors(self):
        boss, _ = self.sign_in("boss@test.org")
        User.objects.filter(email="boss@test.org").update(is_superuser=True)
        owner, _ = self.sign_in("owner@test.org")
        ed, _ = self.sign_in("ed@test.org")
        ed2, _ = self.sign_in("ed2@test.org")
        other, _ = self.sign_in("other@test.org")
        _, p = self.call("post", "pieces", {"title": "Talai 1995 (Haiku)", "folder": "Shur / Kereshmeh", "rt": self.RT}, owner)
        _, q = self.call("post", "pieces", {"title": "Submitted", "folder": "Shur / Owj", "rt": self.RT, "status": "public"}, owner)
        pid, qid = p["id"], q["id"]
        self.assertEqual(q["status"], "pending")  # a user's piece is submitted, not public
        # not yet an editor: cannot be assigned; and only a superuser assigns
        self.assertEqual(self.call("patch", f"pieces/{pid}", {"editors": ["ed@test.org"]}, boss)[0], 400)
        Profile.objects.filter(user__email__in=["ed@test.org", "ed2@test.org"]).update(role=Profile.EDITOR)
        self.assertEqual(self.call("patch", f"pieces/{pid}", {"editors": ["ed@test.org"]}, owner)[0], 403)
        self.assertEqual(self.call("patch", f"pieces/{pid}", {"editors": ["ed@test.org"]}, ed)[0], 404)  # not assigned: hidden
        st, got = self.call("patch", f"pieces/{pid}", {"editors": ["ed@test.org"]}, boss)
        self.assertEqual((st, [x["email"] for x in got["editors"]]), (200, ["ed@test.org"]))
        # the assigned editor sees the private piece, finds it, and edits the music (a version with their name)
        st, got = self.call("get", f"pieces/{pid}", token=ed)
        self.assertEqual((st, got["editable"], got["editing"]), (200, True, True))
        self.assertEqual(self.call("get", "pieces?mine=1", token=ed)[1]["editing"][0]["id"], pid)
        st, got = self.call("patch", f"pieces/{pid}", {"rt": self.RT + "\n% checked", "title": got["title"], "status": "private"}, ed)
        self.assertEqual(st, 200, got)
        self.assertEqual(Piece.objects.get(id=pid).versions.order_by("-n").first().saved_by.email, "ed@test.org")
        self.assertEqual(self.call("patch", f"pieces/{pid}", {"folder": "elsewhere"}, ed)[0], 403)
        # every editor sees every submitted piece, but edits and approves only the assigned ones
        for t in (ed, ed2):
            corpus = {x["id"]: x["access"] for x in self.call("get", "corpus", token=t)[1]["pieces"]}
            self.assertEqual(corpus.get(qid), "submitted")
            self.assertIn(qid, [x["id"] for x in self.call("get", "review", token=t)[1]["pieces"]])
        self.assertEqual({x["id"]: x["access"] for x in self.call("get", "corpus", token=ed)[1]["pieces"]}[pid], "editing")
        self.assertNotIn(pid, [x["id"] for x in self.call("get", "corpus", token=ed2)[1]["pieces"]])
        self.assertEqual(self.call("patch", f"pieces/{qid}", {"rt": "x"}, ed)[0], 403)
        self.assertEqual(self.call("post", f"pieces/{qid}/review", {"decision": "approve"}, ed)[0], 403)
        self.call("patch", f"pieces/{qid}", {"editors": ["ed2@test.org"]}, boss)
        st, got = self.call("post", f"pieces/{qid}/review", {"decision": "approve"}, ed2)
        self.assertEqual((st, got["status"]), (200, "public"))
        # an editor who loses the role loses the pieces too
        Profile.objects.filter(user__email="ed@test.org").update(role="")
        self.assertEqual(self.call("get", f"pieces/{pid}", token=ed)[0], 404)
        # a plain user: neither the private piece nor the submitted list; the owner finds it as theirs
        self.assertEqual(self.call("get", f"pieces/{pid}", token=other)[0], 404)
        self.assertEqual(self.call("get", "review", token=other)[0], 403)
        self.assertNotIn(pid, [x["id"] for x in self.call("get", "corpus", token=other)[1]["pieces"]])
        self.assertNotIn(pid, [x["id"] for x in self.call("get", "corpus")[1]["pieces"]])
        self.assertEqual({x["id"]: x["access"] for x in self.call("get", "corpus", token=owner)[1]["pieces"]}[pid], "mine")
        self.assertIn(pid, [x["id"] for x in self.call("get", "corpus", token=boss)[1]["pieces"]])
        self.assertEqual(self.call("get", "me", token=ed2)[1]["role"], "editor")

    def test_page_images_become_files(self):
        import base64
        import tempfile
        from unittest import mock
        tmp = tempfile.mkdtemp()
        jpg = b"\xff\xd8\xff\xe0" + b"page" * 50
        uri = "data:image/jpeg;base64," + base64.b64encode(jpg).decode()
        tok, _ = self.sign_in("a@test.org")
        with mock.patch("pieces.images.images_dir", lambda: __import__("pathlib").Path(tmp)):
            align = {"format": "radif-alignment", "version": 2, "page": {"image": uri, "images": [uri, "scans/x.jpg", "data:text/html;base64,PGI+"]}}
            st, p = self.call("post", "pieces", {"title": "x", "rt": self.RT, "align": align}, tok)
            self.assertEqual(st, 200, p)
            self.assertEqual(p["align"]["page"]["images"][:2], [p["align"]["page"]["image"], "scans/x.jpg"])
            img = Piece.objects.get(id=p["id"]).align["page"]["image"]  # saved without a key
            self.assertRegex(img, r"^http://testserver/api/images/[0-9a-f]{64}\.jpg$")
            self.assertTrue(p["align"]["page"]["images"][2].startswith("data:text/html"))  # not an image: left alone
            name = img.rsplit("/", 1)[1]
            # not approved: the owner gets it with a key; without the key it is not there
            self.assertEqual(self.client.get("/api/images/" + name).status_code, 404)
            st, got = self.call("get", f"pieces/{p['id']}", token=tok)
            keyed = got["align"]["page"]["image"]
            self.assertIn("?k=", keyed)
            r = self.client.get(keyed.replace("http://testserver", ""))
            self.assertEqual((r.status_code, r["Content-Type"], b"".join(r.streaming_content)), (200, "image/jpeg", jpg))
            self.assertEqual(self.client.get("/api/images/" + name + "?k=1.abc").status_code, 404)
            # someone with only the link: no key
            self.call("patch", f"pieces/{p['id']}", {"status": "link"}, tok)
            other, _ = self.sign_in("b@test.org")
            st, got = self.call("get", f"pieces/{p['id']}", token=other)
            self.assertNotIn("?k=", got["align"]["page"]["image"])
            # saving the keyed address back keeps it bare
            st, got = self.call("patch", f"pieces/{p['id']}", {"align": {"format": "radif-alignment", "version": 2, "page": {"image": keyed}}}, tok)
            self.assertEqual(Piece.objects.get(id=p["id"]).align["page"]["image"], img)
            # approved: open to everyone, no key
            boss, _ = self.sign_in("boss@test.org")
            User.objects.filter(email="boss@test.org").update(is_superuser=True)
            self.call("patch", f"pieces/{p['id']}", {"status": "public"}, tok)
            self.assertEqual(self.call("post", f"pieces/{p['id']}/review", {"decision": "approve"}, boss)[0], 200)
            self.assertEqual(self.client.get("/api/images/" + name).status_code, 200)
            self.assertNotIn("?k=", self.call("get", f"pieces/{p['id']}")[1]["align"]["page"]["image"])
            self.assertEqual(self.client.get("/api/images/../settings.py").status_code, 404)
            self.assertEqual(self.client.get("/api/images/" + "0" * 64 + ".jpg").status_code, 404)
            # pieces saved before: the command moves theirs, and their versions'
            q = Piece.objects.create(owner=User.objects.get(email="a@test.org"), title="old", align={"page": {"image": uri}})
            from django.core.management import call_command
            call_command("images_to_files", base="https://radif.test", stdout=__import__("io").StringIO())
            q.refresh_from_db()
            self.assertEqual(q.align["page"]["image"], "https://radif.test/api/images/" + img.rsplit("/", 1)[1])
            self.assertFalse(any("data:image" in json.dumps(v.align) for v in PieceVersion.objects.all()))

    def test_closed_pieces_give_names_and_notes_only(self):
        boss, _ = self.sign_in("boss2@test.org")
        User.objects.filter(email="boss2@test.org").update(is_superuser=True)
        rt = "book: Pirniakan 2001\ndastgah: Shur\ngusheh: Owj\npage: 23\nnumber: 5\nkey: Bk4\n\nG4/8 A4/8 B4/4 ||\n"
        st, out = self.call("post", "pieces", {"title": "x", "rt": rt, "status": "private"}, boss)
        self.assertEqual(st, 200, out)
        st, out = self.call("get", "corpus")
        d = next(x for x in out["pieces"] if x["id"] == out["pieces"][0]["id"])
        self.assertEqual((d["access"], d["book"], d["gusheh"], d["tags"]), ("closed", "Pirniakan 2001", "Owj", []))
        for k in ("rt", "align", "pages", "recordings", "title"):
            self.assertNotIn(k, d)
        import shutil
        if shutil.which("node"):
            self.assertEqual(d["notes"][2][:3], ["B", "koron", 4])
            self.assertEqual(d["notes"][0][6:], ["23", 1, "1"])
        st, out = self.call("get", "corpus", token=boss)  # its owner opens it
        self.assertEqual(out["pieces"][0]["access"], "mine")
        self.assertIn("rt", out["pieces"][0])

    def test_gusheh_order(self):
        boss, _ = self.sign_in("boss@test.org")
        User.objects.filter(email="boss@test.org").update(is_superuser=True)
        def piece(book, gusheh, page, order=""):
            rt = f"book: {book}\ndastgah: Shur\ngusheh: {gusheh}\npage: {page}\n" + (f"order: {order}\n" if order else "") + "\nG4/4 ||\n"
            st, out = self.call("post", "pieces", {"title": book, "rt": rt, "status": "public"}, boss)
            self.assertEqual(st, 200, out)
        # book A: Daramad 1, Kereshmeh, Owj (Kereshmeh and Owj on one page); book B: Daramad 1, Owj, Kereshmeh
        piece("During 1995", "Daramad 1", 86); piece("During 1995", "Kereshmeh", 87); piece("During 1995", "Owj", 87, "2")
        piece("Talai 1995", "Daramad 1", 1); piece("Talai 1995", "Owj", 6); piece("Talai 1995", "Kereshmeh", 9)
        self.assertEqual(Piece.objects.get(book__name="During 1995", gusheh__name="Owj").place, 8702)
        modes = self.call("get", "order")[1]["modes"]
        shur = [(x["gusheh"], x["place"]) for x in modes["Shur"]]
        self.assertEqual(shur[0], ("Daramad 1", 0.0))
        self.assertEqual({g: v for g, v in shur}, {"Daramad 1": 0.0, "Kereshmeh": 0.75, "Owj": 0.75})

    def test_examples_only_by_a_superuser(self):
        a, _ = self.sign_in("a@test.org")
        st, _ = self.call("post", "pieces", {"title": "x", "example": "during-1995-segah-daramad"}, a)
        self.assertEqual(st, 403)
        s, _ = self.sign_in("boss@test.org")
        User.objects.filter(email="boss@test.org").update(is_superuser=True)
        st, p = self.call("post", "pieces", {"title": "During", "rt": "new", "example": "during-1995-segah-daramad"}, s)
        self.assertEqual((st, p["status"]), (200, "public"))
        ex = self.call("get", "examples")[1]["examples"]
        self.assertEqual(ex["during-1995-segah-daramad"]["rt"], "new")

    def test_limits(self):
        a, _ = self.sign_in("a@test.org")
        st, out = self.call("post", "pieces", {"rt": "x" * 200_001}, a)
        self.assertEqual(st, 400)
        st, out = self.call("post", "pieces", {"align": [1, 2]}, a)
        self.assertEqual(st, 400)


    RT = "book: During 1995\ndastgah: Shur\ngusheh: Daramad 1\npage: 86\n\nG4/4 A4\n"
    AL = {"format": "radif-alignment", "version": 2, "page": {"image": "scans/during-1995-p86.jpg", "notes": {"n1": [1, 2]}},
          "recordings": [{"url": "https://youtu.be/biI4sLYpO88", "performer": "Nur-Ali Borumand", "instrument": "tar",
                          "marks": {"n1": 1.5, "n2": 2.0}, "onsets": [1.4, 1.9], "range": [0, 60]}]}

    def test_versions_and_restore(self):
        a, _ = self.sign_in("a@test.org")
        User.objects.filter(email="a@test.org").update(is_superuser=True)
        _, p = self.call("post", "pieces", {"title": "One", "rt": "A4"}, a)
        self.call("patch", f"pieces/{p['id']}", {"rt": "B4"}, a)
        self.call("patch", f"pieces/{p['id']}", {"rt": "B4"}, a)  # nothing changed: no new version
        self.call("patch", f"pieces/{p['id']}", {"rt": "C5", "note": "third"}, a)
        st, vs = self.call("get", f"pieces/{p['id']}/versions", token=a)
        self.assertEqual([v["n"] for v in vs["versions"]], [3, 2, 1])
        self.assertEqual((vs["versions"][0]["note"], vs["versions"][0]["current"]), ("third", True))
        st, v1 = self.call("get", f"pieces/{p['id']}/versions/1", token=a)
        self.assertEqual(v1["rt"], "A4")
        st, out = self.call("post", f"pieces/{p['id']}/versions/1/restore", {}, a)
        self.assertEqual((st, out["rt"]), (200, "A4"))
        st, vs = self.call("get", f"pieces/{p['id']}/versions", token=a)
        self.assertEqual((vs["versions"][0]["n"], vs["versions"][0]["note"]), (4, "restored version 1"))
        # a signed-in user (even the owner of a piece) sees no history
        b, _ = self.sign_in("b@test.org")
        _, q = self.call("post", "pieces", {"title": "Mine", "rt": "A4"}, b)
        self.call("patch", f"pieces/{q['id']}", {"rt": "B4"}, b)
        self.assertEqual(self.call("get", f"pieces/{q['id']}/versions", token=b)[0], 403)
        self.assertEqual(self.call("get", f"pieces/{p['id']}/versions/1", token=b)[0], 403)
        self.assertEqual(self.call("post", f"pieces/{p['id']}/versions/2/restore", {}, b)[0], 403)
        self.assertEqual(PieceVersion.objects.filter(piece_id=q["id"]).count(), 2)  # kept all the same

    def test_every_version_is_kept_and_an_agent_edits_what_it_is_given(self):
        a, _ = self.sign_in("a@test.org")
        _, p = self.call("post", "pieces", {"title": "Many", "rt": "v0"}, a)
        for i in range(1, 60):
            self.call("patch", f"pieces/{p['id']}", {"rt": f"v{i}"}, a)
        ns = list(PieceVersion.objects.filter(piece_id=p["id"]).order_by("n").values_list("n", flat=True))
        self.assertEqual(ns, list(range(1, 61)))
        g, _ = self.sign_in("gemini@test.org", "Gemini agent")
        Profile.objects.filter(user__email="gemini@test.org").update(role=Profile.AGENT)
        self.assertEqual(self.call("patch", f"pieces/{p['id']}", {"rt": "x"}, g)[0], 404)  # not assigned to it: not even seen
        Piece.objects.get(pk=p["id"]).editors.add(User.objects.get(email="gemini@test.org"))
        st, out = self.call("get", "pieces?mine=1&todo=1", token=g)
        self.assertEqual([x["id"] for x in out["editing"]], [p["id"]])
        st, out = self.call("patch", f"pieces/{p['id']}", {"rt": "agent's fix", "note": "gemini: fixed a duration"}, g)
        self.assertEqual((st, out["rt"]), (200, "agent's fix"))
        self.assertEqual(self.call("patch", f"pieces/{p['id']}", {"proof": {"proofread": True}}, g)[0], 403)
        self.assertEqual(self.call("patch", f"pieces/{p['id']}", {"status": "public"}, g)[0], 403)
        self.assertEqual(self.call("get", f"pieces/{p['id']}/versions", token=g)[0], 200)  # its proofreaders see the history
        User.objects.filter(email="a@test.org").update(is_superuser=True)
        st, vs = self.call("get", f"pieces/{p['id']}/versions", token=a)
        self.assertEqual((vs["versions"][0]["note"], vs["versions"][0]["saved_by"]), ("gemini: fixed a duration", "Gemini agent"))
        st, out = self.call("post", f"pieces/{p['id']}/versions/60/restore", {}, a)
        self.assertEqual((st, out["rt"]), (200, "v59"))

    def test_an_assigned_editor_proofreads(self):
        a, _ = self.sign_in("owner@test.org")
        _, p = self.call("post", "pieces", {"title": "To check", "rt": "v0"}, a)
        e, _ = self.sign_in("ed@test.org"); o, _ = self.sign_in("other@test.org")
        Profile.objects.filter(user__email__in=["ed@test.org", "other@test.org"]).update(role=Profile.EDITOR)
        Piece.objects.get(pk=p["id"]).editors.add(User.objects.get(email="ed@test.org"))
        self.assertEqual(self.call("get", f"pieces/{p['id']}", token=e)[1]["may_proofread"], True)
        self.assertIn(self.call("patch", f"pieces/{p['id']}", {"proof": {"proofread": True}}, o)[0], (403, 404))  # not assigned
        st, out = self.call("patch", f"pieces/{p['id']}", {"proof": {"proofread": True, "note": "checked"}}, e)
        self.assertEqual((st, out["proof"]["proofread"], out["proof"]["by"]), (200, True, "ed"))
        self.assertEqual(self.call("patch", f"pieces/{p['id']}", {"rt": "later"}, e)[0], 403)  # proofread: a superuser only

    def test_corpus_tables(self):
        s, _ = self.sign_in("boss@test.org")
        User.objects.filter(email="boss@test.org").update(is_superuser=True)
        st, p = self.call("post", "pieces", {"title": "During", "rt": self.RT, "align": self.AL, "status": "public"}, s)
        piece = Piece.objects.get(id=p["id"])
        self.assertEqual((piece.book.name, piece.book.year, piece.gusheh.name, piece.gusheh.mode.name, piece.page),
                         ("During 1995", 1995, "Daramad 1", "Shur", "86"))
        r = Recording.objects.get(piece=piece)
        self.assertEqual((r.host, r.marks, r.onsets, r.end), ("youtube", 2, 2, 60))
        self.assertEqual(piece.pages.get().src, "scans/during-1995-p86.jpg")
        self.call("patch", f"pieces/{p['id']}", {"rt": self.RT.replace("Daramad 1", "Kereshmeh")}, s)
        self.assertEqual(Piece.objects.get(id=p["id"]).gusheh.name, "Kereshmeh")
        self.assertEqual(Gusheh.objects.count(), 2)
        self.assertEqual(Book.objects.count(), 1)
        st, c = self.call("get", "corpus")
        self.assertEqual((c["pieces"][0]["book"], c["pieces"][0]["gusheh"], c["pieces"][0]["recordings"][0]["performer"]),
                         ("During 1995", "Kereshmeh", "Nur-Ali Borumand"))
        st, cat = self.call("get", "catalog")
        self.assertEqual(cat["modes"][0]["gushehs"][0]["pieces"][0]["id"], p["id"])
        self.assertEqual(cat["books"][0]["proofread"], 0)
        Piece.objects.filter(id=p["id"]).update(proofread=True)
        self.assertEqual(self.call("get", "catalog")[1]["books"][0]["proofread"], 1)

    def test_onsets_from_a_file(self):
        import io
        import wave
        import numpy as np
        sr, times = 22050, [0.5, 1.1, 1.6, 2.4]
        x = np.random.default_rng(0).normal(0, 0.003, int(3.2 * sr))  # a quiet room
        for t in times:
            n = np.arange(int(0.35 * sr))
            fade = np.minimum(1, (len(n) - n) / (0.05 * sr))  # dies away (a cut would be a click: an onset)
            x[int(t * sr):int(t * sr) + len(n)] += 0.6 * np.exp(-n / sr * 9) * np.sin(2 * np.pi * 220 * n / sr) * fade
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((x * 32767).astype("<i2").tobytes())
        a, _ = self.sign_in("a@test.org")
        def send(**extra):
            buf.seek(0)
            from django.core.files.uploadedfile import SimpleUploadedFile
            f = SimpleUploadedFile("take.wav", buf.read(), content_type="audio/wav")
            r = self.client.post("/api/onsets", dict(audio=f, **extra), HTTP_AUTHORIZATION="Bearer " + a)
            return r.status_code, r.json()
        self.assertEqual(send()[0], 403)  # an account alone does not run things on the server
        Profile.objects.filter(user__email="a@test.org").update(can_run=True)
        st, out = send()
        self.assertEqual(st, 200, out)
        self.assertEqual(len(out["onsets"]), 4)
        for got, want in zip(out["onsets"], times):
            self.assertLess(abs(got - want), 0.03)
        st, again = send()
        self.assertTrue(again["cached"])
        st, part = send(start="1.0", end="2.0")
        self.assertEqual(len(part["onsets"]), 2)
        self.assertTrue(all(1.0 <= t <= 2.0 for t in part["onsets"]))
        self.assertEqual(self.client.post("/api/onsets", {}).status_code, 401)


class LoadExamples(TestCase):
    def test_load_and_keep(self):
        import tempfile
        from pathlib import Path
        from django.core.management import call_command
        d = Path(tempfile.mkdtemp())
        (d / "talai-1995-segah-daramad.rt").write_text("book: Talai 1995\ndastgah: Segah\ngusheh: Daramad 1\n\nC5/4\n")
        (d / "talai-1995-segah-daramad.align.json").write_text('{"format": "radif-alignment"}')
        User.objects.create_user("boss@test.org", "boss@test.org", "x" * 12, is_superuser=True)
        call_command("load_examples", str(d))
        p = Piece.objects.get(example="talai-1995-segah-daramad")
        self.assertEqual((p.title, p.folder, p.status, p.align["format"]), ("Talai 1995, Daramad 1", "Segah / Daramad 1", "public", "radif-alignment"))
        p.rt = "edited"; p.save()
        call_command("load_examples", str(d))  # an edited example is kept
        self.assertEqual(Piece.objects.get(example="talai-1995-segah-daramad").rt, "edited")
        self.assertEqual(self.client.get("/api/pieces").json()["pieces"], [])  # examples stay out of the shared list


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class Jobs(TestCase):
    """Detection jobs: the cluster is stood in for; the worker's two calls are made by hand."""
    PW = "tar-and-setar-1922"

    def setUp(self):
        import tempfile
        from unittest import mock
        cache.clear()
        self.tmp = tempfile.mkdtemp()
        self.patches = [mock.patch("pieces.views.jobs_dir", lambda: __import__("pathlib").Path(self.tmp)),
                        mock.patch("pieces.jobs.available", lambda: True),
                        mock.patch("pieces.jobs.launch", self.fake_launch),
                        mock.patch("pieces.jobs.state", lambda name: ("running", ""))]
        for p in self.patches:
            p.start()
        self.launched = []
        self.tok = make_account(self.client, "j@test.org", self.PW)
        Profile.objects.filter(user__email="j@test.org").update(can_run=True)  # given access by the admin

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def fake_launch(self, job, token, gpu):
        self.launched.append((job.id, token, gpu))
        return f"radif-{job.kind}-{job.id}"

    def submit(self, kind="page", data=b"\x89PNG fake page", params='{"key": 4}', token=None):
        from django.core.files.uploadedfile import SimpleUploadedFile
        r = self.client.post("/api/jobs", {"kind": kind, "params": params, "file": SimpleUploadedFile("p.png", data)},
                             HTTP_AUTHORIZATION="Bearer " + (token or self.tok))
        return r.status_code, r.json()

    def test_page_job_round_trip(self):
        st, j = self.submit()
        self.assertEqual((st, j["status"], j["gpu"]), (200, "queued", True))
        jid, wtok, gpu = self.launched[0]
        # the worker fetches the file with its token, and only with it
        self.assertEqual(self.client.get(f"/api/jobs/{jid}/input").status_code, 404)
        r = self.client.get(f"/api/jobs/{jid}/input", HTTP_X_JOB_TOKEN=wtok)
        self.assertEqual(b"".join(r.streaming_content), b"\x89PNG fake page")
        res = {"staves": [{"top": 1, "bot": 5}], "heads": [{"x": 3, "y": 4, "staff": 0}]}
        r = self.client.post(f"/api/jobs/{jid}/result", json.dumps({"ok": True, "result": res}), content_type="application/json", HTTP_X_JOB_TOKEN=wtok)
        self.assertEqual(r.status_code, 200)
        r = self.client.get(f"/api/jobs/{jid}", HTTP_AUTHORIZATION="Bearer " + self.tok).json()
        self.assertEqual((r["status"], r["result"]), ("done", res))
        # the same page again: the answer at once, no new job
        st, j2 = self.submit()
        self.assertEqual((j2["id"], j2["status"], len(self.launched)), (jid, "done", 1))
        # someone else cannot read it by its id
        k = make_account(self.client, "k@test.org", self.PW)
        self.assertEqual(self.client.get(f"/api/jobs/{jid}", HTTP_AUTHORIZATION="Bearer " + k).status_code, 403)  # no access
        Profile.objects.filter(user__email="k@test.org").update(can_run=True)
        self.assertEqual(self.client.get(f"/api/jobs/{jid}", HTTP_AUTHORIZATION="Bearer " + k).status_code, 404)

    def test_runs_need_access(self):
        plain = make_account(self.client, "plain@test.org", self.PW)
        self.assertFalse(self.client.get("/api/me", HTTP_AUTHORIZATION="Bearer " + plain).json()["can_run"])
        for kind in ("page", "onsets", "align"):
            self.assertEqual(self.submit(kind, token=plain)[0], 403)
        self.assertEqual(self.launched, [])
        self.assertTrue(self.client.get("/api/me", HTTP_AUTHORIZATION="Bearer " + self.tok).json()["can_run"])

    def test_onsets_job_on_a_cpu(self):
        st, j = self.submit("onsets", b"RIFF fake audio", '{"start": 1.5, "end": 20}')
        self.assertEqual((st, j["kind"], j["gpu"]), (200, "onsets", False))
        jid, wtok, _ = self.launched[0]
        self.client.post(f"/api/jobs/{jid}/result", json.dumps({"ok": False, "error": "no audio"}), content_type="application/json", HTTP_X_JOB_TOKEN=wtok)
        r = self.client.get(f"/api/jobs/{jid}", HTTP_AUTHORIZATION="Bearer " + self.tok).json()
        self.assertEqual((r["status"], r["error"]), ("failed", "no audio"))

    def test_needs_sign_in_and_a_cluster(self):
        from unittest import mock
        from django.core.files.uploadedfile import SimpleUploadedFile
        r = self.client.post("/api/jobs", {"kind": "page", "file": SimpleUploadedFile("p.png", b"x")})
        self.assertEqual(r.status_code, 401)
        with mock.patch("pieces.jobs.available", lambda: False):
            st, out = self.submit(data=b"another page")
        self.assertEqual((st, out.get("jobs")), (503, False))
        st, out = self.submit(kind="video")
        self.assertEqual(st, 400)


class NoEmptyVersions(TestCase):
    def test_spaces_alone_make_no_version(self):
        from django.contrib.auth import get_user_model
        u = get_user_model().objects.create_user("w@x.y", "w@x.y", "pw-123456")
        p = Piece(owner=u, title="t", rt="clef: G\n\nC5/4 D5/4 ||\n")
        p.save(by=u, note="first")
        p.rt = "clef: G\n\nC5/4  D5/4 || \n\n"
        p.save(by=u, note="spaces")
        self.assertEqual(p.versions.count(), 1)
        p.rt = "clef: G\n\nC5/4 E5/4 ||\n"
        p.save(by=u, note="a note")
        self.assertEqual(p.versions.count(), 2)



class NamesFromHeaders(TestCase):
    def test_a_book_piece_is_named_by_its_header(self):
        from django.contrib.auth import get_user_model
        u = get_user_model().objects.create_user("n@x.y", "n@x.y", "pw-123456")
        p = Piece(owner=u, title="Talai 1995, Owj (batch 3)", folder="old", rt="book: Pirniakan 2001\ndastgah: Shur\ngusheh: Qajar\nnumber: 17\n\nC5/4 ||\n")
        p.save(by=u)
        self.assertEqual((p.title, p.folder), ("Pirniakan 2001, Qajar (no. 17)", "Shur / Qajar"))
        p.rt = p.rt.replace("gusheh: Qajar", "gusheh: Qajar-e dovvom")
        p.save(by=u)
        self.assertEqual(p.folder, "Shur / Qajar-e dovvom")
        n = p.versions.count()
        p.save(by=u)  # unchanged: no version
        self.assertEqual(p.versions.count(), n)
        own = Piece(owner=u, title="my sketch", folder="Drafts", rt="clef: G\n\nC5/4 ||\n")
        own.save(by=u)
        self.assertEqual((own.title, own.folder), ("my sketch", "Drafts"))


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
                   RESEARCH_PER_MINUTE=50, RESEARCH_PER_DAY=500)
class Research(TestCase):
    """The research API: counts and places only, research tokens and their limits."""
    HEAD = "book: {book}\ndastgah: Shur\ngusheh: {g}\npage: {page}\nclef: G\nkey: Bb4\n\n"
    TALAI = "{D5/8 [riz] C5/8} Bk4/4 [tekiyeh] A4/4 G4/2 [staccato] ||\n"
    DURING = "D5/4 C5/4 Bk4/4 [rast] A4/4 G4/2 [rast] ||\n"

    def setUp(self):
        from . import research
        cache.clear()
        research.reset()
        self.boss = User.objects.create_user("boss@r.org", "boss@r.org", "pw-boss-123456", is_superuser=True)
        for book, g, page, music in (("Talai 1995", "Daramad", "10", self.TALAI), ("During 1995", "Daramad", "20", self.DURING),
                                     ("Talai 1995", "Kereshmeh", "12", self.DURING)):
            Piece(owner=self.boss, rt=self.HEAD.format(book=book, g=g, page=page) + music).save(by=self.boss)

    def call(self, method, url, data=None, token=None):
        kw = {"content_type": "application/json"}
        if token:
            kw["HTTP_AUTHORIZATION"] = "Bearer " + token
        r = getattr(self.client, method)("/api/" + url, json.dumps(data) if data is not None else None, **kw)
        return r.status_code, r.json()

    def user_token(self):
        return make_account(self.client, "m@r.org", "tar-and-setar-1922", "M")

    def research_token(self, **kw):
        st, out = self.call("post", "research/tokens", dict({"name": "my agent"}, **kw), self.user_token())
        self.assertEqual(st, 200, out)
        return out

    def test_needs_a_token(self):
        self.assertEqual(self.call("get", "research")[0], 401)

    def test_answers_give_no_text_or_notes(self):
        tok = self.research_token()["token"]
        st, a = self.call("get", "research", token=tok)
        self.assertEqual((st, a["scope"]["pieces"], a["gushehs"], a["scope"]["books"]), (200, 3, 2, 2))
        for tool, args in (("query", {"group_by": ["book"], "metrics": ["pieces", "gushehs", "notes", "sign:riz"]}),
                           ("pitch_profile", {"group_by": "book"}), ("sign_profile", {"by_pitch": True}),
                           ("seyir", {"parts": 4}), ("compare", {"gusheh": "daramad"})):
            st, out = self.call("post", f"research/{tool}", args, tok)
            self.assertEqual(st, 200, (tool, out))
            text = json.dumps(out)
            self.assertNotIn('"rt"', text)
            self.assertNotIn("D5/8", text)

    def test_metadata_counts(self):
        tok = self.research_token()["token"]
        st, out = self.call("post", "research/values", {"field": "gusheh", "filters": {"book": "talai"}}, tok)
        self.assertEqual(st, 200, out)
        self.assertEqual({v["value"] for v in out["values"]}, {"Daramad", "Kereshmeh"})
        self.assertEqual(out["scope"]["matched"], {"book": ["Talai 1995"]})
        st, out = self.call("post", "research/query", {"group_by": "book", "metrics": ["gushehs", "sign:riz", "western_signs"],
                                                       "sort": "book"}, tok)
        rows = {r["book"]: r for r in out["rows"]}
        self.assertEqual((rows["Talai 1995"]["gushehs"], rows["Talai 1995"]["sign:riz"], rows["Talai 1995"]["western_signs"]), (2, 1, 1))
        self.assertEqual((rows["During 1995"]["sign:riz"], rows["During 1995"]["western_signs"]), (0, 0))

    def test_which_notes_carry_which_signs(self):
        tok = self.research_token()["token"]
        st, out = self.call("post", "research/sign_profile", {"filters": {"book": "Talai 1995", "gusheh": "Daramad"},
                                                              "by_pitch": True}, tok)
        signs = {s["sign"]: s for s in out["groups"][0]["signs"]}
        self.assertEqual((signs["riz"]["family"], signs["riz"]["on_pitches"]), ("radif", {"D5": 1.0}))
        self.assertEqual((signs["tekiyeh"]["on_pitches"], signs["staccato"]["family"]), ({"Bk4": 1.0}, "western"))

    def test_melody_search_gives_places(self):
        tok = self.research_token()["token"]
        st, out = self.call("post", "research/find_melody", {"query": "D5 C5 Bk4"}, tok)
        self.assertEqual((st, out["matches"]), (200, 3), out)
        self.assertEqual(set(out["places"][0]), {"piece", "book", "mode", "gusheh", "page", "system", "proofread"})
        self.assertEqual(self.call("post", "research/find_melody", {"query": "D5"}, tok)[0], 400)
        st, out = self.call("post", "research/find_melody", {"query": "D5 C5 Bk4", "compact": True}, tok)  # the site's form
        self.assertEqual((st, len(out["places"][0]), out["places"][0][2]), (200, 3, 1), out)
        self.assertIn(out["places"][0][1], {"10", "12", "20"})
        # a note without its octave or accidental matches any; * any note or step
        self.assertEqual(self.call("post", "research/find_melody", {"query": "D C B"}, tok)[1]["matches"], 3)
        self.assertEqual(self.call("post", "research/find_melody", {"query": "D5 * Bk4"}, tok)[1]["matches"], 3)
        self.assertEqual(self.call("post", "research/find_melody", {"query": "D5 C5 Bb4"}, tok)[1]["matches"], 0)
        self.assertEqual(self.call("post", "research/find_melody", {"query": "-4 * -3"}, tok)[1]["matches"], 3)
        self.assertEqual(self.call("post", "research/find_melody", {"query": "d * d"}, tok)[1]["matches"], 6)

    def test_sign_rhythm_and_text_search_give_places(self):
        tok = self.research_token()["token"]
        st, out = self.call("post", "research/find_signs", {"query": "riz tekiyeh"}, tok)
        self.assertEqual((st, out["matches"]), (200, 0), out)  # the riz is on D5, the tekiyeh two notes later
        st, out = self.call("post", "research/find_signs", {"query": "riz * tekiyeh", "group_by": ["book"]}, tok)
        self.assertEqual((st, out["matches"], out["places"][0]["book"]), (200, 1, "Talai 1995"), out)
        Piece(owner=self.boss, rt=self.HEAD.format(book="Talai 1995", g="Shahnaz", page="30") + "D5/4 [tekiyeh, riz] C5/4 Bk4/2 ||\n").save(by=self.boss)
        st, out = self.call("post", "research/find_signs", {"query": "tekiyeh+riz"}, tok)  # both on one note
        self.assertEqual((st, out["matches"], out["places"][0]["gusheh"]), (200, 1, "Shahnaz"), out)
        st, out = self.call("post", "research/find_signs", {"query": "rast|tekiyeh"}, tok)
        self.assertEqual(out["matches"], 6)
        self.assertEqual(self.call("post", "research/find_signs", {"query": "nosuchsign"}, tok)[0], 400)
        st, out = self.call("post", "research/find_rhythm", {"query": "4 4 4 2"}, tok)
        self.assertEqual((st, out["matches"]), (200, 2), out)
        st, out = self.call("post", "research/find_rhythm", {"query": "8 8 4"}, tok)
        self.assertEqual(out["matches"], 1)
        Piece(owner=self.boss, rt=self.HEAD.format(book="Massoudieh 1985", g="Gabri", page="69")
              + 'G4/8 "na-" A4/8 "zar" Bk4/4 "kard" [poem "نه از حیرت"] C5/2 ||\n').save(by=self.boss)
        st, out = self.call("post", "research/find_text", {"query": "nazar"}, tok)
        self.assertEqual((st, out["matches"], out["places"][0]["in"]), (200, 1, "sung"), out)
        st, out = self.call("post", "research/find_text", {"query": "حيرت"}, tok)  # Arabic ي finds Persian ی
        self.assertEqual((out["matches"], out["places"][0]["in"]), (1, "poem"), out)
        self.assertNotIn("zar", json.dumps(out))
        st, out = self.call("post", "research/find_text", {"query": "نظر"}, tok)  # Persian finds the Latin syllables
        self.assertEqual((st, out["matches"], out["places"][0].get("close")), (200, 1, True), out)
        st, out = self.call("post", "research/poem_lines", {"query": "heyrat"}, tok)  # and Latin the Persian line
        self.assertEqual((out["found"][0]["text"], out["found"][0]["close"]), ("نه از حیرت", True), out)
        st, out = self.call("post", "research/find_text", {"query": "kard + nazar"}, tok)  # both, in any order, on one line
        self.assertEqual((st, out["matches"]), (200, 1), out)
        self.assertEqual(self.call("post", "research/find_text", {"query": "kard + delam"}, tok)[1]["matches"], 0)
        st, out = self.call("post", "research/poem_lines", {"query": "naz"}, tok)
        self.assertEqual((st, out["found"][0]["text"], out["found"][0]["in"]), (200, "nazar kard", ["sung"]), out)
        st, out = self.call("post", "research/poem_lines", {"query": "حيرت"})  # the site asks without a sign-in
        self.assertEqual((st, out["found"][0]["text"], out["found"][0]["gushehs"][0]["gusheh"]), (200, "نه از حیرت", "Gabri"), out)

    def test_the_site_counts_without_a_sign_in(self):
        st, out = self.call("post", "research/query", {"group_by": ["book"], "metrics": ["pieces"]})
        self.assertEqual(st, 200, out)
        st, out = self.call("post", "research/find_signs", {"query": "riz"})
        self.assertEqual(st, 200, out)
        self.assertEqual(self.call("post", "research/find_melody", {"query": "D5 C5 Bk4"})[0], 200)
        self.assertEqual(self.call("post", "research/compare", {"gusheh": "daramad"})[0], 401)
        st, out = self.call("post", "research/batch", {"calls": [{"tool": "query", "args": {}}, {"tool": "compare", "args": {"gusheh": "x"}}]})
        self.assertEqual((out["results"][0].get("answer") is not None, out["results"][1]["status"]), (True, 401), out)

    def test_motifs_need_two_pieces(self):
        tok = self.research_token()["token"]
        st, out = self.call("post", "research/motifs", {"length": 2, "min_pieces": 1}, tok)
        self.assertEqual(out["min_pieces"], 2)
        self.assertIn("-4 -3", {m["motif"] for m in out["motifs"]})
        self.assertTrue(all(m["pieces"] >= 2 for m in out["motifs"]))

    def test_more_primitives(self):
        tok = self.research_token()["token"]
        ask = lambda tool, args: self.call("post", f"research/{tool}", args, tok)
        st, out = ask("endings", {"group_by": "book", "length": 2})
        self.assertEqual(st, 200, out)
        rows = {g["book"]: g for g in out["groups"]}
        self.assertEqual(rows["Talai 1995"]["ending_notes"], {"G4": 2})
        self.assertIn("-3 -4", [c["figure"] for c in rows["Talai 1995"]["closing_figures"]])
        st, out = ask("pitch_set", {"filters": {"book": "During"}})
        self.assertIn("Bk", out["groups"][0]["microtonal"])
        st, out = ask("contrast", {"a": {"book": "Talai", "gusheh": "Daramad"}, "b": {"book": "During"}, "what": "signs"})
        self.assertEqual(st, 200, out)
        self.assertIn("riz", [r["item"] for r in out["more_in_a"]])
        self.assertIn("rast", [r["item"] for r in out["more_in_b"]])
        st, out = ask("contrast", {"a": {"book": "Talai 1995"}, "b": {"exclude_books": ["Talai 1995"]}, "what": "signs"})
        self.assertEqual((out["a"]["pieces"], out["b"]["pieces"]), (2, 1))
        st, out = ask("similarity", {"group_by": "piece", "feature": "intervals"})
        self.assertEqual(len(out["table"]), 3)
        self.assertEqual(out["table"][0][0], 1.0)
        st, out = ask("rhythm_profile", {"filters": {"book": "During"}})
        self.assertEqual(out["groups"][0]["values"], {"quarter": 0.8, "half": 0.2})
        st, out = ask("sign_context", {"sign": "tekiyeh"})
        g = out["groups"][0]
        self.assertEqual((g["written"], g["approached_by"], g["on_pitch"]), (1, {"down three-quarter tone": 1.0}, {"+7": 1.0}))
        st, out = ask("sign_pairs", {"filters": {"book": "During"}})
        self.assertEqual(out["groups"][0]["next_note"], {})
        st, out = ask("dastgah_path", {"mode": "shur", "books": ["Talai 1995"]})
        self.assertEqual([g["gusheh"] for g in out["books"][0]["gushehs"]], ["Daramad", "Kereshmeh"])
        st, out = ask("gusheh_order", {"mode": "shur"})
        self.assertEqual(out["orders"]["Talai 1995"], ["Daramad", "Kereshmeh"])

    def test_lego(self):
        tok = self.research_token()["token"]
        ask = lambda tool, args: self.call("post", f"research/{tool}", args, tok)
        st, out = ask("note_table", {"by": "sign", "notes": {"signed": "yes"}})
        self.assertEqual(st, 200, out)
        self.assertEqual({v["value"]: v["notes"] for v in out["groups"][0]["values"]},
                         {"rast": 4, "riz": 1, "tekiyeh": 1, "staccato": 1})
        st, out = ask("note_table", {"by": ["sign", "contour_in"], "notes": {"signed": "yes"}})
        g = out["groups"][0]
        self.assertEqual((g["rows"], g["counts"][g["rows"].index("rast")][g["cols"].index("down")]), (["rast", "other"], 4))
        st, out = ask("query", {"group_by": "book", "metrics": ["matching_notes", "matching_share", "leap_share"],
                                "notes": {"sign": "rast"}, "sort": "book"})
        self.assertEqual(st, 200, out)
        self.assertEqual([r["matching_notes"] for r in out["rows"]], [2, 2])
        st, out = ask("pivot", {"rows": "gusheh", "cols": "book", "metric": "pieces"})
        self.assertEqual((out["header"], out["table"]), (["During 1995", "Talai 1995"],
                         [{"row": "Daramad", "cells": [1, 1]}, {"row": "Kereshmeh", "cells": [None, 1]}]))
        st, out = ask("correlate", {"x": "notes", "y": "sign_rate:rast"})
        self.assertEqual((st, out["n"]), (200, 3), out)
        self.assertEqual(ask("difference", {"a": {"book": "Talai"}, "b": {"book": "During"}, "metric": "notes"})[0], 400)
        st, out = ask("difference", {"a": {"book": "Talai"}, "b": {}, "metric": "sign_rate:rast"})
        self.assertEqual((out["side_a"]["mean"], out["shared_pieces"]), (20.0, 2), out)
        self.assertIn("p", out)
        st, out = ask("transitions", {"pitch": "degree"})
        first = {n["from"]: n for n in out["groups"][0]["notes"]}
        self.assertEqual(first["+14"]["to"], {"+10": 1.0})
        st, out = ask("name_variants", {"field": "gusheh", "name": "Darmad"})
        self.assertEqual(out["closest"][0]["value"], "Daramad")
        st, out = ask("find_melody", {"query": "D5 C5 Bk4", "group_by": ["book"]})
        self.assertEqual({r["book"]: r["matches"] for r in out["by_group"]}, {"During 1995": 1, "Talai 1995": 2})
        st, out = ask("batch", {"calls": [{"tool": "values", "args": {"field": "measured"}}, {"tool": "nope"}]})
        self.assertEqual(st, 200, out)
        self.assertEqual(out["results"][0]["answer"]["values"][0]["value"], "free")
        self.assertIn("error", out["results"][1])
        from .research import gusheh_key
        self.assertEqual({gusheh_key(n) for n in ("Mokhalef", "Moxālef", "مخالف", "Mokhâlef / 9. مخالف")}, {"mkhlf"})
        self.assertEqual({gusheh_key(n) for n in ("Kereshmeh", "Kereshme", "کرشمه")}, {"krshm"})
        st, out = ask("query", {"group_by": ["gusheh_merged"], "metrics": ["books"], "filters": {"gusheh_like": "Darāmad"}})
        self.assertEqual((out["rows"], out["scope"]["matched"]["gusheh_like"]), ([{"gusheh_merged": "Daramad", "books": 2}], ["Daramad"]))
        self.assertEqual(ask("note_table", {"by": "colour"})[0], 400)
        self.assertEqual(ask("note_table", {"by": "pitch", "notes": {"colour": "red"}})[0], 400)

    def test_corpus_light_list(self):
        Piece(owner=self.boss, rt=self.HEAD.format(book="Talai 1995", g="Naghmeh", page="14") + "heading: ۳. نغمه\n" + self.DURING).save(by=self.boss)
        st, full = self.call("get", "corpus")
        st, light = self.call("get", "corpus?light=1")
        self.assertEqual(st, 200)
        self.assertEqual(len(full["pieces"]), len(light["pieces"]))
        self.assertTrue(all("notes" not in p and "rt" not in p for p in light["pieces"]))
        self.assertTrue(any("notes" in p for p in full["pieces"]))
        r = self.client.get("/api/corpus", HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(r.get("Content-Encoding"), "gzip")
        tag = self.client.get("/api/corpus?light=1")["ETag"]
        self.assertEqual(self.client.get("/api/corpus?light=1", HTTP_IF_NONE_MATCH=tag).status_code, 304)
        Piece(owner=self.boss, rt=self.HEAD.format(book="Talai 1995", g="Zabol", page="15") + self.DURING).save(by=self.boss)
        self.assertEqual(self.client.get("/api/corpus?light=1", HTTP_IF_NONE_MATCH=tag).status_code, 200)  # saved since
        one = full["pieces"][0]["id"]
        st, sub = self.call("get", f"corpus?ids={one}")
        self.assertEqual([p["id"] for p in sub["pieces"]], [one])

    def test_research_token_opens_research_only(self):
        tok = self.research_token()["token"]
        self.assertEqual(self.call("get", "pieces", token=tok)[0], 403)
        self.assertEqual(self.call("get", "corpus", token=tok)[0], 403)
        self.assertEqual(self.call("post", "research/tokens", {"name": "more"}, tok)[0], 403)

    def test_limits_a_minute_and_revoking(self):
        t = self.research_token(per_minute=2, per_day=100000)
        self.assertEqual((t["per_minute"], t["per_day"]), (2, 500))  # not above the server's
        codes = [self.call("post", "research/values", {"field": "book"}, t["token"])[0] for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])
        st, out = self.call("post", "auth/login", {"email": "m@r.org", "password": "tar-and-setar-1922"})
        st, lst = self.call("get", "research/tokens", token=out["token"])
        self.assertEqual(lst["tokens"][0]["used_today"], 2)
        self.assertEqual(self.call("delete", f"research/tokens/{t['id']}", token=out["token"])[0], 200)
        self.assertEqual(self.call("get", "research", token=t["token"])[0], 401)


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
                   GOOGLE_CLIENT_ID="client-123.apps.googleusercontent.com", PASSWORD_SIGNUP=False)
class GoogleSignIn(TestCase):
    def setUp(self):
        cache.clear()

    def call(self, method, url, data=None, token=None):
        kw = {"content_type": "application/json"}
        if token:
            kw["HTTP_AUTHORIZATION"] = "Bearer " + token
        r = getattr(self.client, method)("/api/" + url, json.dumps(data) if data is not None else None, **kw)
        return r.status_code, r.json()

    def google(self, sub="g-1", email="Ana@Gmail.com", name="Ana"):
        from unittest import mock
        return mock.patch("pieces.google_auth.google_identity", return_value={"sub": sub, "email": email.lower(), "name": name})

    def test_config_and_no_password_signup(self):
        st, cfg = self.call("get", "auth/config")
        self.assertEqual(cfg, {"google_client_id": "client-123.apps.googleusercontent.com", "password_signup": False})
        st, out = self.call("post", "auth/register", {"email": "x@y.org", "password": "tar-and-setar-1922"})
        self.assertEqual(st, 403)

    @override_settings(PASSWORD_SIGNUP=True)
    def test_google_opens_an_account_not_activated(self):
        st, out = self.call("post", "auth/register", {"email": "ana@gmail.com", "password": "tar-and-setar-1922", "name": "Ana"})
        self.assertEqual(st, 200, out)
        with self.google():
            st, out = self.call("post", "auth/google", {"credential": "jwt"})
        self.assertEqual((st, out["user"]["has_password"]), (200, True))
        self.assertEqual(self.call("post", "auth/login", {"email": "ana@gmail.com", "password": "tar-and-setar-1922"})[0], 200)

    def test_a_new_account_through_google(self):
        with self.google():
            st, out = self.call("post", "auth/google", {"credential": "jwt"})
        self.assertEqual(st, 200, out)
        self.assertEqual((out["user"]["email"], out["user"]["name"], out["user"]["google"], out["user"]["has_password"]),
                         ("ana@gmail.com", "Ana", True, False))
        st, me = self.call("get", "me", token=out["token"])
        self.assertEqual(st, 200)
        with self.google(email="changed@gmail.com"):  # the same Google account later: the same person
            st, again = self.call("post", "auth/google", {"credential": "jwt"})
        self.assertEqual(again["user"]["email"], "ana@gmail.com")
        self.assertEqual(User.objects.count(), 1)

    def test_an_account_with_a_password_is_linked(self):
        u = User.objects.create_user("old@test.org", "old@test.org", "tar-and-setar-1922")
        with self.google(sub="g-9", email="old@test.org", name="Old"):
            st, out = self.call("post", "auth/google", {"credential": "jwt"})
        self.assertEqual((st, out["user"]["google"], out["user"]["has_password"]), (200, True, True))
        self.assertEqual(Profile.objects.get(user=u).google_sub, "g-9")
        st, out = self.call("post", "auth/login", {"email": "old@test.org", "password": "tar-and-setar-1922"})
        self.assertEqual(st, 200)

    def test_tokens_google_does_not_vouch_for(self):
        import io
        from unittest import mock
        from .google_auth import GoogleError, google_identity

        def reply(info):
            return mock.patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(info).encode()))
        good = {"aud": "client-123.apps.googleusercontent.com", "iss": "https://accounts.google.com", "sub": "1",
                "email": "a@b.org", "email_verified": "true", "exp": "9999999999", "name": "A"}
        with reply(good):
            self.assertEqual(google_identity("t")["email"], "a@b.org")
        for bad in ({"aud": "someone-else"}, {"iss": "evil.example"}, {"email_verified": "false"}, {"exp": "1"}):
            with reply(dict(good, **bad)), self.assertRaises(GoogleError):
                google_identity("t")
        st, out = self.call("post", "auth/google", {"credential": ""})
        self.assertEqual(st, 401)

    def test_a_signed_in_person_connects_google(self):
        u = User.objects.create_user("me@test.org", "me@test.org", "tar-and-setar-1922")
        st, out = self.call("post", "auth/login", {"email": "me@test.org", "password": "tar-and-setar-1922"})
        tok = out["token"]
        with self.google(sub="g-7", email="me.other@gmail.com"):
            st, out = self.call("post", "auth/google/link", {"credential": "jwt"}, tok)
        self.assertEqual((st, out["user"]["google"], out["user"]["email"]), (200, True, "me@test.org"))
        with self.google(sub="g-7", email="me.other@gmail.com"):  # signing in with that Google account: the same person
            st, out = self.call("post", "auth/google", {"credential": "jwt"})
        self.assertEqual(out["user"]["email"], "me@test.org")
        User.objects.create_user("b@test.org", "b@test.org", "tar-and-setar-1922")
        st, out = self.call("post", "auth/login", {"email": "b@test.org", "password": "tar-and-setar-1922"})
        with self.google(sub="g-7"):
            st, _ = self.call("post", "auth/google/link", {"credential": "jwt"}, out["token"])
        self.assertEqual(st, 409)
        self.assertEqual(self.call("post", "auth/google/link", {"credential": "jwt"})[0], 401)



@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class BookPages(TestCase):
    """A book's scanned pages: an editor of its pieces sees them and sets where each piece stands on them; the
    corpus gives each piece the part of each page it takes."""
    PW = "tar-and-setar-1922"
    RT = "book: During 1995\ndastgah: Shur\ngusheh: {g}\nnumber: {n}\npage: 86\n\nG4/4 A4\n"

    def call(self, method, url, data=None, token=None):
        kw = {"content_type": "application/json"}
        if token:
            kw["HTTP_AUTHORIZATION"] = "Bearer " + token
        r = getattr(self.client, method)("/api/" + url, json.dumps(data) if data is not None else None, **kw)
        return r.status_code, r.json()

    def setUp(self):
        from .images import keep
        from .models import BookPage
        cache.clear()
        self.boss = make_account(self.client, "boss@test.org", self.PW)
        User.objects.filter(email="boss@test.org").update(is_superuser=True)
        self.ed = make_account(self.client, "ed@test.org", self.PW)
        self.other_ed = make_account(self.client, "ed2@test.org", self.PW)
        Profile.objects.filter(user__email__in=["ed@test.org", "ed2@test.org"]).update(role=Profile.EDITOR)
        self.p1 = self.call("post", "pieces", {"title": "One", "rt": self.RT.format(g="Daramad 1", n=1)}, self.boss)[1]["id"]
        self.p2 = self.call("post", "pieces", {"title": "Two", "rt": self.RT.format(g="Daramad 2", n=2)}, self.boss)[1]["id"]
        self.call("patch", f"pieces/{self.p1}", {"editors": ["ed@test.org"]}, self.boss)
        book = Book.objects.get(name="During 1995")
        jpg = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffc0000b080064003201011100ffd9")  # 50 x 100
        for n in (1, 2):
            BookPage.objects.create(book=book, n=n, label=str(84 + n), image=keep(jpg + bytes([n])), width=50, height=100,
                                    staves=[[10, 20], [40, 50], [70, 80]])
        self.key = book.key

    def test_who_sees_a_books_pages(self):
        self.assertEqual(self.call("get", f"books/{self.key}/pages")[0], 401)
        self.assertEqual(self.call("get", f"books/{self.key}/pages", token=self.other_ed)[0], 403)  # no piece of it
        st, out = self.call("get", f"books/{self.key}/pages", token=self.ed)
        self.assertEqual((st, [x["n"] for x in out["pages"]], out["pages"][0]["staves"][1]), (200, [1, 2], [40, 50]))
        self.assertIn("?k=", out["pages"][0]["image"])
        self.assertEqual({x["id"]: x["editable"] for x in out["pieces"]}, {self.p1: True, self.p2: False})
        self.assertEqual(self.call("get", "books/During 1995/pages", token=self.boss)[0], 200)  # by name too

    def test_set_spans(self):
        url = f"books/{self.key}/span"
        st, out = self.call("post", url, {"piece": self.p1, "first": [1, 2], "last": [2, 1]}, self.ed)
        self.assertEqual((st, out["span"]), (200, {"first": [1, 2], "last": [2, 1]}))
        self.assertEqual(self.call("post", url, {"piece": self.p2, "first": [1, 1], "last": [1, 1]}, self.ed)[0], 403)  # not theirs
        # two pieces may share a system
        st, out = self.call("post", url, {"piece": self.p2, "first": [2, 1], "last": [2, 3]}, self.boss)
        self.assertEqual(st, 200, out)
        for bad in ({"first": [1, 4], "last": [2, 1]}, {"first": [3, 1], "last": [3, 1]}, {"first": [2, 1], "last": [1, 3]},
                    {"first": [1, "2"], "last": [2, 1]}, {"first": [1, 1]}):
            self.assertEqual(self.call("post", url, dict(bad, piece=self.p1), self.ed)[0], 400, bad)
        # the corpus: each page's band, from half way above the first system to half way below the last
        span = {x["id"]: x.get("span") for x in self.call("get", "corpus", token=self.ed)[1]["pieces"]}[self.p1]
        self.assertEqual([(x["n"], x["band"]) for x in span["pages"]], [(1, [30, 100]), (2, [0, 30])])
        # a staff's third number cuts the gap above it there instead (a gusheh title printed in the gap goes below)
        from .models import BookPage
        BookPage.objects.filter(n=1).update(staves=[[10, 20], [40, 50, 24], [70, 80]])
        pg = BookPage.objects.get(n=1)
        self.assertEqual((pg.band(2, 2), pg.band(1, 1), pg.band(3, 3)), ([24, 60], [0, 24], [60, 100]))
        self.assertIn("?k=", span["pages"][0]["image"])
        # none: cleared
        st, out = self.call("post", url, {"piece": self.p1, "first": None, "last": None}, self.ed)
        self.assertEqual((st, out["span"]), (200, None))

    def test_crop_history_review_and_cut(self):
        from .models import PieceVersion
        span, cut = f"books/{self.key}/span", f"books/{self.key}/cut"
        self.call("patch", f"pieces/{self.p2}", {"editors": ["ed@test.org"]}, self.boss)
        # an editor's crop: a version of its own, waiting; a superuser's: approved as made
        self.assertEqual(self.call("post", span, {"piece": self.p1, "first": [1, 1], "last": [1, 2]}, self.ed)[0], 200)
        self.call("post", span, {"piece": self.p2, "first": [1, 2], "last": [2, 3]}, self.boss)
        v1 = PieceVersion.objects.filter(piece_id=self.p1).order_by("-n").first()
        self.assertEqual((v1.crop, v1.span, v1.saved_by.email), ("pending", {"first": [1, 1], "last": [1, 2]}, "ed@test.org"))
        self.assertIn("crop none → p. 85 system 1 – p. 85 system 2", v1.note)
        self.assertEqual(PieceVersion.objects.filter(piece_id=self.p2).order_by("-n").first().crop, "approved")
        # the system they share, cut at x: the first piece's part is on its left, the next's on its right
        st, out = self.call("post", cut, {"before": self.p1, "after": self.p2, "x": 30}, self.ed)
        self.assertEqual(st, 200, out)
        sp = {x["id"]: x["span"] for x in out["pieces"]}
        self.assertEqual((sp[self.p1]["last"], sp[self.p2]["first"]), ([1, 2, 30], [1, 2, 30]))
        for bad in ({"x": 0}, {"x": 50}, {"x": "3"}, {"before": self.p2, "after": self.p1, "x": 20}):
            self.assertEqual(self.call("post", cut, dict({"before": self.p1, "after": self.p2}, **bad), self.ed)[0], 400, bad)
        pages = {x["id"]: x["span"]["pages"] for x in self.call("get", "corpus", token=self.boss)[1]["pieces"] if x["id"] in (self.p1, self.p2)}
        self.assertEqual(pages[self.p1][0]["hide"], [[30, 30, 50, 60]])  # system 2: half way to the staves above and below
        self.assertEqual(pages[self.p2][0]["hide"], [[0, 30, 30, 60]])
        # the piece itself: its systems on each page, and page links that open for it (keyed: not public)
        sp = self.call("get", f"pieces/{self.p2}", token=self.boss)[1]["span"]
        self.assertEqual([(x["n"], x["systems"]) for x in sp["pages"]], [(1, [[2, 40, 50], [3, 70, 80]]), (2, [[1, 10, 20], [2, 40, 50], [3, 70, 80]])])
        self.assertIn("?k=", sp["pages"][0]["image"])
        # moving the end elsewhere drops the cut; keeping it there keeps it
        self.call("post", span, {"piece": self.p2, "first": [1, 2, 30], "last": [2, 2]}, self.ed)
        self.assertEqual(Piece.objects.get(id=self.p2).span_value(), {"first": [1, 2, 30], "last": [2, 2]})
        # the book's changes: waiting ones, for a superuser to approve or reject
        st, ch = self.call("get", f"books/{self.key}/changes", token=self.ed)
        self.assertEqual((st, ch["may_review"], len(ch["waiting"])), (200, False, 4))
        last = ch["waiting"][-1]
        self.assertEqual((last["piece"], last["before"], last["after"]), (self.p2, {"first": [1, 2, 30], "last": [2, 3]}, {"first": [1, 2, 30], "last": [2, 2]}))
        self.assertEqual(self.call("post", f"books/{self.key}/review", {"versions": [last["version"]], "do": "reject"}, self.ed)[0], 403)
        st, out = self.call("post", f"books/{self.key}/review", {"versions": [last["version"]], "do": "reject"}, self.boss)
        self.assertEqual((st, Piece.objects.get(id=self.p2).span_value()), (200, {"first": [1, 2, 30], "last": [2, 3]}))
        self.assertEqual((len(out["waiting"]), out["done"][0]["crop"]), (3, "rejected"))
        # an earlier change of a piece changed since: decided after the later one
        first = [c for c in out["waiting"] if c["piece"] == self.p1][0]
        self.assertEqual(self.call("post", f"books/{self.key}/review", {"versions": [first["version"]], "do": "reject"}, self.boss)[0], 409)
        st, out = self.call("post", f"books/{self.key}/review", {"versions": [c["version"] for c in out["waiting"]], "do": "approve"}, self.boss)
        self.assertEqual((st, out["waiting"]), (200, []))
        # going back to a version takes its crop too
        n = PieceVersion.objects.filter(piece_id=self.p1, span={"first": [1, 1], "last": [1, 2]}).first().n
        self.call("post", f"pieces/{self.p1}/versions/{n}/restore", {}, self.boss)
        self.assertEqual(Piece.objects.get(id=self.p1).span_value(), {"first": [1, 1], "last": [1, 2]})
        vs = self.call("get", f"pieces/{self.p1}/versions", token=self.boss)[1]["versions"]
        self.assertEqual((vs[0]["current"], vs[0]["span"], vs[1]["current"]), (True, {"first": [1, 1], "last": [1, 2]}, False))

    def test_page_images_open_with_a_public_piece(self):
        from .models import BookPage
        name = BookPage.objects.get(n=2).image
        self.assertEqual(self.client.get(f"/api/images/{name}").status_code, 404)
        self.call("post", f"books/{self.key}/span", {"piece": self.p2, "first": [2, 1], "last": [2, 3]}, self.boss)
        Piece.objects.filter(id=self.p2).update(status=Piece.PUBLIC)
        self.assertEqual(self.client.get(f"/api/images/{name}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/images/{BookPage.objects.get(n=1).image}").status_code, 404)
        span = {x["id"]: x.get("span") for x in self.call("get", "corpus")[1]["pieces"]}[self.p2]
        self.assertEqual((span["pages"][0]["band"], "?k=" in span["pages"][0]["image"]), ([0, 100], False))

    def test_import_book_pages(self):
        import tempfile
        from pathlib import Path
        from django.core.management import call_command
        from .models import BookPage
        jpg = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffc0000b080064003201011100ffd9")
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "a.jpg").write_bytes(jpg + b"a")
            (Path(t) / "b.jpg").write_bytes(jpg + b"b")
            # the pieces' printed page is 86: scan 90 is page 86
            (Path(t) / "manifest.json").write_text(json.dumps({"book": "During 1995", "pages": [
                {"n": 90, "file": "a.jpg", "staves": [[10, 20], [40, 50]]}, {"n": 91, "file": "b.jpg", "staves": []}], "spans": [
                {"mode": "Shur", "number": "1", "gusheh": "Daramad 1", "first": [90, 1], "last": [90, 2]},
                {"mode": "Shur", "number": "9", "gusheh": "Daramad 2", "first": [90, 2], "last": [91, 1]},
                {"mode": "Shur", "number": "7", "gusheh": "Nowhere", "first": [91, 1], "last": [91, 1]}]}))
            call_command("import_book_pages", t)
            self.assertEqual([(x.n, x.label, x.width, x.height) for x in BookPage.objects.filter(n__gte=90)], [(90, "", 50, 100), (91, "", 50, 100)])
            p1, p2 = Piece.objects.get(id=self.p1), Piece.objects.get(id=self.p2)
            self.assertEqual((p1.span_first_page, p1.span_first_sys, p2.span_first_sys, p2.span_last_page), (90, 1, 2, 91))
            # an editor's change is kept when loaded again
            Piece.objects.filter(id=self.p1).update(span_first_sys=2)
            call_command("import_book_pages", t)
            self.assertEqual(Piece.objects.get(id=self.p1).span_first_sys, 2)

    def test_import_prefers_numbers_and_skips_bad_spans(self):
        import tempfile
        from pathlib import Path
        from django.core.management import call_command
        jpg = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffc0000b080064003201011100ffd9")
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "a.jpg").write_bytes(jpg + b"x")
            (Path(t) / "manifest.json").write_text(json.dumps({"book": "During 1995", "pages": [
                {"n": 5, "file": "a.jpg", "staves": [[10, 20], [40, 50], [70, 80]]}], "spans": [
                {"mode": "Shur", "number": "101", "gusheh": "Daramad 1", "first": [5, 3], "last": [5, 3]},   # a list page, by name
                {"mode": "Shur", "number": "1", "gusheh": "Daramad 1", "first": [5, 1], "last": [5, 1]},
                {"mode": "Shur", "number": "1", "gusheh": "Daramad 1", "first": [5, 2], "last": [5, 2]},     # cut in two
                {"mode": "Shur", "number": "2", "gusheh": "Daramad 2", "first": [5, 3], "last": [5, 2]}]}))  # ends before it starts
            call_command("import_book_pages", t)
            p1, p2 = Piece.objects.get(id=self.p1), Piece.objects.get(id=self.p2)
            self.assertEqual((p1.span_first_sys, p1.span_last_sys, p2.span_first_page), (1, 2, None))

    def test_split_a_piece_at_a_system(self):
        url = f"books/{self.key}/split"
        rt = ("book: During 1995\ndastgah: Shur\ngusheh: Daramad 1\nnumber: 1\npage: 85\nheading: درآمد\nclef: G\nkey: Bk4\n\n"
              "G4/4 A4\nB4/4 C5\npage: 86\nkey: Bk4 Ek5\n% the second page\nD5/4 E5\nF5/2\n")
        self.call("patch", f"pieces/{self.p1}", {"rt": rt}, self.boss)
        Piece.objects.filter(id=self.p1).update(transcription=rt)
        self.call("post", f"books/{self.key}/span", {"piece": self.p1, "first": [1, 2], "last": [2, 2]}, self.boss)
        self.assertEqual(self.call("post", url, {"piece": self.p1, "at": [1, 2], "gusheh": "X"}, self.ed)[0], 400)  # its first
        self.assertEqual(self.call("post", url, {"piece": self.p1, "at": [2, 1]}, self.ed)[0], 400)  # no name
        self.assertEqual(self.call("post", url, {"piece": self.p2, "at": [2, 1], "gusheh": "X"}, self.ed)[0], 403)
        st, out = self.call("post", url, {"piece": self.p1, "at": [2, 1], "gusheh": "Kereshmeh", "number": "1a"}, self.ed)
        self.assertEqual(st, 200, out)
        a, b = Piece.objects.get(id=self.p1), Piece.objects.get(id=out["made"])
        self.assertEqual(a.rt.split("\n\n")[1], "G4/4 A4\nB4/4 C5\n")
        self.assertEqual((a.span_last_page, a.span_last_sys), (1, 3))
        self.assertEqual(b.rt, "book: During 1995\ndastgah: Shur\ngusheh: Kereshmeh\nnumber: 1a\npage: 86\nclef: G\nkey: Bk4 Ek5\n\n"
                               "% the second page\nD5/4 E5\nF5/2\n")
        self.assertEqual((b.span_first_page, b.span_first_sys, b.span_last_page, b.span_last_sys, b.gusheh.name, b.owner_id),
                         (2, 1, 2, 2, "Kereshmeh", a.owner_id))
        self.assertEqual(b.transcription, b.rt)
        self.assertEqual(list(b.editors.values_list("email", flat=True)), ["ed@test.org"])
        self.assertIn(b.id, [x["id"] for x in out["pieces"]])
        # music lines and systems apart: not cut
        self.call("post", f"books/{self.key}/span", {"piece": self.p1, "first": [1, 1], "last": [1, 3]}, self.boss)
        self.assertEqual(self.call("post", url, {"piece": self.p1, "at": [1, 2], "gusheh": "Y"}, self.ed)[0], 400)
        # joined back: one piece, the second's page turn and key in its music, the second gone
        self.call("post", f"books/{self.key}/span", {"piece": self.p1, "first": [1, 2], "last": [1, 3]}, self.boss)
        self.assertEqual(self.call("post", f"books/{self.key}/join", {"piece": b.id, "with": self.p1}, self.ed)[0], 400)  # before it
        st, out = self.call("post", f"books/{self.key}/join", {"piece": self.p1, "with": b.id}, self.ed)
        self.assertEqual(st, 200, out)
        a = Piece.objects.get(id=self.p1)
        self.assertEqual(a.rt, rt.replace("% the second page\n", "").replace("key: Bk4 Ek5\n", "key: Bk4 Ek5\n% the second page\n")
                         .replace("D5/4 E5", 'D5/4 ["Kereshmeh"] E5'))  # the joined piece's name, on its staff
        self.assertEqual((a.span_last_page, a.span_last_sys), (2, 2))
        self.assertFalse(Piece.objects.filter(id=b.id).exists())

    def test_a_join_across_a_clef_change(self):
        rt = ("book: During 1995\ndastgah: Shur\ngusheh: Daramad 1\nnumber: 1\npage: 85\nclef: G\nkey: Bk4\n\n"
              "G4/4 A4\nB4/4 C5\npage: 86\nD5/4 E5\nF5/2\n")
        self.call("patch", f"pieces/{self.p1}", {"rt": rt}, self.boss)
        self.call("post", f"books/{self.key}/span", {"piece": self.p1, "first": [1, 2], "last": [2, 2]}, self.boss)
        st, out = self.call("post", f"books/{self.key}/split", {"piece": self.p1, "at": [2, 1], "gusheh": "Kereshmeh"}, self.ed)
        self.assertEqual(st, 200, out)
        b = Piece.objects.get(id=out["made"])
        Piece.objects.filter(id=b.id).update(rt=b.rt.replace("clef: G", "clef: F"))
        st, out = self.call("post", f"books/{self.key}/join", {"piece": self.p1, "with": b.id}, self.ed)
        self.assertEqual(st, 200, out)
        a = Piece.objects.get(id=self.p1).rt
        self.assertIn('\n[clef: F] D5/4 ["Kereshmeh"] E5\n', a)  # drawn inside the music: no clef: line between systems
        self.assertEqual(a.count("clef:"), 2)

    def test_a_title_on_the_first_note(self):
        from .views import with_title
        self.assertEqual(with_title("({D5/16 C5/16} A5/2) r/8", "X"), '({D5/16 ["X"] C5/16} A5/2) r/8')
        self.assertEqual(with_title("free E5/2 [fermata] r/4", "X"), 'free E5/2 ["X", fermata] r/4')
        self.assertEqual(with_title("E4+F4/4 [f0] G4", "X"), 'E4+F4/4 ["X", f0] G4')
        self.assertEqual(with_title('D5/16 ["X", tempo 4=76] C5', "X"), 'D5/16 ["X", tempo 4=76] C5')
        self.assertEqual(with_title("r/4 G4/8", "X"), 'r/4 ["X"] G4/8')

    def test_add_a_piece_on_the_pages(self):
        url = f"books/{self.key}/add"
        self.call("post", f"books/{self.key}/span", {"piece": self.p1, "first": [1, 1], "last": [1, 2]}, self.boss)
        self.assertEqual(self.call("post", url, {"first": [1, 3], "last": [1, 3], "mode": "Shur"}, self.ed)[0], 400)
        self.assertEqual(self.call("post", url, {"first": [1, 3], "last": [1, 3], "mode": "Shur", "gusheh": "Z"}, self.other_ed)[0], 403)
        st, out = self.call("post", url, {"first": [1, 3], "last": [2, 1], "mode": "Shur", "gusheh": "Zirkesh-e Salmak", "number": "3"}, self.ed)
        self.assertEqual(st, 200, out)
        q = Piece.objects.get(id=out["made"])
        self.assertEqual(q.rt, "book: During 1995\ndastgah: Shur\ngusheh: Zirkesh-e Salmak\npage: 85\nnumber: 3\norder: 2\n\n")
        self.assertEqual((q.status, q.owner_id, q.span_first_sys, q.span_last_page, q.title),
                         (Piece.PRIVATE, Piece.objects.get(id=self.p1).owner_id, 3, 2, "During 1995, Zirkesh-e Salmak (no. 3)"))
        self.assertEqual(list(q.editors.values_list("email", flat=True)), ["ed@test.org"])
        self.assertEqual(len(q.align["page"]["images"]), 2)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
                   OAUTH_ISSUER="https://radif.example")
class OAuth(TestCase):
    """An app connects (claude.ai's connector): registers, the person approves on /authorize/, the code becomes
    tokens with PKCE, the access token opens the research API only, refreshes turn over, and disconnecting ends it."""
    def setUp(self):
        import base64, hashlib
        cache.clear()
        self.user = make_account(self.client, "o@example.com", "a long password 1", "O")
        self.verifier = "v" * 64
        self.challenge = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).rstrip(b"=").decode()
        self.redirect = "https://claude.ai/api/mcp/auth_callback"

    def post(self, url, data, token=None, form=False):
        kw = {"HTTP_AUTHORIZATION": "Bearer " + token} if token else {}
        if form:
            return self.client.post(url, data, **kw)
        return self.client.post(url, json.dumps(data), content_type="application/json", **kw)

    def register(self):
        r = self.post("/api/oauth/register", {"redirect_uris": [self.redirect], "client_name": "Claude"})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["client_id"]

    def code(self, cid, decision="allow", **kw):
        d = {"client_id": cid, "redirect_uri": self.redirect, "code_challenge": self.challenge,
             "code_challenge_method": "S256", "state": "xyz", "scope": "research", "decision": decision, **kw}
        r = self.post("/api/oauth/authorize", d, token=self.user)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def tokens(self, cid):
        from urllib.parse import parse_qs, urlsplit
        q = parse_qs(urlsplit(self.code(cid)["redirect"]).query)
        self.assertEqual(q["state"], ["xyz"]); self.assertEqual(q["iss"], ["https://radif.example"])
        r = self.post("/api/oauth/token", {"grant_type": "authorization_code", "code": q["code"][0], "client_id": cid,
                                           "redirect_uri": self.redirect, "code_verifier": self.verifier}, form=True)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json(), q["code"][0]

    def test_metadata(self):
        r = self.client.get("/.well-known/oauth-authorization-server")
        d = r.json()
        self.assertEqual(d["issuer"], "https://radif.example")
        self.assertEqual(d["authorization_endpoint"], "https://radif.example/authorize/")
        self.assertEqual(d["code_challenge_methods_supported"], ["S256"])

    def test_register_refuses_bad_addresses(self):
        r = self.post("/api/oauth/register", {"redirect_uris": ["http://evil.example/cb"]})
        self.assertEqual(r.status_code, 400)
        r = self.post("/api/oauth/register", {"redirect_uris": ["http://localhost:3333/cb"]})
        self.assertEqual(r.status_code, 201)

    def test_full_flow(self):
        cid = self.register()
        chk = self.code(cid, decision="check")
        self.assertEqual(chk["app"], "Claude"); self.assertFalse(chk["approved_before"])
        tok, code = self.tokens(cid)
        self.assertEqual(tok["token_type"], "Bearer"); self.assertEqual(tok["expires_in"], 3600)
        a = tok["access_token"]
        r = self.client.get("/api/research/whoami", HTTP_AUTHORIZATION="Bearer " + a)
        self.assertEqual(r.status_code, 200); self.assertEqual(r.json()["client"], cid)
        r = self.client.get("/api/research", HTTP_AUTHORIZATION="Bearer " + a)
        self.assertEqual(r.status_code, 200)
        r = self.client.get("/api/me", HTTP_AUTHORIZATION="Bearer " + a)  # never the editor's API
        self.assertEqual(r.status_code, 403)
        r = self.post("/api/oauth/authorize", {"client_id": cid, "redirect_uri": self.redirect}, token=a)  # cannot approve apps
        self.assertEqual(r.status_code, 403)
        self.assertTrue(self.code(cid, decision="check")["approved_before"])
        # the code a second time: refused, and the connection's tokens are cut off
        r = self.post("/api/oauth/token", {"grant_type": "authorization_code", "code": code, "client_id": cid,
                                           "redirect_uri": self.redirect, "code_verifier": self.verifier}, form=True)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.get("/api/research/whoami", HTTP_AUTHORIZATION="Bearer " + a).status_code, 401)

    def test_refresh_turns_over_and_disconnect(self):
        cid = self.register()
        tok, _ = self.tokens(cid)
        r = self.post("/api/oauth/token", {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": cid}, form=True)
        self.assertEqual(r.status_code, 200)
        new = r.json()
        r = self.post("/api/oauth/token", {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": cid}, form=True)
        self.assertEqual(r.status_code, 400)  # the old refresh token is spent
        r = self.client.get("/api/oauth/connections", HTTP_AUTHORIZATION="Bearer " + self.user)
        conns = r.json()["connections"]
        self.assertEqual([c["app"] for c in conns], ["Claude"])
        r = self.client.get("/api/research/tokens", HTTP_AUTHORIZATION="Bearer " + self.user)
        self.assertEqual(r.json()["tokens"], [])  # apps' tokens are not the person's own research tokens
        self.client.delete(f"/api/oauth/connections/{conns[0]['id']}", HTTP_AUTHORIZATION="Bearer " + self.user)
        self.assertEqual(self.client.get("/api/research/whoami", HTTP_AUTHORIZATION="Bearer " + new["access_token"]).status_code, 401)

    def test_wrong_verifier_and_expired_token(self):
        from datetime import timedelta
        from django.utils import timezone
        from urllib.parse import parse_qs, urlsplit
        from .models import ApiToken
        cid = self.register()
        q = parse_qs(urlsplit(self.code(cid)["redirect"]).query)
        r = self.post("/api/oauth/token", {"grant_type": "authorization_code", "code": q["code"][0], "client_id": cid,
                                           "redirect_uri": self.redirect, "code_verifier": "w" * 64}, form=True)
        self.assertEqual(r.json()["error"], "invalid_grant")
        tok, _ = self.tokens(cid)
        ApiToken.objects.filter(grant__isnull=False).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get("/api/research/whoami", HTTP_AUTHORIZATION="Bearer " + tok["access_token"]).status_code, 401)

    def test_deny_and_unregistered_address(self):
        cid = self.register()
        self.assertIn("error=access_denied", self.code(cid, decision="deny")["redirect"])
        r = self.post("/api/oauth/authorize", {"client_id": cid, "redirect_uri": "https://other.example/cb", "decision": "check"}, token=self.user)
        self.assertEqual(r.status_code, 400)

    def test_docs(self):
        r = self.client.get("/api/research/docs", HTTP_AUTHORIZATION="Bearer " + self.user)
        self.assertIn("taxonomy", r.json()["docs"])
        r = self.client.get("/api/research/docs/taxonomy", HTTP_AUTHORIZATION="Bearer " + self.user)
        self.assertIn("classDecls", r.json()["text"])
        r = self.client.get("/api/research/docs/guide/..%2Fsecrets", HTTP_AUTHORIZATION="Bearer " + self.user)
        self.assertEqual(r.status_code, 404)
