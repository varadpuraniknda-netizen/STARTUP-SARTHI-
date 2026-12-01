"""Branded PDF report export using matplotlib PdfPages (zero external binary dependencies)."""

from __future__ import annotations

import io
import json
import textwrap
from datetime import datetime
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages


def _flatten_content(obj: Any, prefix: str = "") -> list[tuple[str, str]]:
    """Flatten nested JSON report structures into readable (heading, body) lines."""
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
        width = 84 if kind != "heading" else 74
        chunks = textwrap.wrap(str(text), width=width) or [""]
        for i, chunk in enumerate(chunks):
            wrapped_lines.append((kind if i == 0 else "body", chunk))

    buf = io.BytesIO()
    lines_per_page = 40
    pages = [wrapped_lines[i : i + lines_per_page] for i in range(0, max(1, len(wrapped_lines)), lines_per_page)]

    with PdfPages(buf) as pdf:
        for page_idx, page_lines in enumerate(pages, start=1):
            fig = plt.figure(figsize=(8.27, 11.69), dpi=150)  # A4 portrait
            fig.patch.set_facecolor("#FFFFFF")
            ax = fig.add_axes([0, 0, 1, 1])
            ax.axis("off")

            # Header bar
            ax.add_patch(plt.Rectangle((0, 0.92), 1, 0.08, color="#101B35", transform=ax.transAxes))
            ax.add_patch(plt.Rectangle((0, 0.914), 1, 0.006, color="#F28C28", transform=ax.transAxes))
            ax.text(0.05, 0.962, "STARTUP SARTHI", color="#FFFFFF", fontsize=14, fontweight="bold", transform=ax.transAxes)
            ax.text(0.05, 0.935, "Your Guide to Startup Success", color="#CBD5E1", fontsize=8.5, transform=ax.transAxes)
            ax.text(
                0.95,
                0.95,
                f"Page {page_idx} of {len(pages)}",
                color="#E2E8F0",
                fontsize=8.5,
                ha="right",
                transform=ax.transAxes,
            )

            # Report title block on page 1
            y = 0.875
            if page_idx == 1:
                ax.text(0.05, y, str(report.get("title", "Startup Report")), color="#101B35", fontsize=13.5, fontweight="bold", transform=ax.transAxes)
                y -= 0.025
                meta = f"Project: {startup_name or 'N/A'}  |  Type: {report.get('report_type', 'Report')}  |  Version: v{report.get('version', 1)}  |  Generated: {datetime.now().strftime('%Y-%m-%d')}"
                ax.text(0.05, y, meta, color="#475569", fontsize=8.5, transform=ax.transAxes)
                y -= 0.028

            for kind, line in page_lines:
                if y < 0.07:
                    break
                if kind == "heading":
                    ax.text(0.05, y, line, color="#2457D6", fontsize=10.5, fontweight="bold", transform=ax.transAxes)
                    y -= 0.021
                elif kind == "sub":
                    ax.text(0.05, y, line, color="#101B35", fontsize=9.5, fontweight="bold", transform=ax.transAxes)
                    y -= 0.019
                else:
                    ax.text(0.05, y, line, color="#172033", fontsize=8.8, transform=ax.transAxes)
                    y -= 0.018

            # Footer disclaimer
            ax.text(
                0.05,
                0.03,
                "Disclaimer: Startup Sarthi provides educational guidance & indicative estimates, not legal/financial guarantees.",
                color="#64748B",
                fontsize=7.5,
                transform=ax.transAxes,
            )
            pdf.savefig(fig)
            plt.close(fig)

    buf.seek(0)
    return buf.getvalue()
