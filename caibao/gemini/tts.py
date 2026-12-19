import base64
import io
import wave
from pathlib import Path

from core.providers.tts.base import TTSProviderBase
from gemini import api


def decode_audio(blob):
    data = base64.b64decode(blob["data"], validate=True)
    mime = blob["mimeType"].lower().replace(" ", "").split(";")
    if mime[0] in ("audio/wav", "audio/x-wav") and data.startswith(b"RIFF"):
        return data
    if (
        mime[0] not in ("audio/l16", "audio/pcm")
        or "rate=24000" not in mime
        or not data
        or len(data) % 2
    ):
        raise ValueError("Expected Gemini WAV or 24 kHz PCM")
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", ""))
        f.writeframes(data)
    return out.getvalue()


class TTSProvider(TTSProviderBase):
    def __init__(self, config, delete_audio_file):
        super().__init__(config, delete_audio_file)
        self.config = config

    async def text_to_speak(self, text, output_file):
        parts = await api.generate(
            self.config,
            {
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": "用亲切自然的普通话读出以下原文：\n" + text}],
                    }
                ],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {
                        "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.config["voice"]}}
                    },
                },
            },
        )
        for part in parts:
            if "inlineData" in part:
                audio = decode_audio(part["inlineData"])
                if output_file:
                    Path(output_file).write_bytes(audio)
                    return None
                return audio
        raise ValueError("Gemini returned no speech")
