#!/usr/bin/env python3
"""Round-trip test: relay + fake extension client + MCP server over stdio.

Proves the protocol end to end without a real browser:
  MCP tools/call -> relay -> (fake) extension -> result -> MCP response.
Run: python3 test_roundtrip.py   (exit 0 = pass)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
PORT = "17399"
BASE = f"http://127.0.0.1:{PORT}"
TOKEN = "test-token-123"
ENV = {**os.environ, "BROWSER_RELAY_TOKEN": TOKEN, "BROWSER_RELAY_PORT": PORT}

FAKE_TABS = [{"id": 42, "title": "Example Tab", "url": "https://example.com/"}]
FAKE_TEXT = "Hello from the fake tab body text."


def post(path: str, body: dict) -> dict:
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-Relay-Token": TOKEN},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=35) as r:
        return json.loads(r.read())


def fake_extension(stop: threading.Event) -> None:
    post("/ext/register", {"tabs": FAKE_TABS})
    while not stop.is_set():
        try:
            resp = post("/ext/poll", {})
        except Exception:
            time.sleep(0.2)
            continue
        cmd = resp.get("command")
        if not cmd:
            continue
        if cmd["method"] == "list_tabs":
            out = {"ok": True, "result": FAKE_TABS}
        elif cmd["method"] == "extract_text":
            out = {"ok": True, "result": {"tabId": cmd.get("tabId"), "text": FAKE_TEXT}}
        else:
            out = {"ok": False, "error": "unknown"}
        post("/ext/result", {"id": cmd["id"], **out})


def mcp(proc: subprocess.Popen, msg: dict, expect_id) -> dict:
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    while True:
        line = proc.stdout.readline()
        assert line, "MCP server closed stdout"
        resp = json.loads(line)
        if resp.get("id") == expect_id:
            return resp


def main() -> int:
    relay = subprocess.Popen([sys.executable, str(HERE / "relay.py")], env=ENV,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    stop = threading.Event()
    try:
        for _ in range(50):
            try:
                post("/ext/register", {"tabs": []})
                break
            except Exception:
                time.sleep(0.2)
        ext = threading.Thread(target=fake_extension, args=(stop,), daemon=True)
        ext.start()
        server = subprocess.Popen([sys.executable, str(HERE / "mcp_server.py")], env=ENV,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            r = mcp(server, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, 1)
            assert r["result"]["serverInfo"]["name"] == "hermes-browser-relay", r
            r = mcp(server, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, 2)
            names = [t["name"] for t in r["result"]["tools"]]
            assert names == ["browser_list_tabs", "browser_extract_text"], names
            r = mcp(server, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                             "params": {"name": "browser_list_tabs", "arguments": {}}}, 3)
            text = r["result"]["content"][0]["text"]
            assert "Example Tab" in text, text
            r = mcp(server, {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                             "params": {"name": "browser_extract_text", "arguments": {"tabId": 42}}}, 4)
            text = r["result"]["content"][0]["text"]
            assert FAKE_TEXT in text, text
        finally:
            server.terminate()
        print("PASS: initialize/tools/list/list_tabs/extract_text round trip OK")
        return 0
    finally:
        stop.set()
        relay.terminate()


if __name__ == "__main__":
    sys.exit(main())
