import json

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from .models import MAX_PIECES, Piece

User = get_user_model()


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
        st, out = self.call("post", "auth/register", {"email": email, "password": self.PW, "name": name})
        self.assertEqual(st, 200, out)
        return out["token"], None

    def test_register_and_sign_in(self):
        tok, _ = self.sign_in("a@test.org", "Ana")
        st, me = self.call("get", "me", token=tok)
        self.assertEqual((st, me["name"], me["superuser"]), (200, "Ana", False))
        self.assertEqual(len(mail.outbox), 0)  # no e-mail is sent
        st, out = self.call("post", "auth/register", {"email": "A@test.org", "password": self.PW})
        self.assertEqual(st, 409)
        st, out = self.call("post", "auth/login", {"email": "a@test.org", "password": "wrong-one-here"})
        self.assertEqual(st, 401)
        st, out = self.call("post", "auth/login", {"email": "A@Test.org", "password": self.PW})
        self.assertEqual(st, 200)
        self.assertEqual(self.call("get", "me")[0], 401)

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
        self.assertEqual((p.title, p.folder, p.status, p.align["format"]), ("Talai 1995", "Segah / Daramad 1", "public", "radif-alignment"))
        p.rt = "edited"; p.save()
        call_command("load_examples", str(d))  # an edited example is kept
        self.assertEqual(Piece.objects.get(example="talai-1995-segah-daramad").rt, "edited")
        self.assertEqual(self.client.get("/api/pieces").json()["pieces"], [])  # examples stay out of the shared list
