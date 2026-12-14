# -*- coding: utf-8 -*-
"""Natural Human Gemini Voiceover (en-in-storyteller-11 + gemini-4-live WebSocket + emergency edge fallback)."""
from __future__ import annotations

import asyncio
import base64
import json
import math
import subprocess
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from studio_config import CHANNELS, DEFAULT_VOICE, get_ffmpeg, get_ffprobe, get_gemini_api_key

TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
_EXHAUSTED_DAILY_MODELS: set[str] = set()
LIVE_MODEL = "gemini-4-live"
FPS = 30
CHUNK_GAP_S = 0.28


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [get_ffprobe(), "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    ).strip()
    return float(out or 0.0)


def _call_gemini_tts_rest(api_key: str, text: str, style: str, voice: str, model: str) -> bytes:
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"
    payload = {
        "model": model,
        "input": [{"type": "user_input", "content": [{"type": "text", "text": text, "annotations": [{"type": "speech_metadata", "style": style}]}]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "x-goog-api-key": api_key}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")[:300]
        raise RuntimeError(f"HTTP {e.code}: {body}") from e

    audio_b64 = None
    for step in data.get("steps", []):
        for c in step.get("content", []):
            if c.get("type") == "audio" and c.get("data"):
                audio_b64 = c["data"]
    if not audio_b64 and "outputs" in data:
        for o in data["outputs"]:
            if o.get("type") == "audio" and o.get("data"):
                audio_b64 = o["data"]
    if not audio_b64:
        raise RuntimeError(f"No audio payload in Gemini response ({list(data.keys())})")
    return base64.b64decode(audio_b64)


async def _synthesize_gemini_live_chunk(api_key: str, text: str, style: str, voice: str, raw_out: Path) -> None:
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1alpha"})
    config = types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))),
        system_instruction=types.Content(
            parts=[
                types.Part.from_text(
                    text=(
                        f"You are an expert voice actor. Style: {style}. "
                        "Read ONLY the exact words inside the user prompt aloud verbatim in a natural human voice. "
                        "Pause briefly where <short pause> appears without reading those tags."
                    )
                )
            ]
        ),
    )

    clean_for_live = text.replace("<short pause>", "... ")
    pcm_chunks: list[bytes] = []
    async with client.aio.live.connect(model=LIVE_MODEL, config=config) as session:
        await session.send_client_content(turns=types.Content(role="user", parts=[types.Part.from_text(text=clean_for_live)]), turn_complete=True)
        async for message in session.receive():
            sc = getattr(message, "server_content", None)
            if not sc:
                continue
            mt = getattr(sc, "model_turn", None)
            if mt and mt.parts:
                for part in mt.parts:
                    id_obj = getattr(part, "inline_data", None)
                    if id_obj and getattr(id_obj, "data", None):
                        pcm_chunks.append(id_obj.data)
            if getattr(sc, "turn_complete", False):
                break

    pcm_data = b"".join(pcm_chunks)
    if len(pcm_data) < 3000:
        raise RuntimeError(f"gemini-4-live returned insufficient audio ({len(pcm_data)} bytes)")

    raw_24k = raw_out.with_suffix(".24k.wav")
    with wave.open(str(raw_24k), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm_data)

    subprocess.run([get_ffmpeg(), "-y", "-v", "error", "-i", str(raw_24k), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(raw_out)], check=True)
    raw_24k.unlink(missing_ok=True)


def _normalize_chunk_wav(raw_wav: Path, norm_wav: Path) -> None:
    subprocess.run(
        [
            get_ffmpeg(), "-y", "-v", "error", "-i", str(raw_wav),
            "-af", (
                "highpass=f=65,"
                "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-50dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-50dB,areverse,"
                "loudnorm=I=-16.0:TP=-1.5:LRA=9.0"
            ),
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav),
        ],
        check=True,
    )


def _edge_tts_emergency(text: str, raw_out: Path, ch_key: str) -> str:
    """Emergency safety net ONLY if every Gemini TTS & Live API fails."""
    import edge_tts
    voice = "hi-IN-MadhurNeural" if ch_key in {"ch1_t4g", "ch2_tools4genz", "ch5_dharma"} else "hi-IN-SwaraNeural"
    mp3_tmp = raw_out.with_suffix(".mp3")
    clean_t = text.replace("<short pause>", ", ").strip()
    asyncio.run(edge_tts.Communicate(clean_t, voice, rate="+2%").save(str(mp3_tmp)))
    subprocess.run([get_ffmpeg(), "-y", "-v", "error", "-i", str(mp3_tmp), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(raw_out)], check=True)
    mp3_tmp.unlink(missing_ok=True)
    return f"edge:{voice}"


def synthesize_chunk(api_key: str, text: str, style: str, voice: str, ch_key: str, out_wav: Path) -> str:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_tmp = out_wav.with_suffix(".raw.wav")
    spoken_prompt = text.strip()
    if "<short pause>" not in spoken_prompt and "," in spoken_prompt:
        spoken_prompt = spoken_prompt.replace(", ", ", <short pause> ", 1)

    for model in TTS_MODELS:
        if model in _EXHAUSTED_DAILY_MODELS:
            continue
        tts_429 = False
        for attempt in range(2):
            try:
                wav_bytes = _call_gemini_tts_rest(api_key, spoken_prompt, style, voice, model)
                raw_tmp.write_bytes(wav_bytes)
                _normalize_chunk_wav(raw_tmp, out_wav)
                raw_tmp.unlink(missing_ok=True)
                return model
            except Exception as exc:
                msg = str(exc)
                print(f"  [VO:{model}] attempt {attempt+1}: {msg[:100]}", flush=True)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower():
                    tts_429 = True
                    _EXHAUSTED_DAILY_MODELS.add(model)
                    break
                time.sleep(2.0)
        if tts_429:
            print(f"  [VO] {model} hit 429 -> stepping down failover...", flush=True)

    for attempt in range(3):
        try:
            print(f"  [VO] Using {LIVE_MODEL} WebSocket ({voice})...", flush=True)
            asyncio.run(_synthesize_gemini_live_chunk(api_key, spoken_prompt, style, voice, raw_tmp))
            _normalize_chunk_wav(raw_tmp, out_wav)
            raw_tmp.unlink(missing_ok=True)
            return LIVE_MODEL
        except Exception as exc:
            print(f"  [VO:{LIVE_MODEL}] attempt {attempt+1}: {str(exc)[:100]}", flush=True)
            time.sleep(2.5 * (attempt + 1))

    eng = _edge_tts_emergency(spoken_prompt, raw_tmp, ch_key)
    _normalize_chunk_wav(raw_tmp, out_wav)
    raw_tmp.unlink(missing_ok=True)
    return eng


def synthesize_storyboard_voiceover(storyboard: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    ffmpeg = get_ffmpeg()
    api_key = get_gemini_api_key()
    ch_key = storyboard["ch_key"]
    is_short = storyboard.get("aspect") == "9x16"
    gap_s = 0.16 if is_short else CHUNK_GAP_S
    cfg = CHANNELS[ch_key]
    voice = str(cfg.get("voice") or DEFAULT_VOICE)
    style = str(cfg.get("voice_style") or "Natural warm Indian storyteller, zero robotic tone.")

    vo_dir = out_dir / "voiceover"
    vo_dir.mkdir(parents=True, exist_ok=True)

    engines_used: list[str] = []
    manifest_scenes: list[dict[str, Any]] = []
    cursor_s = 0.0
    total_words = 0

    for idx, sc in enumerate(storyboard["scenes"]):
        sid = sc["id"]
        chunks = sc["tts_chunks"]
        chunk_wavs: list[str] = []
        clean_parts: list[str] = []

        for ci, chunk_txt in enumerate(chunks):
            clean_parts.append(chunk_txt.replace("<short pause>", "").strip())
            cw = vo_dir / f"{sid}_c{ci}.wav"
            if not (cw.exists() and cw.stat().st_size > 8000):
                eng = synthesize_chunk(api_key, chunk_txt, style, voice, ch_key, cw)
                engines_used.append(eng)
                time.sleep(0.5)
            else:
                engines_used.append("cached")
            chunk_wavs.append(str(cw))

        scene_wav = vo_dir / f"{sid}.wav"
        if len(chunk_wavs) == 1:
            subprocess.run([ffmpeg, "-y", "-v", "error", "-i", chunk_wavs[0], "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(scene_wav)], check=True)
        else:
            inputs, fc_parts = [], []
            offset_ms = 0
            for ci, cw in enumerate(chunk_wavs):
                inputs.extend(["-i", cw])
                d = probe_duration(Path(cw))
                fc_parts.append(f"[{ci}:a]adelay={offset_ms}|{offset_ms}[a{ci}]")
                offset_ms += int(round((d + gap_s) * 1000))
            mix_in = "".join(f"[a{ci}]" for ci in range(len(chunk_wavs)))
            fc = ";".join(fc_parts) + f";{mix_in}amix=inputs={len(chunk_wavs)}:normalize=0[out]"
            subprocess.run([ffmpeg, "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[out]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(scene_wav)], check=True)

        speech_dur = probe_duration(scene_wav)
        lead_pad = 0.15 if (is_short and idx == 0) else (0.10 if is_short else (0.22 if idx == 0 else 0.14))
        tail_pad = 0.25 if (is_short and idx == len(storyboard["scenes"]) - 1) else (0.16 if is_short else (0.48 if idx == len(storyboard["scenes"]) - 1 else 0.30))
        scene_dur = round(speech_dur + lead_pad + tail_pad, 3)

        scene_start_s = round(cursor_s, 3)
        audio_offset_s = round(scene_start_s + lead_pad, 3)
        scene_end_s = round(scene_start_s + scene_dur, 3)
        cursor_s = scene_end_s

        full_text = " ".join(clean_parts)
        wc = len(full_text.split())
        total_words += wc
        manifest_scenes.append({
            "id": sid, "headline": sc["headline"], "primitive": sc["primitive"],
            "text": full_text, "word_count": wc, "wav_path": str(scene_wav),
            "audio_duration_s": round(speech_dur, 3), "audio_offset_s": audio_offset_s,
            "scene_start_s": scene_start_s, "scene_end_s": scene_end_s, "scene_duration_s": scene_dur,
            "chunk_wavs": chunk_wavs,
        })

    total_frames = max(90, int(math.ceil(cursor_s * FPS)))
    total_dur = round(total_frames / FPS, 3)
    acc_frames = 0
    for idx, m in enumerate(manifest_scenes):
        start_f = acc_frames
        dur_f = max(30, total_frames - acc_frames) if idx == len(manifest_scenes) - 1 else max(30, int(round(m["scene_duration_s"] * FPS)))
        m["startFrame"] = start_f
        m["durationFrames"] = dur_f
        m["scene_start_s"] = round(start_f / FPS, 3)
        m["scene_end_s"] = round((start_f + dur_f) / FPS, 3)
        m["scene_duration_s"] = round(dur_f / FPS, 3)
        acc_frames += dur_f

    stitched_wav = out_dir / "voiceover_full.wav"
    inputs, fc_parts = [], []
    for i, m in enumerate(manifest_scenes):
        inputs.extend(["-i", m["wav_path"]])
        delay_ms = int(round(m["audio_offset_s"] * 1000))
        fc_parts.append(f"[{i}:a]adelay={delay_ms}|{delay_ms},apad=whole_dur={total_dur}[a{i}]")
    mix_in = "".join(f"[a{i}]" for i in range(len(manifest_scenes)))
    fc = ";".join(fc_parts) + f";{mix_in}amix=inputs={len(manifest_scenes)}:normalize=0,atrim=0:{total_dur}[out]"
    subprocess.run([ffmpeg, "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[out]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(stitched_wav)], check=True)

    # Safety guard: YouTube Shorts must stay strictly < 58.5s (squeeze only dead pads or tiny emergency fit if > 57.5s)
    if is_short and cursor_s > 57.5:
        scale = 56.5 / cursor_s
        print(f"[VO] Short duration {cursor_s:.2f}s > 57.5s -> tightening stitched timing smoothly (x{1/scale:.3f})", flush=True)
        shrunk_wav = out_dir / "voiceover_full_fit.wav"
        tempo = min(1.25, round(1.0 / scale, 4))
        subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(stitched_wav), "-af", f"atempo={tempo}", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(shrunk_wav)], check=True)
        shrunk_wav.replace(stitched_wav)
        cursor_s = round(probe_duration(stitched_wav), 3)
        total_frames = max(90, int(math.ceil(cursor_s * FPS)))
        total_dur = round(total_frames / FPS, 3)
        acc_f = 0
        for idx, m in enumerate(manifest_scenes):
            m["audio_duration_s"] = round(m["audio_duration_s"] * scale, 3)
            m["audio_offset_s"] = round(m["audio_offset_s"] * scale, 3)
            m["scene_duration_s"] = round(m["scene_duration_s"] * scale, 3)
            dur_f = max(30, total_frames - acc_f) if idx == len(manifest_scenes) - 1 else max(30, int(round(m["scene_duration_s"] * FPS)))
            m["startFrame"] = acc_f
            m["durationFrames"] = dur_f
            m["scene_start_s"] = round(acc_f / FPS, 3)
            m["scene_end_s"] = round((acc_f + dur_f) / FPS, 3)
            acc_f += dur_f

    manifest = {
        "engines_used": list(dict.fromkeys(engines_used)),
        "voice": voice, "fps": FPS, "total_words": total_words,
        "total_frames": total_frames, "total_duration_s": total_dur,
        "voiceover_wav": str(stitched_wav), "scenes": manifest_scenes,
    }
    (out_dir / "voiceover_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[VO] Synthesized {total_words}w / {len(manifest_scenes)} scenes -> {total_dur:.2f}s ({total_frames}f @ {FPS}fps) via {manifest['engines_used']}", flush=True)
    return manifest
