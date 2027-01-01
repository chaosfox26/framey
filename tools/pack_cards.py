"""Makes starters/cards.jsonl, the one file that an installed Framey reads its cards from.

    python3 -B tools/pack_cards.py    after a change to a card in starters/, then commit both

A card is one readable file in starters/, and a second one if it has a Python part. Its row in
starters/index.json says what it is called and shows. Older versions of Framey refuse a download
with more than 500 files, so what people download has all cards in one. A Framey that runs from a
git checkout calls pack() itself: there a changed card is seen without this.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import fy_starters  # noqa: E402

INDEX = "index.json"


def pack(folder):
    """The bytes of the one file: a line for each card, in the order of the index."""
    names = {pathlib.PurePath(fy_starters.FILE).name, INDEX}
    ids, lines = set(), []
    for row in json.loads((folder / INDEX).read_text(encoding="utf-8")):
        card = row["id"]
        if not fy_starters.ID.fullmatch(card):
            raise ValueError("%s cannot be the id of a card: a to z, 0 to 9 and - only" % card)
        if card in ids:
            raise ValueError("%s is in %s twice" % (card, INDEX))
        ids.add(card)
        own = {fy_starters.SCRIPT: card + ".js", fy_starters.PROGRAM: card + ".py"}
        code = {
            name: (folder / file).read_bytes().decode("utf-8")
            for name, file in own.items()
            if (folder / file).is_file()
        }
        if fy_starters.SCRIPT not in code:
            raise ValueError("%s has a row in %s, but there is no %s.js" % (card, INDEX, card))
        names |= {own[name] for name in code}
        lines.append(json.dumps({**row, "code": code}, ensure_ascii=False) + "\n")
    strays = sorted(f.name for f in folder.iterdir() if f.is_file() and f.name not in names)
    if strays:
        raise ValueError("no row in %s for %s" % (INDEX, ", ".join(strays)))
    return "".join(lines).encode("utf-8")


def main():
    try:
        data = pack(ROOT / fy_starters.FOLDER)
    except ValueError as error:
        sys.exit("Nothing was changed: %s" % error)
    (ROOT / fy_starters.FILE).write_bytes(data)
    print("%s: %d cards" % (fy_starters.FILE, data.count(b"\n")))


if __name__ == "__main__":
    main()
