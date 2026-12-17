import json
import subprocess as sp
import tempfile
from pathlib import Path

from engine import encode


def rows(i):
    who = ["Mina", "Liam", "Ana", "Luis", "Alex"][i % 5]
    n = i + 2
    return [
        f"{who} paid ${n}.50 for 2 kits.",
        f"{who} pagó ${n}.50 por 2 kits.",
        f"{who} 买了 2 套，共付 ${n}.50。",
    ]


a = json.loads(Path("anchors.json").read_text())
tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name)
out = {}
for j, l in enumerate(["en", "es", "zh"]):
    ref = []
    pred = [[], [], []]
    for i, (gold, track) in enumerate(a):
        if i % 3 == j:
            continue
        origin = gold[0][0] - 500
        for n, (s, e) in enumerate(gold):
            ref.append([s - origin + i * 30000, e - origin + i * 30000, rows(i)[j]])
            for r in range(3):
                x, y = track[n]
                pred[r].append(
                    [
                        x - origin + i * 30000,
                        y - origin + i * 30000,
                        json.loads(Path(f"trans{r}.json").read_text())[i][j],
                    ]
                )
    (root / "ref.srt").write_text(encode(ref, "srt"))
    for k, pr in enumerate(pred):
        (root / "pred.srt").write_text(encode(pr, "srt"))
        out[l + str(k)] = json.loads(
            sp.check_output(
                ["suber", "-H", "pred.srt", "-R", "ref.srt"]
                + (["-l", l] if l == "zh" else []),
                text=True,
                cwd=root,
            )
        )
print(out)
assert out == json.loads(Path("subscores.json").read_text())
