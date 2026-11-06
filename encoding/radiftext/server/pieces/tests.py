import json

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from .models import MAX_PIECES, MAX_VERSIONS, Book, Gusheh, Piece, PieceVersion, Recording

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

    def test_versions_are_capped_but_the_first_stays(self):
        a, _ = self.sign_in("a@test.org")
        _, p = self.call("post", "pieces", {"title": "Many", "rt": "v0"}, a)
        for i in range(1, MAX_VERSIONS + 5):
            self.call("patch", f"pieces/{p['id']}", {"rt": f"v{i}"}, a)
        ns = list(PieceVersion.objects.filter(piece_id=p["id"]).order_by("n").values_list("n", flat=True))
        self.assertEqual(len(ns), MAX_VERSIONS + 1)
        self.assertEqual(ns[0], 1)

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
        self.assertEqual((p.title, p.folder, p.status, p.align["format"]), ("Talai 1995", "Segah / Daramad 1", "public", "radif-alignment"))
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
        r = self.client.post("/api/auth/register", json.dumps({"email": "j@test.org", "password": self.PW}), content_type="application/json")
        self.tok = r.json()["token"]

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
        r = self.client.post("/api/auth/register", json.dumps({"email": "k@test.org", "password": self.PW}), content_type="application/json")
        self.assertEqual(self.client.get(f"/api/jobs/{jid}", HTTP_AUTHORIZATION="Bearer " + r.json()["token"]).status_code, 404)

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
