"""Copy our answers from the annotation .md files into the precision sheet or the mixed-question audit sheet.

Each of us answered `resposta: 1` or `resposta: 0` for the facts listed in our own file (anotacao_Rodrigo.md is
annotator_1, anotacao_Ivan.md is annotator_2). The script fills those two columns, prints the facts we disagree on,
and with --final records the label we agreed on together for each of them.

    python report/import_md_annotation.py ../anotacao/anotacao_Rodrigo.md ../anotacao/anotacao_Ivan.md
    python report/import_md_annotation.py ../anotacao/anotacao_Rodrigo.md ../anotacao/anotacao_Ivan.md --final P024=1,P101=0
    python report/import_md_annotation.py ../anotacao/auditoria_Rodrigo.md ../anotacao/auditoria_Ivan.md

Codes P### belong to data/annotation/precision_sheet.csv (only the 60 facts in precision_subset.json), codes A### to
data/annotation/mixed_audit_sheet.csv. Answers the copies leave empty are left empty, so a part done is scored alone.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANNOTATION = ROOT / "data" / "annotation"
SHEETS = {"P": ANNOTATION / "precision_sheet.csv", "A": ANNOTATION / "mixed_audit_sheet.csv"}
SUBSET = ANNOTATION / "precision_subset.json"
ANSWER = re.compile(r"^\s*[-*]?\s*`?\[([PA]\d{3})\]`?[^\n]*?resposta:[ \t]*([^\s(]*)[ \t]*(?:\((.*)\))?", re.M)
YES, NO = {"1", "sim", "s", "yes", "y"}, {"0", "nao", "não", "n", "no"}


def answers(path: Path, items: set[str]) -> tuple[dict[str, str], dict[str, str]]:
    labels, notes = {}, {}
    for item, value, note in ANSWER.findall(path.read_text(encoding="utf-8-sig")):
        value = value.strip().strip("*`").lower()
        if item not in items:
            raise SystemExit(f"{path.name}: {item} is not one of the facts we were given")
        if value in YES:
            labels[item] = "1"
        elif value in NO:
            labels[item] = "0"
        elif value:
            raise SystemExit(f"{path.name}: {item} has answer {value!r}; write 1 or 0")
        if note.strip():
            notes[item] = note.strip()
    missing = sorted(items - labels.keys())
    if missing:
        print(f"{path.name}: {len(missing)} items without an answer ({', '.join(missing[:8])}...)")
    return labels, notes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("first", type=Path, help="annotator_1's file (Rodrigo)")
    parser.add_argument("second", type=Path, help="annotator_2's file (Ivan)")
    parser.add_argument("--final", default="", help="labels we agreed on for disagreements, e.g. P024=1,P101=0")
    args = parser.parse_args()

    codes = {m.group(1)[0] for m in ANSWER.finditer(args.first.read_text(encoding="utf-8-sig"))}
    if len(codes) != 1:
        raise SystemExit(f"{args.first.name}: expected only P### or only A### codes, found {sorted(codes)}")
    kind = codes.pop()
    sheet = SHEETS[kind]
    text = sheet.read_text(encoding="utf-8-sig")
    reader = csv.DictReader(text.splitlines(), delimiter=";")
    header, rows = list(reader.fieldnames or []), list(reader)
    items = (set(json.loads(SUBSET.read_text(encoding="utf-8"))["items"]) if kind == "P"
             else {row["item"] for row in rows})
    first, first_notes = answers(args.first, items)
    second, second_notes = answers(args.second, items)
    finals = dict(pair.split("=") for pair in args.final.replace(" ", "").split(",") if pair)

    disagreements, notes = [], {}
    for row in rows:
        item = row["item"]
        if item not in items:
            continue
        row["annotator_1"], row["annotator_2"] = first.get(item, ""), second.get(item, "")
        if not (row["annotator_1"] or row["annotator_2"]):
            row["final"] = ""
        row["notes"] = ""  # we keep only the 0/1 labels in the sheet; the notes are shown below for disagreements
        notes[item] = "; ".join(f"{who}: {found[item]}" for who, found in (("R", first_notes), ("I", second_notes))
                                if item in found)
        if item in finals:
            if finals[item] not in ("0", "1"):
                raise SystemExit(f"--final {item}={finals[item]}: use 1 or 0")
            row["final"] = finals[item]
        if row["annotator_1"] and row["annotator_2"] and row["annotator_1"] != row["annotator_2"]:
            disagreements.append(row)

    with sheet.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)

    both = sum(1 for row in rows if row["item"] in items and row["annotator_1"] and row["annotator_2"])
    print(f"{sheet.relative_to(ROOT)}: {both} of {len(items)} items answered by both, {len(disagreements)} disagreements")
    for row in disagreements:
        state = f"final = {row['final']}" if row.get("final") else "NO FINAL YET"
        print(f"\n[{row['item']}] {row['title']} ({row['year']}) - {row['statement']}"
              f"\n  Rodrigo {row['annotator_1']}, Ivan {row['annotator_2']}; {state}"
              + (f"\n  notes: {notes[row['item']]}" if notes.get(row["item"]) else ""))


if __name__ == "__main__":
    main()
