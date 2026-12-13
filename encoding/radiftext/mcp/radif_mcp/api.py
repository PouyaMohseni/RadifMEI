"""The radif server's API, as the agent's account: RADIF_TOKEN (the token a superuser gives the agent) and RADIF_API."""
import os

import httpx

API = os.environ.get("RADIF_API", "https://radif.music/api").rstrip("/")


class ApiError(Exception):
    pass


class Radif:
    def __init__(self, token: str | None = None, base: str = API):
        self.base = base
        self.token = token if token is not None else os.environ.get("RADIF_TOKEN", "")
        self.http = httpx.Client(timeout=60, follow_redirects=True)

    def _headers(self):
        if not self.token:
            raise ApiError("No RADIF_TOKEN: set the agent account's token in the MCP server's environment.")
        return {"Authorization": f"Bearer {self.token}"}

    def _call(self, method, path, json=None, params=None):
        r = self.http.request(method, f"{self.base}/{path.lstrip('/')}", headers=self._headers(), json=json, params=params)
        try:
            body = r.json()
        except ValueError:
            body = {"error": r.text[:300]}
        if r.status_code >= 400:
            raise ApiError(f"{r.status_code}: {body.get('error', body)}")
        return body

    def me(self):
        return self._call("GET", "me")

    def pieces(self, todo: bool = True):
        params = {"mine": 1}
        if todo:
            params["todo"] = 1
        return self._call("GET", "pieces", params=params).get("pieces", [])

    def piece(self, pid: str):
        return self._call("GET", f"pieces/{pid}")

    def versions(self, pid: str):
        return self._call("GET", f"pieces/{pid}/versions").get("versions", [])

    def version(self, pid: str, n: int):
        return self._call("GET", f"pieces/{pid}/versions/{n}")

    def corpus(self):
        return self._call("GET", "corpus").get("pieces", [])

    def save(self, pid: str, rt: str, base: int | None, note: str, proof_note: str | None = None, transcriber: str | None = None):
        body = {"rt": rt, "note": note}
        if base is not None:
            body["base"] = base
        if proof_note is not None:
            body["proof"] = {"note": proof_note}
        if transcriber:  # a first reading: kept as the transcription, by whom
            body.setdefault("proof", {}).update(transcriber=transcriber, transcription=rt)
        return self._call("PATCH", f"pieces/{pid}", json=body)

    def image(self, url: str) -> bytes:
        """A page image: its link carries the key the server gives the people who may see it."""
        if url.startswith("/"):
            url = self.base.rsplit("/api", 1)[0] + url
        r = self.http.get(url, headers=self._headers())
        if r.status_code >= 400:
            raise ApiError(f"image {r.status_code}: {url}")
        return r.content


def page_urls(piece: dict) -> list[str]:
    """The piece's scanned page images, in order."""
    page = (piece.get("align") or {}).get("page") or {}
    urls = page.get("images") or ([page["image"]] if page.get("image") else [])
    return [u for u in urls if u]
