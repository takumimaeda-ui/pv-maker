"""
whisper_sync.py — Automatic lyric timing using OpenAI Whisper.

Workflow:
  1. Load plain lyrics text (no timestamps)
  2. Run Whisper on the audio to get word/segment timestamps
  3. Match provided lyrics lines to Whisper segments
  4. Return LyricLine list with timestamps
"""

import re
from pathlib import Path
from difflib import SequenceMatcher
from src.lyrics import LyricLine


# ---------------------------------------------------------------------------
# Whisper loading
# ---------------------------------------------------------------------------

def _load_whisper_model(model_size: str = "base"):
    """Load Whisper model. Downloads on first use (~150MB for 'base')."""
    try:
        import whisper
    except ImportError:
        raise ImportError(
            "openai-whisper is not installed.\n"
            "Run: pip install openai-whisper"
        )
    print(f"[whisper] Loading model: {model_size}  (初回はダウンロードあり / downloads on first use)")
    model = whisper.load_model(model_size)
    print(f"[whisper] Model ready.")
    return model


# ---------------------------------------------------------------------------
# Plain lyrics loader
# ---------------------------------------------------------------------------

def load_plain_lyrics(path: str) -> list[str]:
    """
    Load a plain text lyrics file.
    - One lyric line per text line
    - Empty lines / lines starting with # are skipped
    """
    lines = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            lines.append(line)
    return lines


# ---------------------------------------------------------------------------
# Whisper transcription
# ---------------------------------------------------------------------------

def transcribe(audio_path: str, model_size: str = "base", language: str = "ja") -> list[dict]:
    """
    Run Whisper and return segments list.
    Each segment: {"start": float, "end": float, "text": str}
    """
    model = _load_whisper_model(model_size)
    print(f"[whisper] Transcribing: {audio_path}  (language={language})")

    result = model.transcribe(
        audio_path,
        language=language,
        word_timestamps=True,
        verbose=False,
    )

    segments = []
    for seg in result.get("segments", []):
        text = seg.get("text", "").strip()
        if text:
            segments.append({
                "start": seg["start"],
                "end":   seg["end"],
                "text":  text,
            })

    print(f"[whisper] Detected {len(segments)} segment(s)")
    return segments


# ---------------------------------------------------------------------------
# Text normalization for matching
# ---------------------------------------------------------------------------

def _normalize(text: str) -> str:
    """Strip spaces, punctuation for loose matching."""
    text = text.lower()
    # Remove common punctuation
    text = re.sub(r"[、。「」『』！？!?,\.\s]", "", text)
    return text


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


# ---------------------------------------------------------------------------
# Lyric ↔ Whisper segment matching
# ---------------------------------------------------------------------------

def match_lyrics_to_segments(
    lyrics_lines: list[str],
    segments: list[dict],
    min_similarity: float = 0.3,
) -> list[LyricLine]:
    """
    Align lyrics_lines with Whisper segments using fuzzy text matching.

    Strategy:
    - For each lyric line, find the best matching Whisper segment
    - Assign that segment's start time to the lyric line
    - Fall back to evenly spaced timing if matching confidence is low
    """
    if not segments:
        print("[whisper] No segments detected — using evenly spaced fallback timing.")
        return _fallback_timing(lyrics_lines, total_duration=None)

    total_duration = segments[-1]["end"]
    result: list[LyricLine] = []

    # Build a flat list of (start, text) from segments for greedy matching
    seg_pool = [(s["start"], s["end"], s["text"]) for s in segments]
    used_indices: set[int] = set()

    for lyric in lyrics_lines:
        best_idx = -1
        best_score = -1.0

        for i, (start, end, seg_text) in enumerate(seg_pool):
            if i in used_indices:
                continue
            score = _similarity(lyric, seg_text)
            if score > best_score:
                best_score = score
                best_idx = i

        if best_idx >= 0 and best_score >= min_similarity:
            used_indices.add(best_idx)
            t = seg_pool[best_idx][0]
            print(f"[whisper] ✔ '{lyric[:20]}' → {t:.2f}s  (score={best_score:.2f})")
        else:
            # Fallback: estimate position proportionally
            pos = len(result) / max(len(lyrics_lines) - 1, 1)
            t = pos * total_duration
            print(f"[whisper] ~ '{lyric[:20]}' → {t:.2f}s  (estimated, score={best_score:.2f})")

        result.append(LyricLine(time=t, text=lyric))

    result.sort(key=lambda x: x.time)
    return result


def _fallback_timing(lyrics_lines: list[str], total_duration: float | None) -> list[LyricLine]:
    """Evenly space lyric lines when Whisper produces no output."""
    duration = total_duration or 180.0
    n = len(lyrics_lines)
    result = []
    for i, line in enumerate(lyrics_lines):
        t = (i / max(n - 1, 1)) * duration * 0.9  # end at 90% of song
        result.append(LyricLine(time=t, text=line))
    return result


# ---------------------------------------------------------------------------
# LRC export
# ---------------------------------------------------------------------------

def lyrics_to_lrc(lyrics: list[LyricLine], output_path: str | None = None) -> str:
    """Convert LyricLine list to LRC string, optionally write to file."""
    lines = ["[ti:Auto-generated by pv-maker + Whisper]", ""]
    for line in sorted(lyrics, key=lambda x: x.time):
        minutes = int(line.time // 60)
        seconds = line.time % 60
        timestamp = f"[{minutes:02d}:{seconds:06.3f}]"
        timestamp = timestamp.replace(".", ".")  # ensure dot separator
        # LRC uses [mm:ss.xx] (2 decimal places)
        m = int(line.time // 60)
        s = line.time % 60
        lrc_line = f"[{m:02d}:{s:05.2f}]{line.text}"
        lines.append(lrc_line)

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
    min_similarity: float = 0.3,
) -> list[LyricLine]:
    """
    Full pipeline:
      audio + lyrics.txt → LyricLine list with timestamps

    Args:
        audio_path:       Path to MP3/WAV
        lyrics_txt_path:  Plain text lyrics (one line per lyric line)
        model_size:       Whisper model ('tiny','base','small','medium','large')
        language:         Language code ('ja', 'en', etc.)
        lrc_output_path:  If set, save generated LRC to this path
        min_similarity:   Minimum fuzzy match score to accept (0-1)

    Returns:
        List of LyricLine with auto-detected timestamps
    """
    print("\n[whisper] === Auto Lyric Sync ===")

    # 1. Load plain lyrics
    lyrics_lines = load_plain_lyrics(lyrics_txt_path)
    print(f"[whisper] Loaded {len(lyrics_lines)} lyric line(s) from {lyrics_txt_path}")

    # 2. Transcribe
    segments = transcribe(audio_path, model_size=model_size, language=language)

    # 3. Match
    synced = match_lyrics_to_segments(lyrics_lines, segments, min_similarity)

    # 4. Optionally save LRC
    if lrc_output_path:
        lyrics_to_lrc(synced, lrc_output_path)

    print(f"[whisper] Sync complete: {len(synced)} lines matched.")
    return synced
