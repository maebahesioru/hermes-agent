#!/usr/bin/env python3
"""Local relay between the Hermes browser extension and the MCP server.

Binds 127.0.0.1 only. Every request must carry the shared token in the
``X-Relay-Token`` header (set via env BROWSER_RELAY_TOKEN; if unset, a
random token is generated and written to the token file next to this
script, mode 0600).

Protocol:
  Extension -> POST /ext/register {tabs:[{id,title,url}]}   (tab registry)
  Extension -> POST /ext/poll     -> {command:{...}} | {}   (long-poll 25s)
  Extension -> POST /ext/result   {id, ok, result|error}
  MCP       -> POST /cmd          {method, params} -> {ok, result|error}
  Anyone    -> GET  /health       -> {ok:true} (still needs the token)

Commands: {"id": str, "method": "list_tabs"|"extract_text", "tabId": int?}
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORT = int(os.environ.get("BROWSER_RELAY_PORT", "17331"))
TOKEN_FILE = Path(os.environ.get("BROWSER_RELAY_TOKEN_FILE", Path(__file__).with_name(".relay-token")))


def _load_token() -> str:
    env = os.environ.get("BROWSER_RELAY_TOKEN")
    if env:
        return env
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text().strip()
    tok = secrets.token_urlsafe(32)
    TOKEN_FILE.write_text(tok)
    TOKEN_FILE.chmod(0o600)
    return tok


TOKEN = _load_token()
_commands: "queue.Queue[dict]" = queue.Queue()
_pending: dict[str, tuple[threading.Event, dict]] = {}
_lock = threading.Lock()
_tabs: list[dict] = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # keep stdout clean
        pass

    def _authed(self) -> bool:
        return self.headers.get("X-Relay-Token") == TOKEN

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if not self._authed():
            return self._json(401, {"ok": False, "error": "bad token"})
        if self.path == "/health":
            return self._json(200, {"ok": True, "tabs": len(_tabs)})
        return self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if not self._authed():
            return self._json(401, {"ok": False, "error": "bad token"})
        try:
            body = self._body()
        except Exception as exc:
            return self._json(400, {"ok": False, "error": f"bad json: {exc}"})
        if self.path == "/ext/register":
            global _tabs
            with _lock:
                _tabs = body.get("tabs") or []
            return self._json(200, {"ok": True, "registered": len(_tabs)})
        if self.path == "/ext/poll":
            try:
                cmd = _commands.get(timeout=25)
                return self._json(200, {"command": cmd})
            except queue.Empty:
                return self._json(200, {"command": None})
        if self.path == "/ext/result":
            cid = body.get("id")
            with _lock:
                slot = _pending.get(cid)
            if slot:
                ev, store = slot
                store.update(body)
                ev.set()
            return self._json(200, {"ok": True})
        if self.path == "/cmd":
            cid = uuid.uuid4().hex
            cmd = {"id": cid, "method": body.get("method"), **(body.get("params") or {})}
            ev = threading.Event()
            store: dict = {}
            with _lock:
                _pending[cid] = (ev, store)
            _commands.put(cmd)
            if ev.wait(timeout=30):
                with _lock:
                    _pending.pop(cid, None)
                if store.get("ok"):
                    return self._json(200, {"ok": True, "result": store.get("result")})
                return self._json(200, {"ok": False, "error": store.get("error", "extension error")})
            with _lock:
                _pending.pop(cid, None)
            return self._json(504, {"ok": False, "error": "extension did not respond in 30s (is it running and a tab registered?)"})
        return self._json(404, {"ok": False, "error": "not found"})


if __name__ == "__main__":
    print(f"browser relay on http://{HOST}:{PORT} (token file: {TOKEN_FILE})", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
