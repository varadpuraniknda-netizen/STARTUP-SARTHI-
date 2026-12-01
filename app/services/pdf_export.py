"""Lightweight pure-Python multi-page A4 PDF report generator (zero external dependencies)."""

from __future__ import annotations

import json
import textwrap
from datetime import datetime
from typing import Any


def _flatten_content(obj: Any, prefix: str = "") -> list[tuple[str, str]]:
    """Flatten nested JSON report structures into readable (kind, text) lines."""
    lines: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            label = k.replace("_", " ").title()
            if isinstance(v, (dict, list)):
                lines.append(("heading", f"{prefix}{label}"))
                lines.extend(_flatten_content(v, prefix="  "))
            else:
                lines.append(("kv", f"{prefix}{label}: {v}"))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj, 1):
            if isinstance(item, dict):
                lines.append(("sub", f"{prefix}Item {idx}"))
                lines.extend(_flatten_content(item, prefix=prefix + "  "))
            else:
                lines.append(("bullet", f"{prefix}- {item}"))
    else:
        lines.append(("body", f"{prefix}{obj}"))
    return lines


def _pdf_escape(text: str) -> str:
    """Escape characters for PDF literal strings and normalize to Latin-1 safe ASCII."""
    safe = text.replace("₹", "INR ").encode("latin-1", "replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def generate_report_pdf_bytes(report: dict[str, Any], startup_name: str = "") -> bytes:
    """Render a Startup Sarthi report record into a multi-page branded PDF byte stream."""
    content = report.get("content_json")
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except Exception:
            content = {"summary": content}

    rows = _flatten_content(content)
    wrapped_lines: list[tuple[str, str]] = []
    for kind, text in rows:
        width = 88 if kind != "heading" else 76
        chunks = textwrap.wrap(str(text), width=width) or [""]
        for i, chunk in enumerate(chunks):
            wrapped_lines.append((kind if i == 0 else "body", chunk))

    lines_per_page = 42
    pages = [
        wrapped_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(wrapped_lines)), lines_per_page)
    ]

    # Build PDF objects cleanly:
    # 1: Catalog, 2: Pages, 3: Helvetica Regular, 4: Helvetica Bold, then per page: (Content, Page)
    objects: list[bytes] = []
    page_ids: list[int] = []

    font_reg_id = 3
    font_bold_id = 4
    next_id = 5

    page_streams: list[bytes] = []
    total_pages = len(pages)
    title_str = str(report.get("title", "Startup Report"))
    meta_str = (
        f"Project: {startup_name or 'N/A'} | Type: {report.get('report_type', 'Report')} | "
        f"Version: v{report.get('version', 1)} | Date: {datetime.now().strftime('%Y-%m-%d')}"
    )

    for page_idx, page_lines in enumerate(pages, start=1):
        cmds: list[str] = []
        # Header navy banner & orange accent stripe (A4: 595 x 842 pt)
        cmds.append("0.063 0.106 0.208 rg 0 780 595 62 re f")
        cmds.append("0.949 0.549 0.157 rg 0 776 595 4 re f")
        cmds.append(f"BT /{ 'F2' } 14 Tf 1 1 1 rg 36 812 Td ({_pdf_escape('STARTUP SARTHI')}) Tj ET")
        cmds.append(f"BT /F1 8.5 Tf 0.8 0.85 0.92 rg 36 796 Td ({_pdf_escape('Your Guide to Startup Success')}) Tj ET")
        cmds.append(f"BT /F1 8.5 Tf 0.9 0.92 0.96 rg 490 804 Td ({_pdf_escape(f'Page {page_idx} of {total_pages}')}) Tj ET")

        y = 746
        if page_idx == 1:
            cmds.append(f"BT /F2 13 Tf 0.063 0.106 0.208 rg 36 {y} Td ({_pdf_escape(title_str)}) Tj ET")
            y -= 18
            cmds.append(f"BT /F1 8.5 Tf 0.35 0.4 0.48 rg 36 {y} Td ({_pdf_escape(meta_str)}) Tj ET")
            y -= 24

        for kind, line in page_lines:
            if y < 56:
                break
            if kind == "heading":
                cmds.append(f"BT /F2 10.5 Tf 0.141 0.341 0.839 rg 36 {y} Td ({_pdf_escape(line)}) Tj ET")
                y -= 16
            elif kind == "sub":
                cmds.append(f"BT /F2 9.5 Tf 0.063 0.106 0.208 rg 36 {y} Td ({_pdf_escape(line)}) Tj ET")
                y -= 15
            else:
                cmds.append(f"BT /F1 9 Tf 0.09 0.12 0.2 rg 36 {y} Td ({_pdf_escape(line)}) Tj ET")
                y -= 14

        cmds.append(
            f"BT /F1 7.5 Tf 0.45 0.5 0.58 rg 36 28 Td ({_pdf_escape('Disclaimer: Startup Sarthi provides educational guidance & indicative estimates, not legal/financial guarantees.')}) Tj ET"
        )
        page_streams.append("\n".join(cmds).encode("latin-1", "replace"))

    page_obj_pairs: list[tuple[int, int, bytes]] = []
    for stream in page_streams:
        cid = next_id
        pid = next_id + 1
        next_id += 2
        page_ids.append(pid)
        page_obj_pairs.append((cid, pid, stream))

    kids_ref = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_ref}] /Count {len(page_ids)} >>\nendobj\n".encode("ascii"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")

    for cid, pid, stream in page_obj_pairs:
        objects.append(
            f"{cid} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream\nendobj\n"
        )
        objects.append(
            f"{pid} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {cid} 0 R >>\nendobj\n".encode("ascii")
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)
