#!/usr/bin/env python3
"""Convert project's CAHIER_DES_CHARGES.md to DOCX using python-docx (no pandoc)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


def _set_cell_shading(cell, fill: str) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    tc_pr.append(shading)


def _add_paragraph_with_inline(doc: Document, text: str, style: str | None = None) -> None:
    """Split **bold** and `mono` into runs."""
    p = doc.add_paragraph(style=style)
    if not text.strip():
        return
    # Split on ** segments
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            run = p.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            run = p.add_run(part[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(10)
        else:
            p.add_run(part)


def _is_table_row(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.endswith("|") and "|" in s[1:-1]


def _is_table_sep(line: str) -> bool:
    s = line.strip().strip("|")
    if not s:
        return False
    cells = [c.strip() for c in s.split("|")]
    return all(re.match(r"^:?-+:?$", c) for c in cells if c)


def _parse_table_row(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [c.strip() for c in inner.split("|")]


def convert_md_to_docx(md_path: Path, out_path: Path) -> None:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    i = 0
    in_code = False
    code_buf: list[str] = []

    while i < len(lines):
        line = lines[i]

        if in_code:
            if line.strip().startswith("```"):
                in_code = False
                block = "\n".join(code_buf)
                p = doc.add_paragraph()
                run = p.add_run(block)
                run.font.name = "Consolas"
                run.font.size = Pt(9)
                p.paragraph_format.left_indent = Pt(18)
                p.paragraph_format.space_after = Pt(6)
                code_buf = []
                i += 1
                continue
            code_buf.append(line)
            i += 1
            continue

        if line.strip().startswith("```"):
            in_code = True
            code_buf = []
            i += 1
            continue

        if re.match(r"^#{1,3}\s+", line):
            level = len(line) - len(line.lstrip("#"))
            title = line.lstrip("#").strip()
            if level == 1:
                doc.add_heading(title, level=0)
            elif level == 2:
                doc.add_heading(title, level=1)
            else:
                doc.add_heading(title, level=2)
            i += 1
            continue

        if line.strip() == "---":
            doc.add_paragraph()
            p = doc.add_paragraph()
            p.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
            run = p.add_run("— — —")
            run.italic = True
            i += 1
            continue

        if _is_table_row(line) and i + 1 < len(lines) and _is_table_sep(lines[i + 1]):
            headers = _parse_table_row(line)
            i += 2  # skip separator
            rows: list[list[str]] = []
            while i < len(lines) and _is_table_row(lines[i]):
                rows.append(_parse_table_row(lines[i]))
                i += 1
            if not headers:
                continue
            table = doc.add_table(rows=1 + len(rows), cols=len(headers))
            table.style = "Table Grid"
            hdr_cells = table.rows[0].cells
            for j, h in enumerate(headers):
                hdr_cells[j].text = ""
                p = hdr_cells[j].paragraphs[0]
                _add_runs_to_paragraph(p, h)
                _set_cell_shading(hdr_cells[j], "D9E2F3")
            for r_idx, row in enumerate(rows):
                row_cells = table.rows[r_idx + 1].cells
                for j, cell_text in enumerate(row):
                    if j >= len(row_cells):
                        break
                    row_cells[j].text = ""
                    p = row_cells[j].paragraphs[0]
                    _add_runs_to_paragraph(p, cell_text)
            doc.add_paragraph()
            continue

        if re.match(r"^\d+\.\s+", line.strip()):
            content = re.sub(r"^\d+\.\s+", "", line.strip())
            p = doc.add_paragraph(style="List Number")
            _add_runs_to_paragraph(p, content)
            i += 1
            continue

        if line.strip().startswith("- "):
            content = line.strip()[2:]
            p = doc.add_paragraph(style="List Bullet")
            _add_runs_to_paragraph(p, content)
            i += 1
            continue

        if line.strip() == "":
            i += 1
            continue

        if line.strip().startswith("*") and line.strip().endswith("*") and not line.strip().startswith("**"):
            # italic single *...* at paragraph level (italic note at end)
            _add_paragraph_with_inline(doc, line.strip().strip("*"), style="Intense Quote")
            i += 1
            continue

        _add_paragraph_with_inline(doc, line.strip())
        i += 1

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))


def _add_runs_to_paragraph(p, text: str) -> None:
    if not text:
        return
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            r = p.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            r = p.add_run(part[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(9)
        else:
            p.add_run(part)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    md = root / "docs" / "CAHIER_DES_CHARGES.md"
    out = root / "docs" / "CAHIER_DES_CHARGES.docx"
    if len(sys.argv) >= 2:
        md = Path(sys.argv[1])
    if len(sys.argv) >= 3:
        out = Path(sys.argv[2])
    if not md.is_file():
        print(f"Missing: {md}", file=sys.stderr)
        sys.exit(1)
    convert_md_to_docx(md, out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
