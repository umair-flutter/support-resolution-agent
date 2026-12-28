"""Print evaluation results and save them to eval/report.md and eval/report.json."""
from __future__ import annotations

import json
import platform
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent


def show(v) -> str:
    if isinstance(v, float):
        return f"{v:.4g}" if abs(v) < 1000 else f"{v:,.0f}"
    return str(v)


def write(title: str, result: dict, misses: list, columns: list[str], note: str, shown: int = 25) -> None:
    lines = [f"# {title}", "", f"Run on {date.today()} with Python {platform.python_version()}. "
             "Run `python eval/run_eval.py` to repeat it.", "", note, ""]
    for group, values in result.items():
        lines += [f"## {group.replace('_', ' ').capitalize()}", "", "| Measure | Value |", "| --- | --- |"]
        lines += [f"| {k.replace('_', ' ')} | {show(v)} |" for k, v in values.items()] + [""]
    lines += [f"## Failures ({len(misses)})", ""]
    if misses:
        lines += ["| " + " | ".join(columns) + " |", "|" + " --- |" * len(columns)]
        lines += ["| " + " | ".join(show(c).replace("|", "/").replace("\n", " ") for c in m) + " |" for m in misses[:shown]]
        if len(misses) > shown:
            lines += ["", f"The first {shown} are shown."]
    else:
        lines += ["None on this test set."]
    text = "\n".join(lines) + "\n"
    (HERE / "report.md").write_text(text, encoding="utf-8")
    (HERE / "report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(text.encode("ascii", "replace").decode())
