"""
Urdu Story Voice Generator (100% free, uses Microsoft Edge neural voices)

SETUP (one time):
    pip install edge-tts
    (Optional but recommended) install ffmpeg -> gives natural pauses + clean mp3

USE:
    python generate_urdu_story.py                 # reads script.txt -> story_urdu.mp3
    python generate_urdu_story.py my_story.txt    # use another text file
    python generate_urdu_story.py --voices        # list all Urdu voices

IMPORTANT: script.txt must be written in URDU SCRIPT (اردو), not Roman Urdu.
The Urdu voices read Urdu script perfectly; Roman Urdu gets read like English.
"""

import asyncio
import os
import re
import shutil
import subprocess
import sys
import tempfile

import edge_tts

# ----------------------------- SETTINGS -----------------------------
INPUT_FILE = "script.txt"
OUTPUT_FILE = "story_urdu.mp3"

# Best free Urdu voices:
#   "ur-PK-AsadNeural"   -> Pakistani male  (deep, good for storytelling)
#   "ur-PK-UzmaNeural"   -> Pakistani female
#   "ur-IN-SalmanNeural" -> Indian-Urdu male
#   "ur-IN-GulNeural"    -> Indian-Urdu female
VOICE = "ur-PK-AsadNeural"
BACKUP_VOICE = "ur-IN-SalmanNeural"   # used only if main voice keeps failing

RATE = "-13%"        # slower = more storytelling feel (try -5% to -15%)
PITCH = "-2Hz"      # try -3Hz for deeper voice
VOLUME = "+0%"

PARAGRAPH_PAUSE = 0.7   # seconds of silence between paragraphs
MAX_CHARS = 500         # max characters per request (shorter = more reliable)
CONCURRENCY = 3         # how many parts are generated at the same time
RETRIES = 4             # retry count when internet/server hiccups
# --------------------------------------------------------------------

PAUSE_RE = re.compile(r"\[pause(?:\s+([0-9]+(?:\.[0-9]+)?))?\]", re.IGNORECASE)
SENTENCE_END = "۔؟!?.…"
CLOSING_QUOTES = "”’\"')»"


def normalize(text: str) -> str:
    """Clean spacing and make sure the paragraph ends with proper punctuation."""
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([۔؟!،,:;])", r"\1", text)       # no space before punctuation
    text = text.replace("?", "؟").replace(",", "،")       # Urdu question mark / comma
    if text:
        core = text.rstrip(CLOSING_QUOTES)
        if core and core[-1] not in SENTENCE_END:
            text = core + "۔" + text[len(core):]
    return text


def parse_script(raw: str):
    """
    Returns a list of ("text", str) and ("pause", seconds).
    - '# ...' lines are notes (ignored)
    - '[Scene ...]' lines are labels (ignored)
    - '[pause 1.5]' adds silence
    - blank line = new paragraph
    """
    items = []
    buf = []

    def flush():
        if buf:
            text = normalize(" ".join(buf))
            buf.clear()
            if text:
                items.append(("text", text))
                items.append(("pause", PARAGRAPH_PAUSE))

    for line in raw.splitlines():
        s = line.strip()
        if not s:
            flush()
            continue
        if s.startswith("#"):
            continue
        m = PAUSE_RE.fullmatch(s)
        if m:
            flush()
            items.append(("pause", float(m.group(1) or 1.0)))
            continue
        if re.fullmatch(r"\[.*\]", s):      # scene labels
            flush()
            continue
        buf.append(s)
    flush()
    return items


def split_text(text: str, max_chars: int = MAX_CHARS):
    """Split a paragraph at sentence ends so each request stays small."""
    sentences = re.split(r"(?<=[۔؟!?])\s+", text)
    parts, current = [], ""
    for sent in sentences:
        if current and len(current) + len(sent) + 1 > max_chars:
            parts.append(current)
            current = sent
        else:
            current = f"{current} {sent}".strip()
    if current:
        parts.append(current)
    return parts


async def synth(text: str, path: str):
    """Generate one audio part with retries and a backup voice."""
    last_error = None
    for voice in (VOICE, BACKUP_VOICE):
        for attempt in range(1, RETRIES + 1):
            try:
                communicate = edge_tts.Communicate(
                    text=text, voice=voice, rate=RATE, pitch=PITCH, volume=VOLUME
                )
                await communicate.save(path)
                if os.path.exists(path) and os.path.getsize(path) > 0:
                    if voice != VOICE:
                        print(f"  (note: used backup voice {voice} for one part)")
                    return
            except Exception as e:  # network / server problem
                last_error = e
                await asyncio.sleep(1.5 * attempt)
    raise RuntimeError(f"Could not generate audio for: {text[:40]}... ({last_error})")


def merge(sequence, output_path: str, tmp: str):
    """Join audio parts + silences into one mp3."""
    audio_files = [p for kind, p in sequence if kind == "audio"]
    ffmpeg = shutil.which("ffmpeg")

    if not ffmpeg:
        print("ffmpeg not found -> joining without pauses. "
              "Install ffmpeg for natural pauses (https://ffmpeg.org).")
        with open(output_path, "wb") as out:
            for p in audio_files:
                with open(p, "rb") as f:
                    out.write(f.read())
        return

    silence_cache = {}
    entries = []
    for kind, value in sequence:
        if kind == "audio":
            entries.append(value)
        else:
            if value not in silence_cache:
                sp = os.path.join(tmp, f"silence_{len(silence_cache)}.mp3")
                subprocess.run(
                    [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi",
                     "-i", "anullsrc=r=24000:cl=mono", "-t", str(value),
                     "-c:a", "libmp3lame", "-b:a", "48k", sp],
                    check=True,
                )
                silence_cache[value] = sp
            entries.append(silence_cache[value])

    list_path = os.path.join(tmp, "list.txt")
    with open(list_path, "w", encoding="utf-8") as f:
        for p in entries:
            safe = p.replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{safe}'\n")

    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", list_path, "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100",
         output_path],
        check=True,
    )


async def list_urdu_voices():
    voices = await edge_tts.list_voices()
    for v in voices:
        if v["Locale"].lower().startswith("ur-"):
            print(f'{v["ShortName"]:22} {v["Gender"]}')


async def generate(input_path: str = INPUT_FILE, output_path: str = OUTPUT_FILE):
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Could not find '{input_path}'. Put it next to this script.")

    with open(input_path, "r", encoding="utf-8") as f:
        raw = f.read()

    items = parse_script(raw)
    if not any(kind == "text" for kind, _ in items):
        raise ValueError("No spoken text found in the script file.")

    spoken = " ".join(v for k, v in items if k == "text")
    latin = len(re.findall(r"[A-Za-z]", spoken))
    urdu = len(re.findall(r"[\u0600-\u06FF]", spoken))
    if latin > urdu * 0.2:
        print("WARNING: Your text contains a lot of English letters (Roman Urdu). "
              "The Urdu voice needs Urdu script (اردو) to pronounce correctly.\n")

    with tempfile.TemporaryDirectory() as tmp:
        sequence, jobs, n = [], [], 0
        for kind, value in items:
            if kind == "text":
                for part in split_text(value):
                    n += 1
                    path = os.path.join(tmp, f"part_{n:04d}.mp3")
                    sequence.append(("audio", path))
                    jobs.append((part, path))
            else:
                sequence.append(("pause", value))

        print(f"Generating {len(jobs)} audio parts with voice {VOICE} ...")
        sem = asyncio.Semaphore(CONCURRENCY)
        done = 0

        async def run(text, path):
            nonlocal done
            async with sem:
                await synth(text, path)
            done += 1
            print(f"  {done}/{len(jobs)} done")

        await asyncio.gather(*(run(t, p) for t, p in jobs))

        print("Joining parts ...")
        merge(sequence, output_path, tmp)

    print(f"\nDone! Saved: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--voices":
        asyncio.run(list_urdu_voices())
    else:
        src = sys.argv[1] if len(sys.argv) > 1 else INPUT_FILE
        asyncio.run(generate(src))
