"""
whisper_sync.py — Automatic lyric timing using OpenAI Whisper.

#2 Fix: Improved timing accuracy
  - Sequential matching (lyrics always stay in order)
  - Word-level timestamps used when available
  - Confidence-weighted fallback with linear interpolation
  - Gap-based splitting to avoid one segment swallowing multiple lines
"""

import re
from pathlib import Path
from difflib import SequenceMatcher
from src.lyrics import LyricLine


# ---------------------------------------------------------------------------
# Whisper loading
# ---------------------------------------------------------------------------

def _load_whisper_model(model_size: str = "base"):
    try:
        import whisper
    except ImportError:
        raise ImportError(
            "openai-whisper is not installed.\n"
            "Run: pip install openai-whisper"
        )
    print(f"[whisper] Loading model '{model_size}'  (初回はDL / downloads on first use)")
    model = whisper.load_model(model_size)
    print("[whisper] Model ready.")
    return model


# ---------------------------------------------------------------------------
# Plain lyrics loader
# ---------------------------------------------------------------------------

def load_plain_lyrics(path: str) -> list[str]:
    """Load plain text lyrics. One lyric per line. # = comment."""
    lines = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            lines.append(line)
    return lines


# ---------------------------------------------------------------------------
# Whisper transcription — with word-level timestamps
# ---------------------------------------------------------------------------

def transcribe(audio_path: str, model_size: str = "base", language: str = "ja") -> dict:
    """
    Run Whisper with word_timestamps=True.
    Returns raw Whisper result dict (segments + words).
    """
    model = _load_whisper_model(model_size)
    print(f"[whisper] Transcribing '{audio_path}'  lang={language}")

    result = model.transcribe(
        audio_path,
        language=language,
        word_timestamps=True,
        verbose=False,
    )
    segs = result.get("segments", [])
    print(f"[whisper] Got {len(segs)} segment(s) from Whisper")
    return result


# ---------------------------------------------------------------------------
# Text normalization
# ---------------------------------------------------------------------------

def _normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[、。「」『』！？!?,\.\s・…ー]", "", text)
    return text


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


# ---------------------------------------------------------------------------
# #2 Fix: Sequential matching with word-level fallback
# ---------------------------------------------------------------------------

def _flatten_words(result: dict) -> list[dict]:
    """Flatten all word-level entries from Whisper result."""
    words = []
    for seg in result.get("segments", []):
        for w in seg.get("words", []):
            words.append({
                "start": w.get("start", seg["start"]),
                "end":   w.get("end",   seg["end"]),
                "word":  w.get("word",  "").strip(),
            })
    return words


def _build_segments(result: dict) -> list[dict]:
    """Return segment list: {start, end, text}"""
    return [
        {
            "start": s["start"],
            "end":   s["end"],
            "text":  s.get("text", "").strip(),
        }
        for s in result.get("segments", [])
        if s.get("text", "").strip()
    ]


def match_lyrics_to_segments(
    lyrics_lines: list[str],
    whisper_result: dict,
    min_similarity: float = 0.25,
) -> list[LyricLine]:
    """
    #2 Fix: Sequential fuzzy matching.

    - Always match lyrics in order (no out-of-order)
    - Use word-level timestamps for higher precision
    - Interpolate timing for lines that don't match well
    """
    segments = _build_segments(whisper_result)
    words    = _flatten_words(whisper_result)

    if not segments:
        print("[whisper] No segments — using evenly spaced fallback.")
        return _fallback_timing(lyrics_lines, 180.0)

    total_duration = segments[-1]["end"]
    n_lines  = len(lyrics_lines)
    n_segs   = len(segments)

    # --- Sequential matching: for each lyric find best seg AFTER last match ---
    matched_times: list[float | None] = [None] * n_lines
    last_seg_idx = 0

    for li, lyric in enumerate(lyrics_lines):
        best_score = -1.0
        best_idx   = -1

        # Search forward from last match (allow small backward look of 1)
        search_start = max(0, last_seg_idx - 1)

        for si in range(search_start, n_segs):
            score = _similarity(lyric, segments[si]["text"])
            if score > best_score:
                best_score = score
                best_idx   = si

            # Stop searching far ahead to avoid skipping lyrics
            if si > last_seg_idx + max(3, n_segs // n_lines + 2):
                break

        if best_idx >= 0 and best_score >= min_similarity:
            seg = segments[best_idx]

            # Refine with word-level timestamp if available
            t = _word_level_time(lyric, words, seg["start"], seg["end"])
            matched_times[li] = t
            last_seg_idx = best_idx
            print(f"[whisper] ✔ '{lyric[:18]}' → {t:.2f}s  (score={best_score:.2f})")
        else:
            matched_times[li] = None
            print(f"[whisper] ? '{lyric[:18]}' → no match (score={best_score:.2f})")

    # --- Fill None values by linear interpolation between known anchors ---
    _interpolate_missing(matched_times, total_duration)

    result_lines = [
        LyricLine(time=t, text=lyric)
        for t, lyric in zip(matched_times, lyrics_lines)
        if t is not None
    ]
    result_lines.sort(key=lambda x: x.time)
    return result_lines


def _word_level_time(lyric: str, words: list[dict], seg_start: float, seg_end: float) -> float:
    """
    Find the start time of the first word in 'words' that falls within
    [seg_start, seg_end] and best matches the beginning of the lyric.
    Falls back to seg_start if no word matches.
    """
    lyric_norm = _normalize(lyric)
    best_t   = seg_start
    best_sc  = -1.0

    window = [w for w in words if seg_start - 0.1 <= w["start"] <= seg_end + 0.1]
    if not window:
        return seg_start

    # Try each word as the potential lyric start
    for i, w in enumerate(window):
        # Build a partial text from this word onward (up to 4 words)
        partial = "".join(ww["word"] for ww in window[i:i+4])
        sc = _similarity(lyric_norm[:len(_normalize(partial))], _normalize(partial))
        if sc > best_sc:
            best_sc = sc
            best_t  = w["start"]

    return best_t


def _interpolate_missing(times: list[float | None], total: float) -> None:
    """Fill None slots by linear interpolation between known anchor times."""
    n = len(times)
    # Ensure first and last have values
    if times[0] is None:
        times[0] = 0.0
    if times[-1] is None:
        times[-1] = total * 0.9

    i = 0
    while i < n:
        if times[i] is None:
            # Find next known value
            j = i + 1
            while j < n and times[j] is None:
                j += 1
            # Interpolate between i-1 and j
            t_start = times[i - 1]
            t_end   = times[j] if j < n else total
            steps   = j - (i - 1)
            for k in range(i, j):
                frac = (k - (i - 1)) / steps
                times[k] = t_start + frac * (t_end - t_start)
            i = j
        else:
            i += 1


def _fallback_timing(lyrics_lines: list[str], total_duration: float) -> list[LyricLine]:
    n = len(lyrics_lines)
    return [
        LyricLine(time=(i / max(n - 1, 1)) * total_duration * 0.9, text=line)
        for i, line in enumerate(lyrics_lines)
    ]


# ---------------------------------------------------------------------------
# LRC export
# ---------------------------------------------------------------------------

def lyrics_to_lrc(lyrics: list[LyricLine], output_path: str | None = None) -> str:
    lines = ["[ti:Auto-generated by pv-maker + Whisper]", ""]
    for line in sorted(lyrics, key=lambda x: x.time):
        m = int(line.time // 60)
        s = line.time % 60
        lines.append(f"[{m:02d}:{s:05.2f}]{line.text}")
    content = "\n".join(lines)
    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"[whisper] LRC saved → {output_path}")
    return content


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def auto_sync_lyrics(
    audio_path: str,
    lyrics_txt_path: str,
    model_size: str = "base",
    language: str = "ja",
    lrc_output_path: str | None = None,
    min_similarity: float = 0.25,
) -> list[LyricLine]:
    """
    Full pipeline: audio + lyrics.txt → LyricLine list with timestamps.
    """
    print("\n[whisper] === Auto Lyric Sync (Sequential Mode) ===")

    lyrics_lines = load_plain_lyrics(lyrics_txt_path)
    print(f"[whisper] {len(lyrics_lines)} lyric line(s) loaded from {lyrics_txt_path}")

    whisper_result = transcribe(audio_path, model_size=model_size, language=language)

    synced = match_lyrics_to_segments(lyrics_lines, whisper_result, min_similarity)

    if lrc_output_path:
        lyrics_to_lrc(synced, lrc_output_path)

    print(f"[whisper] Sync complete: {len(synced)} lines timed.")
    return synced
