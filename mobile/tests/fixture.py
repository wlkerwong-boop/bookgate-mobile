"""Generate a tiny original EPUB with a title, two spine docs and a skipped cover."""
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

PARAGRAPHS = [
    "The library opened at dawn. Readers did not wait outside because the doors were already open. "
    "A librarian recorded 12 new books in the register and checked every title against the delivery note.",
    "One reader asked how to keep track of a difficult chapter. The librarian suggested writing one "
    "clear question, returning to the text, and recording exactly where the answer could be found.",
]
ENGLISH = "The library received 12 new books. The books are still in their boxes."
CHINESE = "图书馆收到了12本新书。这些书还在原来的箱子里。"


def write_epub(path, language="en"):
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", "application/epub+zip", ZIP_STORED)
        archive.writestr("META-INF/container.xml", """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>""")
        archive.writestr("OPS/book.opf", f"""<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Library notes</dc:title><dc:language>{language}</dc:language>
<dc:identifier id="uid">urn:bookgate:library-notes</dc:identifier></metadata><manifest>
<item id="toc" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
<item id="one" href="one.xhtml" media-type="application/xhtml+xml"/>
<item id="two" href="two.xhtml" media-type="application/xhtml+xml"/>
</manifest><spine toc="toc"><itemref idref="two"/><itemref idref="one"/></spine></package>""")
        if language == "zh":
            names = [("two", "阅读问题"), ("one", "开门的图书馆")]
            content = [CHINESE, (
                "早晨，图书馆门一打开，读者便走进阅览室。管理员把新书按题材摆在同一张长桌上，"
                "请大家浏览封底和目录。临近中午，小组开始讨论怎样记录难读的章节。"
                "有位读者提议，先写下一个清楚的问题，回到原文中找一条证据，再记下证据所在的页码。"
                "另一个人补充说，遇到意见不一致时，可以把各自理解都留在同一页，下一次聚会再讨论。"
                "闭馆前，大家把一周的计划写在留言板上，并轮流确认下一场讨论的时间。"
            )]
        else:
            names = [("two", "Reading questions"), ("one", "The open library")]
            content = [ENGLISH, *PARAGRAPHS]
        points = "".join(
            f'<navPoint id="{key}" playOrder="{order}"><navLabel><text>{title}</text></navLabel>'
            f'<content src="{key}.xhtml"/></navPoint>'
            for order, (key, title) in enumerate(names, 1)
        )
        archive.writestr("OPS/toc.ncx", '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
                         f'<head/><docTitle><text>Library notes</text></docTitle><navMap>{points}</navMap></ncx>')
        for key, title in reversed(names):
            body = "".join(f"<p>{p}</p>" for p in content)
            archive.writestr(f"OPS/{key}.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml">'
                             f'<head><title>{title}</title></head><body><h1>{title}</h1>{body}</body></html>')


if __name__ == "__main__":
    write_epub(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "en")
