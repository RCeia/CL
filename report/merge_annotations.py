"""Join two copies of an annotation sheet that were filled in parallel.

Each of us fills one column in our own copy (annotator_1 and annotator_2) with docs/anotar.html. This copies
annotator_1 from the first file and annotator_2 from the second into the sheet in data/annotation, keeps any `final`
labels already there, and prints how many rows still need a `final` label because we disagree.

    python report/merge_annotations.py data/annotation/precision_sheet.csv rodrigo.csv ivan.csv
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def read(path: Path) -> tuple[list[str], list[dict[str, str]], str]:
    text = path.read_text(encoding="utf-8-sig")
    delimiter = ";" if text.split("\n", 1)[0].count(";") >= text.split("\n", 1)[0].count(",") else ","
    reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
    return list(reader.fieldnames or []), list(reader), delimiter


def norm(value: str | None) -> str:
    return "|".join(sorted(v.strip().lower() for v in (value or "").split("|") if v.strip()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sheet", type=Path, help="the sheet in data/annotation that receives both columns")
    parser.add_argument("first", type=Path, help="copy with the annotator_1 column filled")
    parser.add_argument("second", type=Path, help="copy with the annotator_2 column filled")
    args = parser.parse_args()

    header, rows, delimiter = read(args.sheet)
    key = header[0]
    copies = {}
    for column, path in (("annotator_1", args.first), ("annotator_2", args.second)):
        _, other, _ = read(path)
        labels = {row[key]: row for row in other}
        missing = {row[key] for row in rows} - labels.keys()
        if missing:
            raise SystemExit(f"{path} lacks {len(missing)} rows of {args.sheet} (e.g. {sorted(missing)[0]})")
        copies[column] = labels

    for row in rows:
        for column, labels in copies.items():
            other = labels[row[key]]
            if (other.get(column) or "").strip():
                row[column] = other[column]
            note = (other.get("notes") or "").strip()
            if note and note not in (row.get("notes") or ""):
                row["notes"] = "; ".join(n for n in ((row.get("notes") or "").strip(), note) if n)

    with args.sheet.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, delimiter=delimiter)
        writer.writeheader()
        writer.writerows(rows)

    both = [r for r in rows if (r.get("annotator_1") or "").strip() and (r.get("annotator_2") or "").strip()]
    open_disagreements = [r for r in both if norm(r["annotator_1"]) != norm(r["annotator_2"])
                          and not (r.get("final") or "").strip()]
    print(f"{args.sheet}: {len(rows)} rows, {len(both)} labelled by both, "
          f"{len(open_disagreements)} disagreements still without a final label")


if __name__ == "__main__":
    main()
