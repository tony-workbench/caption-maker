import base64
import re
import subprocess
import tempfile
from collections import Counter

import numpy as np

from model import generate


def stamp(t):
    return (
        f"{t // 3600000:02d}:{t // 60000 % 60:02d}:{t // 1000 % 60:02d}.{t % 1000:03d}"
    )


def ms(t):
    a, b, c, d = map(int, re.split("[:,.]", t))
    if b >= 60 or c >= 60:
        raise ValueError("Malformed cue time")
    return ((a * 60 + b) * 60 + c) * 1000 + d


def parse(src):
    out = []
    last = 0
    for part in re.split(
        r"\n\s*\n",
        src.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip(),
    ):
        if part.startswith("WEBVTT") and "-->" not in part:
            continue
        lines = part.splitlines()
        if not lines:
            raise ValueError("Empty captions")
        if sum(line.count("-->") for line in lines) != 1:
            raise ValueError(
                "Expected one timestamp per cue. Separate cues with a blank line."
            )
        if len(lines) > 1 and "-->" in lines[1]:
            lines = lines[1:]
        if "-->" not in lines[0]:
            raise ValueError("Missing timecode")
        l, r = map(str.strip, lines[0].split("-->"))
        if l.count(":") == 1:
            l = "00:" + l
        if r.count(":") == 1:
            r = "00:" + r
        if not all(re.fullmatch(r"\d{2,}:\d{2}:\d{2}[.,]\d{3}", v) for v in (l, r)):
            raise ValueError("Use HH:MM:SS.mmm")
        start, end = ms(l), ms(r)
        if start < last or end <= start or not " ".join(lines[1:]).strip():
            raise ValueError(f"Overlap or empty cue at {l}")
        out.append([start, end, " ".join(lines[1:]).strip()])
        last = end
    if not out:
        raise ValueError("Empty captions")
    return out


def spans(samples, rate=16000):
    size = rate // 50
    frames = samples[: len(samples) // size * size].reshape(-1, size)
    if not len(frames):
        return []
    volume = np.abs(frames.astype(np.float32)).mean(axis=1)
    active = np.flatnonzero(volume > max(150, float(np.percentile(volume, 20)) * 2.5))
    if not len(active):
        return []
    return [
        (int(g[0]) * 20, int(g[-1] + 1) * 20)
        for g in np.split(active, np.flatnonzero(np.diff(active) > 22) + 1)
        if len(g) >= 4
    ]


def audio(encoded):
    raw = base64.b64decode(encoded, validate=True)
    with tempfile.TemporaryFile() as f:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "pipe",
                "-i",
                "pipe:0",
                "-t",
                "1801",
                "-ar",
                "16000",
                "-ac",
                "1",
                "-f",
                "s16le",
                "pipe:1",
            ],
            input=raw,
            check=False,
            stdout=f,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        if proc.returncode:
            raise ValueError("Check media format or use WAV.")
        if f.tell() > 1800 * 32000:
            raise ValueError(
                "Audio exceeds 30 minutes. Split the file before alignment."
            )
        f.seek(0)
        return np.fromfile(f, dtype="<i2")


def protected(s, names):
    return Counter(
        re.findall(r"[-+−]?[$€£¥]?\d+(?:[.,]\d+)*(?:%|kg|km|ml|cm|°C)?", s)
    ), [
        (m.start(), m.group())
        for m in re.finditer(
            "|".join(re.escape(x) for x in sorted(names, key=len, reverse=True)), s
        )
    ] if names else []


def guard(a, b, names):
    def group(s):
        values, people = protected(s, names)
        return values, [
            (
                name,
                protected(
                    s[start : people[j + 1][0] if j + 1 < len(people) else None], []
                )[0],
            )
            for j, (start, name) in enumerate(people)
        ]

    if group(a) != group(b):
        raise ValueError("Protected values or ownership changed: " + a)
    if not b.strip() or any(x in b for x in ["-->", "\n", "<", ">"]):
        raise ValueError("Invalid subtitle text")


def encode(rows, kind):
    def fmt(t):
        return stamp(t).replace(".", "," if kind == "srt" else ".")

    text = (
        ("WEBVTT\n\n" if kind == "vtt" else "")
        + "\n\n".join(
            f"{i}\n{fmt(a)} --> {fmt(b)}\n{v}" for i, (a, b, v) in enumerate(rows, 1)
        )
        + "\n"
    )
    if parse(text) != rows:
        raise ValueError("Subtitle round-trip mismatch")
    return text


def run(d):
    source = d["source"].strip()
    rows = None
    regions = []
    if d.get("media"):
        samples = audio(d["media"])
        regions = spans(samples)
    if "-->" in source:
        rows = parse(source)
        lines = [r[2] for r in rows]
    else:
        lines = [v.strip() for v in source.splitlines() if v.strip()]
        if regions and len(regions) == len(lines):
            rows = [[a, b, v] for (a, b), v in zip(regions, lines)]
    if not lines:
        raise ValueError("Add a transcript")
    if rows:
        delta = int(d.get("offset", 0))
        for row in rows:
            row[0] += delta
            row[1] += delta
            if row[0] < 0:
                raise ValueError("Cue starts before zero")
        if d.get("media"):
            if len(regions) != len(rows):
                raise ValueError(
                    "Speech regions differ from cue count. Split on pauses or verify manually without audio."
                )
            for i, ((a, b), (x, y, _)) in enumerate(zip(regions, rows), 1):
                if y * 16 > len(samples):
                    raise ValueError(f"Check drift at cue {i} · past end of audio")
                if max(abs(a - x), abs(b - y)) > 250:
                    raise ValueError(
                        f"Check drift at cue {i} · detected {stamp(a)} to {stamp(b)}"
                    )
    translated = d.get("translation", "").strip().splitlines()
    if d.get("mode") == "Gemini":
        names = [x.strip() for x in d["names"].split(",") if x.strip()]
        translated = translate(lines, names, d["language"])
    elif not translated:
        translated = lines
    if not isinstance(translated, list) or len(translated) != len(lines):
        raise ValueError("Provide one translation line per cue")
    names = [x.strip() for x in d["names"].split(",") if x.strip()]
    cards = []
    out = []
    for i, (a, b) in enumerate(zip(lines, translated)):
        guard(a, b, names)
        label = "Draft"
        if rows:
            x, y, _ = rows[i]
            label = stamp(x) + " → " + stamp(y)
            out.append([x, y, b])
            if len(b) * 1000 / (y - x) > 21:
                label += " · Fast"
        cards.append([str(i + 1) + " · " + label, a + ("\n" + b if a != b else "")])
    files = {"translation.txt": "\n".join(translated)}
    if rows:
        for ext in ["srt", "vtt"]:
            files["captions." + ext] = encode(out, ext)
    return {
        "cues": out,
        "title": f"{len(lines)} cues" if rows else "Translation draft",
        "summary": (
            "Review timing · "
            + (
                d["language"]
                if d.get("translation", "").strip() or d.get("mode") == "Gemini"
                else "Original text"
            )
            if rows
            else "No matched anchors. Add timed text or one spoken block per line."
        ),
        "cards": cards,
        "files": files,
    }


def translate(lines, names, lang):
    if lang not in ("Chinese", "Spanish", "English"):
        raise ValueError("Unsupported language")
    pattern = re.compile(
        "|".join(
            [re.escape(x) for x in sorted(names, key=len, reverse=True)]
            + [r"[-+−]?[$€£¥]?\d+(?:[.,]\d+)*(?:%|kg|km|ml|cm|°C)?"]
        )
    )
    tokens = {}
    masked = []

    def repl(m):
        key = f"[[K{len(tokens)}]]"
        tokens[key] = m[0]
        return key

    for line in lines:
        if "[[K" in line:
            raise ValueError("Reserved marker in input")
        masked.append(pattern.sub(repl, line))
    result = generate(
        "Translate every line into "
        + lang
        + ". Preserve every [[K...]] marker verbatim in its original line. Markers stand for names, prices or quantities. Return only a flat JSON array of strings, one per input line.",
        masked,
    )
    if not isinstance(result, list) or len(result) != len(lines):
        raise ValueError("Wrong translation count")
    out = []
    for src, line in zip(masked, result):
        if not isinstance(line, str) or sorted(
            re.findall(r"\[\[K\d+\]\]", src)
        ) != sorted(re.findall(r"\[\[K\d+\]\]", line)):
            raise ValueError("Protected marker mismatch. Review manually.")
        out.append(re.sub(r"\[\[K\d+\]\]", lambda m: tokens[m[0]], line))
    return out
