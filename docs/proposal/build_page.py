#!/usr/bin/env python3
"""Inline the generated diagrams into the proposal page: docs/proposal/index.html."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIAGRAMS = HERE.parent / "diagrams"

page = (HERE / "template.html").read_text()
for name in ("architecture", "sequence", "layers", "datamodel", "sync"):
    html = (DIAGRAMS / f"p3-{name}.html").read_text()
    svg = re.search(r"<svg.*?</svg>", html, re.S).group(0)
    # unique marker ids per diagram so five inline SVGs don't share ids
    svg = svg.replace('id="arrow', f'id="{name}-arrow').replace("url(#arrow", f"url(#{name}-arrow")
    w = re.search(r'viewBox="0 0 (\d+)', svg).group(1)
    svg = svg.replace("<svg ", f'<svg style="min-width:{w}px" ', 1)
    page = page.replace("{{svg:" + name + "}}", svg)
assert "{{svg:" not in page
(HERE / "index.html").write_text(page)
print("wrote", HERE / "index.html", len(page), "bytes")
