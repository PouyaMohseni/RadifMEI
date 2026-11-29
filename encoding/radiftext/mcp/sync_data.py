"""Gather what the MCP server serves into data/ (run again whenever any of it changes):

- conventions.json and its glyph images, and the user's per-sign example crops (dataset/<sign>/(<Edition>).jpg);
- each book's reading guide (radif-omr tools/llm/books/*.md);
- the lessons learned from proofreading: in general (Radif_learned.md) and per book (<book>/publication_learned.md),
  each with its interpretation.

    python3 sync_data.py [--omr ~/Desktop/DDMAL/radif-omr] [--run "~/Downloads/New Run"]
"""
import argparse
import json
import pathlib
import re
import shutil

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE / "data"
LEARNED_BOOKS = {"pirniakan": "Pirniakan 2001", "talai": "Talai 1995", "during2006": "During 2006", "during": "During 1995",
                 "maroufi": "Maroufi 1963", "shahnazi": "Pirniakan 2011", "payvar": "Payvar 1996", "lashgari": "Lashgari 2003",
                 "davami": "Fereydouni 2004", "vohdani": "Vohdani 1997", "mehrani": "Mehrani 2001", "tajvidi": "Tajvidi 1991",
                 "saba": "Saba 1981", "ghafouri": "Ghafouri 2004", "hormozi": "Ebrahimi and Samadpour 1998",
                 "solhi": "Hedayat 2013", "massoudieh": "Massoudieh 1985"}


def slug(edition: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", edition.lower()).strip("-")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--omr", default=str(pathlib.Path.home() / "Desktop/DDMAL/radif-omr"))
    ap.add_argument("--run", default=str(pathlib.Path.home() / "Downloads/New Run"))
    a = ap.parse_args()
    omr, run = pathlib.Path(a.omr).expanduser(), pathlib.Path(a.run).expanduser()
    if DATA.exists():
        shutil.rmtree(DATA)
    (DATA / "guides").mkdir(parents=True)
    (DATA / "learned").mkdir()
    (DATA / "examples").mkdir()

    shutil.copy(run / "conventions/conventions.json", DATA / "conventions.json")
    shutil.copytree(run / "conventions/glyphs", DATA / "glyphs")
    n = 0
    for f in (run / "dataset").glob("*/*.jpg"):  # dataset/<abbr>/(<Edition>).jpg, (<Edition>a).jpg, (<Edition>)_02.jpg
        m = re.match(r"\((.+?\d{4})([a-z]?)\)(?:_(\d+))?\.jpg$", f.name)
        if not m:
            continue
        ed, variant = m.group(1), m.group(2) or (m.group(3) or "")
        d = DATA / "examples" / slug(ed)
        d.mkdir(exist_ok=True)
        shutil.copy(f, d / f"{f.parent.name}{'-' + variant if variant else ''}.jpg")  # e.g. tk-a.jpg, tkr-02.jpg
        n += 1

    shutil.copy(omr / "tools/llm/prompt.md", DATA / "guides" / "_notation.md")  # the notation shared by every book
    guides = {}
    for f in sorted((omr / "tools/llm/books").glob("*.md")):
        first = f.read_text().split("\n", 1)[0]
        m = re.match(r"#\s*(.+?\d{4})\b", first)
        if m:
            guides[m.group(1)] = f.name
            shutil.copy(f, DATA / "guides" / f.name)
    learned = {"general": []}
    for name in ("Radif_learned.md", "Radif_learned.interpretation.md"):
        if (omr / "work/proof" / name).exists():
            shutil.copy(omr / "work/proof" / name, DATA / "learned" / name)
            learned["general"].append(name)
    for d, ed in LEARNED_BOOKS.items():
        for name in ("publication_learned.md", "publication_learned.interpretation.md"):
            src = omr / "work/proof" / d / name
            if src.exists():
                dst = f"{slug(ed)}.{name.replace('publication_learned', 'learned')}"
                shutil.copy(src, DATA / "learned" / dst)
                learned.setdefault(ed, []).append(dst)
    (DATA / "index.json").write_text(json.dumps({"guides": guides, "learned": learned,
                                                 "aliases": {"Pirniakan 2011": "Pirniakan 2001"}}, indent=1, ensure_ascii=False))
    print(f"{n} example crops, {len(guides)} guides, {sum(len(v) for v in learned.values())} learned files -> {DATA}")


if __name__ == "__main__":
    main()
