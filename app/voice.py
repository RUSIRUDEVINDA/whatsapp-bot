"""Voice notes and direct WhatsApp sends: Meta media, ElevenLabs speech-to-text and text-to-speech (stdlib only)."""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
import uuid

log = logging.getLogger(__name__)

ELEVEN = "https://api.elevenlabs.io/v1"
FREE_VOICE = "EXAVITQu4vr4xnSDxMaL"  # built-in "Sarah"; the free plan refuses Voice Library voices
MAX_AUDIO = 5 * 1024 * 1024


def _request(url: str, data: bytes | None = None, headers: dict | None = None, timeout: float = 30) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, data, headers or {}), timeout=timeout) as r:
        body = r.read(MAX_AUDIO + 1)
    if len(body) > MAX_AUDIO:
        raise ValueError("response too large")
    return body


def _multipart(fields: dict[str, str], audio: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = b"".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                    for k, v in fields.items())
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="voice.ogg"\r\n'
             f"Content-Type: audio/ogg\r\n\r\n").encode() + audio + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def _graph(path: str) -> str:
    return f"https://graph.facebook.com/{os.environ.get('META_GRAPH_VERSION') or 'v23.0'}/{path}"


def _meta_auth() -> dict:
    return {"Authorization": "Bearer " + os.environ["META_ACCESS_TOKEN"]}


class Voice:
    """Network side of voice and alerts. Tests replace it with a fake."""

    def transcribe(self, media_id: str) -> str:
        if not media_id.isdigit():
            raise ValueError("bad media id")
        url = json.loads(_request(_graph(media_id), headers=_meta_auth()))["url"]
        if not url.startswith("https://"):
            raise ValueError("bad media url")
        audio = _request(url, headers=_meta_auth())
        body, ctype = _multipart({"model_id": os.environ.get("ELEVENLABS_STT_MODEL") or "scribe_v2"}, audio)
        out = _request(f"{ELEVEN}/speech-to-text", body,
                       {"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": ctype}, 45)
        return str(json.loads(out).get("text") or "").strip()

    def speak(self, text: str) -> bytes:
        """OGG/Opus mono, the format WhatsApp shows as a voice note."""
        payload = json.dumps({"text": text[:600], "model_id": os.environ.get("ELEVENLABS_MODEL") or "eleven_v4"}).encode()
        headers = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"}

        def tts(voice: str) -> bytes:
            return _request(f"{ELEVEN}/text-to-speech/{voice}?output_format=opus_48000_64", payload, headers, 45)

        voice = os.environ.get("ELEVENLABS_VOICE_ID") or FREE_VOICE
        try:
            return tts(voice)
        except urllib.error.HTTPError as e:
            if e.code != 402 or voice == FREE_VOICE:
                raise
            log.warning("chosen voice needs a paid ElevenLabs plan; using the built-in voice")
            return tts(FREE_VOICE)

    def upload(self, phone_number_id: str, audio: bytes) -> str:
        body, ctype = _multipart({"messaging_product": "whatsapp", "type": "audio/ogg"}, audio)
        out = _request(_graph(f"{phone_number_id}/media"), body, {**_meta_auth(), "Content-Type": ctype})
        return str(json.loads(out)["id"])

    def voice_note(self, phone_number_id: str, text: str) -> str:
        return self.upload(phone_number_id, self.speak(text))

    def _send(self, phone_number_id: str, message: dict) -> None:
        _request(_graph(f"{phone_number_id}/messages"),
                 json.dumps({"messaging_product": "whatsapp", **message}).encode(),
                 {**_meta_auth(), "Content-Type": "application/json"})

    def send_text(self, phone_number_id: str, to: str, text: str) -> None:
        self._send(phone_number_id, {"to": to, "type": "text", "text": {"body": text}})

    def send_voice(self, phone_number_id: str, to: str, text: str) -> None:
        media_id = self.voice_note(phone_number_id, text)
        self._send(phone_number_id, {"to": to, "type": "audio", "audio": {"id": media_id, "voice": True}})
