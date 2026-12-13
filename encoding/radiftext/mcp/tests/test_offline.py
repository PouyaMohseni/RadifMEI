"""The tools that need no account: knowledge, checking, and the page analysis on a drawn staff."""
import io

import numpy as np
from PIL import Image, ImageDraw

from radif_mcp import encoding, knowledge, server
from radif_mcp.pages import Page


def test_tools_listed():
    import asyncio
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"get_system", "search_conventions", "check_radiftext", "replace_system", "get_learned"} <= names


def test_conventions_and_search():
    c = knowledge.signs("Maroufi 1963")
    assert c["edition"] == "Maroufi 1963" and any(s["abbr"] == "tk" and s["example_images"] for s in c["signs"])
    assert knowledge.search("circle", "Maroufi 1963")[0]["abbr"] in {"tk", "dbz"}
    assert knowledge.resolve("Pirniakan 2011") == "Pirniakan 2001"
    assert "[riz]" in knowledge.encode("cp.riz")
    assert knowledge.encode("x.echo").startswith("no RadifText name")


def test_guides_and_learned():
    assert knowledge.guide("Talai 1995").startswith("# Talai 1995")
    assert "Lessons" in knowledge.learned()


def test_check_and_systems():
    rt = "book: Maroufi 1963\nclef: G\nkey: Bb4\n\nC4 D4 E4\nF4 [riz] G4 ||\n"
    assert encoding.check(rt)["ok"]
    assert not encoding.check(rt.replace("[riz]", "[zz]"))["ok"]
    sy = encoding.systems(rt)
    assert [s["system"] for s in sy] == [1, 2] and sy[1]["key"] == "Bb4"
    assert encoding.replace_system(rt, 1, "C4 C4 C4").split("\n")[4] == "C4 C4 C4"


def test_page_finds_drawn_staves():
    im = Image.new("L", (1500, 900), 230)
    d = ImageDraw.Draw(im)
    for top in (150, 450, 750):
        for j in range(5):
            d.line([(120, top + 14 * j), (1400, top + 14 * j)], fill=20, width=2)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    pg = Page(buf.getvalue())
    assert len(pg.staves) == 3
    desc = pg.describe()
    assert abs(desc[1]["lines_y"][0] - 450) <= 4 and abs(desc[1]["staff_starts_x"] - 120) <= 15


def test_reading_tools_listed():
    import asyncio
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"list_to_read", "get_reading_task", "set_headers", "write_line", "save_reading"} <= names


def test_writing_a_first_reading():
    rt = "book: Payvar 1996\ndastgah: Segah\ngusheh: Daramad\npage: 341\nclef: G\n\n"
    rt = encoding.with_headers(rt, key="Bk4 Ek5", time=None)
    assert "key: Bk4 Ek5" in rt and "time:" not in rt
    rt = encoding.put_line(rt, 1, "C4 D4 |", "341")
    rt = encoding.put_line(rt, 2, "E4 F4 ||", "342")
    assert [s["page"] for s in encoding.systems(rt)] == ["341", "342"] and "\npage: 342\nE4 F4 ||" in rt
    rt = encoding.put_line(rt, 1, "C4 C4 |", "341")  # replaced in place
    assert encoding.systems(rt)[0]["text"] == "C4 C4 |" and encoding.check(rt)["ok"]
    try:
        encoding.put_line(rt, 4, "G4", "342")
        assert False, "out of order"
    except ValueError:
        pass
    whole = encoding.reading("book: Payvar 1996\nclef: G\nkey:\n\n", ["C4 |", "D4 |", "E4 ||"], ["90", "90", "91"])
    assert whole == "book: Payvar 1996\nclef: G\nkey:\npage: 90\n\nC4 |\nD4 |\npage: 91\nE4 ||\n"
