import json
import sys
import wave
from pathlib import Path

import numpy as np
from engine import encode, guard, parse, run, spans


def main():
    folder = Path(__file__).parent
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    timings = json.loads((folder / "anchors.json").read_text()) if base is None else []
    errors = []
    count = 0
    failed = 0
    for i in range(60):
        if base:
            with wave.open(str(base / f"{i}.wav")) as f:
                x = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16)
            rng = np.random.default_rng(i)
            y = np.concatenate([np.zeros(8000), x, np.zeros(8000)]).astype(np.int16)
            if i % 4 == 1:
                y += rng.integers(-100, 101, size=len(y), dtype=np.int16)
            if i % 4 == 2:
                y = np.concatenate([y, np.zeros(16000, dtype=np.int16), y])
            if i % 5 == 0:
                y = np.concatenate([np.zeros(601 * 16000, dtype=np.int16), y])
            expected = [
                (
                    500 + (601000 if i % 5 == 0 else 0),
                    500 + (601000 if i % 5 == 0 else 0) + int(len(x) / 16),
                )
            ]
            if i % 4 == 2:
                expected.append(tuple(a + 2000 + int(len(x) / 16) for a in expected[0]))
            regions = spans(y)
            timings.append([expected, regions])
        gold, actual = timings[i]
        if len(gold) != len(actual):
            failed += 1
            continue
        errors.extend(
            abs(x - y) for pair, ref in zip(actual, gold) for x, y in zip(pair, ref)
        )
        for r in range(3):
            triplet = json.loads((folder / f"trans{r}.json").read_text())[i]
            for j in range(3):
                if j == i % 3:
                    continue
                source = triplet[i % 3]
                target = triplet[j]
                guard(source, target, [["Mina", "Liam", "Ana", "Luis", "Alex"][i % 5]])
                assert f"${i + 2}.50" in target
                rows = [[a, b, target] for a, b in actual]
                for ext in ["vtt", "srt"]:
                    assert parse(encode(rows, ext)) == rows
                count += 1
    if base:
        (folder / "anchors.json").write_text(json.dumps(timings))
    for a, b in [
        ("Mina $19 Luis $12", "Mina $12 Luis $19"),
        ("Mina $19.50", "Mina $195"),
    ]:
        try:
            guard(a, b, ["Mina", "Luis"])
        except ValueError:
            pass
        else:
            raise AssertionError()
    for i in range(12):
        assert len(run({"source": f"No audio {i}", "names": ""})["files"]) == 1
    try:
        parse("00:00:01,000 --> 00:00:02,000\nA\n\n00:00:01,700 --> 00:00:03,000\nB")
    except ValueError:
        pass
    else:
        raise AssertionError()
    for j in range(3):
        cue = [
            [
                12400,
                15600,
                [
                    "Mina paid $19.50 for 2 kits.",
                    "Mina pagó $19.50 por 2 kits.",
                    "Mina 买了 2 套，共付 $19.50。",
                ][j],
            ]
        ]
        for fmt in ["srt", "vtt"]:
            assert parse(encode(cue, fmt)) == cue
    print(
        json.dumps(
            {
                "tracks": count,
                "unmatched_sources": failed,
                "p95_ms": float(np.percentile(errors, 95)),
                "max_ms": max(errors),
            }
        )
    )


if __name__ == "__main__":
    main()
