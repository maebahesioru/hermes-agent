#!/usr/bin/env python3
"""Minimal MCP server (stdio, no dependencies) exposing the browser relay.

Tools:
  browser_list_tabs   -> tabs the user registered via the extension
  browser_extract_text(tabId) -> visible text of a registered tab

Talks to relay.py over HTTP on 127.0.0.1 with the shared token
(env BROWSER_RELAY_TOKEN, or the relay's .relay-token file).
Register in Hermes as an mcp_servers entry:
  command: python3 /path/to/mcp_server.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

RELAY = os.environ.get(
    "BROWSER_RELAY_URL",
    f"http://127.0.0.1:{os.environ.get('BROWSER_RELAY_PORT', '17331')}",
)
TOKEN_FILE = Path(__file__).with_name(".relay-token")


def _token() -> str:
    if os.environ.get("BROWSER_RELAY_TOKEN"):
        return os.environ["BROWSER_RELAY_TOKEN"]
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text().strip()
    return ""


def relay_cmd(method: str, params: dict) -> dict:
    req = urllib.request.Request(
        RELAY + "/cmd",
        data=json.dumps({"method": method, "params": params}).encode(),
        headers={"Content-Type": "application/json", "X-Relay-Token": _token()},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read())


TOOLS = [
    {
        "name": "browser_list_tabs",
        "description": "List browser tabs the user explicitly shared with Hermes via the Hermes Browser Relay extension.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "browser_extract_text",
        "description": "Extract the visible text of one shared browser tab.",
        "inputSchema": {
            "type": "object",
            "properties": {"tabId": {"type": "integer"}},
            "required": ["tabId"],
        },
    },
]


def handle(msg: dict) -> dict | None:
    mid = msg.get("id")
    method = msg.get("method", "")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "hermes-browser-relay", "version": "0.1.0"},
        }}
    if method.startswith("notifications/"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "browser_list_tabs":
                out = relay_cmd("list_tabs", {})
            elif name == "browser_extract_text":
                out = relay_cmd("extract_text", {"tabId": int(args["tabId"])})
            else:
                out = {"ok": False, "error": f"unknown tool {name}"}
        except Exception as exc:
            out = {"ok": False, "error": f"relay unreachable: {exc}"}
        text = json.dumps(out.get("result", out), ensure_ascii=False) if out.get("ok") else f"Error: {out.get('error')}"
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "content": [{"type": "text", "text": text}],
            "isError": not out.get("ok", False),
        }}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            resp = handle(json.loads(line))
        except Exception as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
