# -*- coding: utf-8 -*-
"""Chunk-locked RMS voiced-energy + silence-pause snapping subtitle aligner (zero drift)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

from studio_config import get_ffmpeg
from voice_synthesizer import CHUNK_GAP_S


def _fmt_srt_time(sec: float) -> str:
    sec = max(0.0, sec)
    h, m, s = int(sec // 3600), int((sec % 3600) // 60), int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms >= 1000:
        s += 1
        ms -= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[।?!.])\s+", text.strip()) if s.strip()]


def _split_sentence_to_phrases(sentence: str, max_words: int = 7) -> list[str]:
    phrases: list[str] = []
    for clause in [c.strip() for c in re.split(r"(?<=[,;:])\s+", sentence.strip()) if c.strip()]:
        words = clause.split()
        if len(words) <= max_words:
            phrases.append(clause)
        else:
            idx = 0
            while idx < len(words):
                rem = len(words) - idx
                if rem <= max_words:
                    chunk, idx = words[idx:], len(words)
                elif rem in (max_words + 1, max_words + 2):
                    k = max(3, rem // 2)
                    chunk, idx = words[idx : idx + k], idx + k
                else:
                    chunk, idx = words[idx : idx + max_words], idx + max_words
                phrases.append(" ".join(chunk))
    return phrases


def _load_mono_rms(wav_path: Path):
    raw = subprocess.check_output([get_ffmpeg(), "-v", "error", "-i", str(wav_path), "-ar", "16000", "-ac", "1", "-f", "f32le", "pipe:1"])
    y = np.frombuffer(raw, dtype=np.float32)
    sr, hop_s = 16000, 0.02
    dur, hop = len(y) / sr, int(hop_s * sr)
    n_frames = max(1, len(y) // hop)
    rms = np.array([float(np.sqrt(np.mean(y[i * hop : (i + 1) * hop] ** 2))) for i in range(n_frames)])
    peak = float(np.max(rms)) + 1e-9
    voiced = (rms > (peak * 0.035)).astype(np.float64)
    nz = np.where(rms > (peak * 0.025))[0]
    sp_start = max(0.0, float(nz[0]) * hop_s - 0.02) if len(nz) else 0.0
    sp_end = min(dur, float(nz[-1] + 1) * hop_s + 0.05) if len(nz) else dur

    pauses: list[tuple[float, float, float]] = []
    in_sil, sil_start = False, 0
    for i, is_v in enumerate(voiced):
        t = i * hop_s
        if sp_start < t < sp_end:
            if not is_v and not in_sil:
                in_sil, sil_start = True, i
            elif is_v and in_sil:
                in_sil = False
                if (i - sil_start) * hop_s >= 0.14:
                    pauses.append((sil_start * hop_s, i * hop_s, ((sil_start + i) * 0.5) * hop_s))
    return dur, sp_start, sp_end, hop_s, (0.05 + 0.95 * voiced), pauses


def _map_phrases_to_chunk(phrases, hop_s, frame_weights, sp_start, sp_end, pauses, is_sent_end):
    if len(phrases) <= 1:
        return [(sp_start, max(sp_start + 0.45, sp_end))]
    i0, i1 = max(0, int(sp_start / hop_s)), min(len(frame_weights), int(np.ceil(sp_end / hop_s)))
    seg_w = frame_weights[i0:i1]
    if len(seg_w) == 0 or np.sum(seg_w) <= 0:
        tot = sum(max(2, len(re.sub(r"\s+", "", p))) for p in phrases)
        cur, out = sp_start, []
        for p in phrases:
            d = (sp_end - sp_start) * (max(2, len(re.sub(r"\s+", "", p))) / tot)
            out.append((cur, cur + d))
            cur += d
        return out

    cum = np.concatenate([[0.0], np.cumsum(seg_w)])
    tot_voice = float(cum[-1])
    times = sp_start + np.arange(len(cum)) * hop_s
    char_weights = [max(2, len(re.sub(r"\s+", "", p))) for p in phrases]
    tot_chars = sum(char_weights)

    boundaries = [sp_start]
    acc_c = 0
    for idx, cw in enumerate(char_weights[:-1]):
        acc_c += cw
        raw_t = float(np.interp(tot_voice * (acc_c / tot_chars), cum, times))
        snap_tol = 0.60 if is_sent_end[idx] else 0.30
        best_t, best_dist = raw_t, snap_tol
        for _, _, p_mid in pauses:
            if boundaries[-1] + 0.45 < p_mid < sp_end - 0.45 and abs(p_mid - raw_t) < best_dist:
                best_dist, best_t = abs(p_mid - raw_t), p_mid
        best_t = max(boundaries[-1] + 0.40, min(sp_end - 0.40 * (len(phrases) - 1 - idx), best_t))
        boundaries.append(round(best_t, 3))
    boundaries.append(round(sp_end, 3))
    return [(boundaries[i], boundaries[i + 1]) for i in range(len(phrases))]


def align_storyboard_subtitles(storyboard: dict[str, Any], manifest: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    is_vertical = storyboard.get("aspect") == "9x16"
    gap_s = 0.16 if is_vertical else CHUNK_GAP_S
    max_words_hi = 5 if is_vertical else 7
    max_words_hl = 5 if is_vertical else 8
    sb_map = {s["id"]: s for s in storyboard["scenes"]}
    all_words, hindi_entries, hinglish_entries = [], [], []

    # Rescale if emergency Short fit compressed voiceover timeline
    raw_sum = sum(
        sum(sf.info(str(cw)).duration + gap_s for cw in m_sc["chunk_wavs"]) - (gap_s if m_sc["chunk_wavs"] else 0.0)
        for m_sc in manifest["scenes"]
    )
    time_scale = min(1.0, float(manifest["total_duration_s"]) / max(1.0, raw_sum + len(manifest["scenes"]) * 0.26)) if is_vertical and raw_sum > 57.0 else 1.0

    for m_sc in manifest["scenes"]:
        sid, offset = m_sc["id"], float(m_sc["audio_offset_s"])
        sc_cfg = sb_map[sid]
        hi_chunks = [c.replace("<short pause>", "").strip() for c in sc_cfg["tts_chunks"]]
        hl_chunks = [c.replace("<short pause>", "").strip() for c in sc_cfg["caption_chunks_hinglish"]]
        chunk_offset = 0.0
        for cw_str, hi_txt, hl_txt in zip(m_sc["chunk_wavs"], hi_chunks, hl_chunks):
            cw = Path(cw_str)
            _, sp_s, sp_e, hop_s, f_weights, pauses = _load_mono_rms(cw)
            hi_phrases, hi_end = [], []
            for hs in (_split_sentences(hi_txt) or [hi_txt]):
                ps = _split_sentence_to_phrases(hs, max_words=max_words_hi)
                for pi, p in enumerate(ps):
                    hi_phrases.append(p)
                    hi_end.append(pi == len(ps) - 1)
            for phrase, (ls, le) in zip(hi_phrases, _map_phrases_to_chunk(hi_phrases, hop_s, f_weights, sp_s, sp_e, pauses, hi_end)):
                abs_s, abs_e = round(offset + (chunk_offset + ls) * time_scale, 3), round(offset + (chunk_offset + le) * time_scale, 3)
                hindi_entries.append((abs_s, abs_e, phrase))
                ws = phrase.split()
                w_step = (abs_e - abs_s) / max(1, len(ws))
                for wi, w in enumerate(ws):
                    all_words.append({"scene": sid, "word": w, "start": round(abs_s + wi * w_step, 3), "end": round(abs_s + (wi + 1) * w_step, 3)})

            hl_phrases, hl_end = [], []
            for hls in (_split_sentences(hl_txt) or [hl_txt]):
                ps = _split_sentence_to_phrases(hls, max_words=max_words_hl)
                for pi, p in enumerate(ps):
                    hl_phrases.append(p)
                    hl_end.append(pi == len(ps) - 1)
            for phrase, (ls, le) in zip(hl_phrases, _map_phrases_to_chunk(hl_phrases, hop_s, f_weights, sp_s, sp_e, pauses, hl_end)):
                hinglish_entries.append((round(offset + (chunk_offset + ls) * time_scale, 3), round(offset + (chunk_offset + le) * time_scale, 3), phrase))

            chunk_offset += sf.info(str(cw)).duration + gap_s

    def _norm(entries):
        out, prev_end = [], 0.0
        for st, en, txt in entries:
            st = max(prev_end + 0.02, st)
            en = max(st + 0.45, en)
            prev_end = en
            out.append((round(st, 3), round(en, 3), txt))
        return out

    hi_norm, hl_norm = _norm(hindi_entries), _norm(hinglish_entries)
    hi_srt, hl_srt = out_dir / "03_Hindi_Subtitles.srt", out_dir / "04_Hinglish_Subtitles.srt"
    hi_srt.write_text("\n".join(f"{i}\n{_fmt_srt_time(s)} --> {_fmt_srt_time(e)}\n{t}\n" for i, (s, e, t) in enumerate(hi_norm, 1)), encoding="utf-8")
    hl_srt.write_text("\n".join(f"{i}\n{_fmt_srt_time(s)} --> {_fmt_srt_time(e)}\n{t}\n" for i, (s, e, t) in enumerate(hl_norm, 1)), encoding="utf-8")

    display_entries = hi_norm if storyboard["ch_key"] in {"ch4_sheru", "ch5_dharma"} else hl_norm
    cues = [{"index": i, "start": s, "end": e, "text": t} for i, (s, e, t) in enumerate(display_entries, 1)]
    cues_path, words_path = out_dir / "hindi_cues.json", out_dir / "word_timings.json"
    cues_path.write_text(json.dumps(cues, indent=2, ensure_ascii=False), encoding="utf-8")
    words_path.write_text(json.dumps(all_words, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[Subtitles] Aligned {len(cues)} cues -> {hi_srt.name} & {hl_srt.name}", flush=True)
    return {"hindi_srt": str(hi_srt), "hinglish_srt": str(hl_srt), "cues_json": str(cues_path), "word_timings_json": str(words_path), "cues": cues}
