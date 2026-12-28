"""Irodori-TTS provider plugin.

Talks to a locally running Irodori-TTS-Server (OpenAI-compatible
``POST /v1/audio/speech``). The server on the main PC listens on
127.0.0.1:8088 (systemd user unit ``irodori-tts.service``) and requires a
bearer key, read via the Hermes secret scope as ``IRODORI_API_KEY``
(never hard-coded here).

Config (all optional):
  tts.providers.irodori.base_url  default http://127.0.0.1:8088/v1
  tts.providers.irodori.voice     default "none" (the server's
                                  no-reference voice; see GET
                                  /v1/audio/voices for registered voices)
Env override: IRODORI_BASE_URL.

Deployed copy: ~/.hermes/plugins/irodori-tts/ on the main PC
(verified 2026-12-28: plugin loads, provider registers, synthesize
returns a valid MP3). This staging copy is for the later fork commit
(fork repo placement: plugins/irodori-tts/ (bundled plugin layout)).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import httpx

from agent.secret_scope import get_secret
from agent.tts_provider import TTSProvider

DEFAULT_BASE_URL = "http://127.0.0.1:8088/v1"
DEFAULT_MODEL = "irodori-tts"
DEFAULT_VOICE = "none"
# Hermes format -> Irodori response_format (ogg is not offered by the
# server; opus is the closest equivalent).
_FORMAT_MAP = {"mp3": "mp3", "wav": "wav", "flac": "flac", "opus": "opus", "ogg": "opus"}


def _cfg() -> dict:
    try:
        from hermes_cli.config import load_config

        cfg = load_config() or {}
        mine = ((cfg.get("tts") or {}).get("providers") or {}).get("irodori")
        return mine if isinstance(mine, dict) else {}
    except Exception:
        return {}


def _base_url() -> str:
    return (os.environ.get("IRODORI_BASE_URL") or _cfg().get("base_url") or DEFAULT_BASE_URL).rstrip("/")


def _api_key() -> Optional[str]:
    try:
        return get_secret("IRODORI_API_KEY")
    except Exception:
        return os.environ.get("IRODORI_API_KEY")


def _headers() -> dict:
    headers = {"Content-Type": "application/json"}
    key = _api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


class IrodoriTTSProvider(TTSProvider):
    @property
    def name(self) -> str:
        return "irodori"

    @property
    def display_name(self) -> str:
        return "Irodori-TTS (local)"

    def is_available(self) -> bool:
        # No network calls allowed here; the local server is an optional
        # service, so report ready and let synthesize() surface errors.
        return True

    def list_models(self) -> list[dict[str, Any]]:
        return [{"id": DEFAULT_MODEL, "display": "Irodori-TTS v5 Small (local server)"}]

    def default_model(self) -> Optional[str]:
        return DEFAULT_MODEL

    def list_voices(self) -> list[dict[str, Any]]:
        try:
            r = httpx.get(_base_url() + "/audio/voices", headers=_headers(), timeout=3.0)
            if r.status_code == 200:
                voices = [{"id": v["id"]} for v in (r.json().get("data") or []) if v.get("id")]
                if voices:
                    return voices
        except Exception:
            pass
        return [{"id": DEFAULT_VOICE, "display": "No-reference (server default voice)"}]

    def default_voice(self) -> Optional[str]:
        return _cfg().get("voice") or DEFAULT_VOICE

    @property
    def voice_compatible(self) -> bool:
        return True

    def synthesize(
        self,
        text: str,
        output_path: str,
        *,
        voice: Optional[str] = None,
        model: Optional[str] = None,
        speed: Optional[float] = None,
        format: str = "mp3",
        **extra: Any,
    ) -> str:
        fmt = _FORMAT_MAP.get((format or "mp3").lower(), "mp3")
        payload: dict[str, Any] = {
            "model": model or DEFAULT_MODEL,
            "input": text,
            "voice": voice or self.default_voice(),
            "response_format": fmt,
        }
        if speed:
            payload["speed"] = speed
        with httpx.Client(timeout=300.0) as client:
            r = client.post(_base_url() + "/audio/speech", json=payload, headers=_headers())
            r.raise_for_status()
            data = r.content
        out = Path(output_path)
        if fmt != (format or "mp3").lower():
            out = out.with_suffix("." + fmt)
        out.write_bytes(data)
        return str(out)


def register(ctx) -> None:
    ctx.register_tts_provider(IrodoriTTSProvider())
