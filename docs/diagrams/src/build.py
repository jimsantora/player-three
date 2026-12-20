#!/usr/bin/env python3
"""Generate the Player Three architecture diagrams (diagram-design default skin).

Run: python3 docs/diagrams/src/build.py  -> writes docs/diagrams/*.html
Every coordinate below is on the 4px grid. Label masks are sized with the
skill's width budget (0.62em mono + 0.06em tracking, 8px padding, rounded up to 4).
"""
from __future__ import annotations

import math
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent

PAPER = "#f5f5f5"
INK = "#2d3142"
MUTED = "#4f5d75"
SOFT = "#5a6580"
ACCENT = "#bf4520"
LINK = "#2e5aa8"
SANS = "'Geist', system-ui, sans-serif"
MONO = "'Geist Mono', ui-monospace, monospace"

KINDS = {
    "focal": ("rgba(191,69,32,0.08)", ACCENT, None, ACCENT),
    "backend": ("#ffffff", INK, None, INK),
    "store": ("rgba(45,49,66,0.05)", MUTED, None, MUTED),
    "external": ("rgba(45,49,66,0.03)", "rgba(45,49,66,0.30)", None, SOFT),
    "input": ("rgba(79,93,117,0.10)", SOFT, None, SOFT),
    "optional": ("rgba(45,49,66,0.02)", "rgba(45,49,66,0.20)", "4,3", SOFT),
}
TAG_STROKE = {
    "focal": "rgba(191,69,32,0.50)",
    "backend": "rgba(45,49,66,0.40)",
    "store": "rgba(79,93,117,0.50)",
    "external": "rgba(45,49,66,0.22)",
    "input": "rgba(90,101,128,0.40)",
    "optional": "rgba(45,49,66,0.22)",
}


def up4(v: float) -> int:
    return int(math.ceil(v / 4.0) * 4)


def mask_w(text: str, size: float = 8, track: float = 0.06) -> int:
    return up4(len(text) * size * (0.62 + track) + 8)


def node(x, y, w, h, kind, tag, name, sub=None) -> str:
    fill, stroke, dash, tagc = KINDS[kind]
    cx = x + w / 2
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    tw = up4(len(tag) * 7 * 0.70 + 8)
    name_y = y + h / 2 + (2 if sub else 4)
    parts = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{PAPER}"/>',
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1"{dash_attr}/>',
        f'<rect x="{x + 8}" y="{y + 6}" width="{tw}" height="12" rx="2" fill="transparent" stroke="{TAG_STROKE[kind]}" stroke-width="0.8"/>',
        f'<text x="{x + 8 + tw / 2:g}" y="{y + 15}" fill="{tagc}" font-size="7" font-family="{MONO}" text-anchor="middle" letter-spacing="0.08em">{escape(tag)}</text>',
        f'<text x="{cx:g}" y="{name_y:g}" fill="{INK}" font-size="12" font-weight="600" font-family="{SANS}" text-anchor="middle">{escape(name)}</text>',
    ]
    if sub:
        parts.append(
            f'<text x="{cx:g}" y="{name_y + 16:g}" fill="{MUTED}" font-size="9" font-family="{MONO}" text-anchor="middle">{escape(sub)}</text>'
        )
    return "\n".join(parts)


def label(cx, mask_top, text, color=SOFT) -> str:
    w = mask_w(text)
    return (
        f'<rect x="{cx - w / 2:g}" y="{mask_top}" width="{w}" height="12" rx="2" fill="{PAPER}"/>\n'
        f'<text x="{cx:g}" y="{mask_top + 9}" fill="{color}" font-size="8" font-family="{MONO}" text-anchor="middle" letter-spacing="0.06em">{escape(text)}</text>'
    )


def label_left(x, mask_top, text, color=SOFT) -> str:
    """Label to the right of a vertical segment, mask starting at x."""
    w = mask_w(text)
    return label(x + w / 2, mask_top, text, color)


def path(d, kind="muted", dashed=False, width=None) -> str:
    color, marker = {
        "muted": (MUTED, "arrow"),
        "accent": (ACCENT, "arrow-accent"),
        "link": (LINK, "arrow-link"),
    }[kind]
    sw = width or (1.4 if kind == "accent" else (1 if dashed else 1.2))
    dash = ' stroke-dasharray="4,3"' if dashed else ""
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{dash} marker-end="url(#{marker})"/>'


def line(d, color=MUTED, width=1) -> str:
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"/>'


def zone(x, y, w, h, text, security=False) -> str:
    lw = mask_w(text, 7, 0.14)
    if security:
        box = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="rgba(191,69,32,0.03)" stroke="rgba(191,69,32,0.50)" stroke-width="0.8" stroke-dasharray="4,4"/>'
    else:
        box = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="rgba(45,49,66,0.02)" stroke="rgba(45,49,66,0.10)" stroke-width="0.8"/>'
    return (
        box
        + f'\n<rect x="{x + 16}" y="{y + 4}" width="{lw}" height="12" rx="2" fill="{PAPER}"/>'
        + f'\n<text x="{x + 16 + lw / 2:g}" y="{y + 13}" fill="{SOFT}" font-size="7" font-family="{MONO}" text-anchor="middle" letter-spacing="0.14em">{escape(text)}</text>'
    )


def legend(y, width, items) -> str:
    """items: list of (kind, text) where kind is a node kind or 'arrow-*'."""
    out = [
        f'<line x1="40" y1="{y - 8}" x2="{width - 40}" y2="{y - 8}" stroke="rgba(45,49,66,0.10)" stroke-width="0.8"/>',
        f'<text x="40" y="{y + 8}" fill="{MUTED}" font-size="8" font-family="{MONO}" letter-spacing="0.18em">LEGEND</text>',
    ]
    x = 40
    iy = y + 24
    for kind, text in items:
        if kind.startswith("arrow"):
            style = kind.split("-", 1)[1]
            color, marker, dash, sw = {
                "link": (LINK, "arrow-link", "", 1.2),
                "accent": (ACCENT, "arrow-accent", "", 1.4),
                "muted": (MUTED, "arrow", "", 1.2),
                "dashed": (MUTED, "arrow", ' stroke-dasharray="4,3"', 1),
            }[style]
            out.append(
                f'<line x1="{x}" y1="{iy + 6}" x2="{x + 28}" y2="{iy + 6}" stroke="{color}" stroke-width="{sw}"{dash} marker-end="url(#{marker})"/>'
            )
            tx = x + 36
        else:
            fill, stroke, dash, _ = KINDS[kind]
            dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
            out.append(
                f'<rect x="{x}" y="{iy}" width="14" height="10" rx="2" fill="{fill}" stroke="{stroke}" stroke-width="1"{dash_attr}/>'
            )
            tx = x + 20
        out.append(f'<text x="{tx}" y="{iy + 8}" fill="{MUTED}" font-size="8.5" font-family="{SANS}">{escape(text)}</text>')
        x = up4(tx + len(text) * 8.5 * 0.6 + 28)
    return "\n".join(out)


DEFS = f"""<defs>
<marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{MUTED}"/></marker>
<marker id="arrow-accent" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{ACCENT}"/></marker>
<marker id="arrow-link" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{LINK}"/></marker>
</defs>"""


def page(slug, eyebrow, title, desc, w, h, body) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{escape(title)}</title>
<link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>
*, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: {SANS}; background: {PAPER}; color: {INK}; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 3rem 2rem; }}
.frame {{ max-width: 1200px; width: 100%; }}
.diagram-container {{ width: 100%; overflow-x: auto; }}
.eyebrow {{ font-family: {MONO}; font-size: 0.66rem; font-weight: 500; letter-spacing: 0.18em; text-transform: uppercase; color: {MUTED}; margin-bottom: 0.5rem; }}
h1 {{ font-family: 'Instrument Serif', serif; font-size: clamp(1.5rem, 2.4vw + 0.75rem, 2rem); font-weight: 400; letter-spacing: -0.02em; line-height: 1.15; margin-bottom: 1.5rem; }}
svg {{ width: 100%; min-width: {w}px; display: block; }}
@media print {{ .diagram-container {{ overflow-x: visible; }} svg {{ min-width: 0; }} }}
</style>
</head>
<body>
<div class="frame">
<p class="eyebrow">{escape(eyebrow)}</p>
<h1>{escape(title)}</h1>
<div class="diagram-container">
<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="{slug}-title {slug}-desc">
<title id="{slug}-title">{escape(title)}</title>
<desc id="{slug}-desc">{escape(desc)}</desc>
{DEFS}
<rect width="100%" height="100%" fill="{PAPER}"/>
{body}
</svg>
</div>
</div>
</body>
</html>
"""



# --------------------------------------------------------------------------- 1. Architecture
def architecture() -> str:
    W, H = 920, 580
    b = []
    b.append(zone(440, 168, 432, 296, "HOGWARTS · NAMESPACE PLAYER-THREE", security=True))
    # arrows first
    b.append(path("M 112,200 V 120", "link"))  # client -> authentik
    b.append(path("M 560,200 V 96 Q 560,88 552,88 H 184", "muted", dashed=True))  # app -> authentik JWKS
    b.append(path("M 184,232 H 256", "link"))  # client -> traefik
    b.append(path("M 400,232 H 464", "muted"))  # traefik -> app
    b.append(path("M 624,232 H 704", "accent"))  # app -> sqlite
    b.append(path("M 776,376 V 264", "muted"))  # job -> sqlite
    b.append(path("M 704,408 H 400", "link"))  # job -> steam
    b.append(path("M 512,264 V 320 Q 512,328 504,328 H 336 Q 328,328 328,336 V 376", "link", dashed=True))  # live
    # labels
    b.append(label_left(120, 154, "OAUTH + PKCE", LINK))
    b.append(label(248, 68, "JWKS"))
    b.append(label(220, 212, "MCP + JWT", LINK))
    b.append(label(432, 212, "ROUTE"))
    b.append(label(664, 212, "KEYED SQL", ACCENT))
    b.append(label_left(784, 312, "WRITE"))
    b.append(label(600, 388, "FETCH", LINK))
    b.append(label(420, 308, "LIVE CALL", LINK))
    # nodes
    b.append(node(40, 56, 144, 64, "backend", "IDP", "Authentik", "OIDC · groups"))
    b.append(node(40, 200, 144, 64, "input", "CLIENT", "MCP client", "Claude · ChatGPT"))
    b.append(node(256, 200, 144, 64, "backend", "INGRESS", "Traefik", "CrowdSec · limit"))
    b.append(node(464, 200, 160, 64, "focal", "POD", "player-three", "verify JWT · 13 tools"))
    b.append(node(704, 200, 144, 64, "store", "PVC", "SQLite", "Longhorn · WAL"))
    b.append(node(704, 376, 144, 64, "backend", "CRONJOB", "Sync job", "every 5 min"))
    b.append(node(256, 376, 144, 64, "external", "EXT", "Steam · IGDB", "web + store APIs"))
    b.append(
        legend(
            520,
            W,
            [
                ("focal", "Token check"),
                ("backend", "Service"),
                ("store", "Store"),
                ("external", "External API"),
                ("input", "Client"),
                ("arrow-link", "HTTPS"),
                ("arrow-accent", "User-keyed"),
                ("arrow-dashed", "Async / cached"),
            ],
        )
    )
    return page(
        "p3-architecture",
        "Architecture · Player Three",
        "Player Three on hogwarts k3s",
        "MCP clients sign in with Authentik and call Player Three through Traefik; the single app pod verifies each JWT against Authentik's keys and answers from a SQLite file on a Longhorn volume, which a CronJob on the same node fills from Steam and IGDB.",
        W,
        H,
        "\n".join(b),
    )


# --------------------------------------------------------------------------- 2. Sequence
def sequence() -> str:
    W, H = 960, 640
    xs = {"client": 120, "idp": 300, "traefik": 480, "app": 660, "db": 840}
    b = []
    for cx in xs.values():
        b.append(f'<line x1="{cx}" y1="96" x2="{cx}" y2="568" stroke="rgba(45,49,66,0.20)" stroke-width="1" stroke-dasharray="3,3"/>')

    def bar(cx, y1, y2):
        return f'<rect x="{cx - 4}" y="{y1}" width="8" height="{y2 - y1}" fill="rgba(45,49,66,0.06)" stroke="{MUTED}" stroke-width="0.8"/>'

    b.append(bar(xs["idp"], 128, 180))
    b.append(bar(xs["traefik"], 208, 528))
    b.append(bar(xs["app"], 288, 492))
    b.append(bar(xs["db"], 392, 448))

    def msg(a, c, y, text, kind="muted", dashed=False):
        x1, x2 = xs[a], xs[c]
        s, e = (x1 + 4, x2 - 4) if x2 > x1 else (x1 - 4, x2 + 4)
        color = {"muted": SOFT, "link": LINK, "accent": ACCENT}[kind]
        return path(f"M {s},{y} H {e}", kind, dashed=dashed) + "\n" + label((s + e) / 2, y - 20, text, color)

    def self_msg(a, y, text):
        x = xs[a] + 4
        d = f"M {x},{y} H {x + 24} Q {x + 32},{y} {x + 32},{y + 8} V {y + 12} Q {x + 32},{y + 20} {x + 24},{y + 20} H {x}"
        return path(d, "muted") + "\n" + label_left(x + 40, y + 4, text)

    b.append(msg("client", "idp", 140, "SIGN IN · PKCE", "link"))
    b.append(msg("idp", "client", 176, "ACCESS TOKEN", "muted", dashed=True))
    b.append(msg("client", "traefik", 220, "TOOLS/CALL", "link"))
    b.append(self_msg("traefik", 244, "RATE LIMIT"))
    b.append(msg("traefik", "app", 300, "FORWARD"))
    b.append(self_msg("app", 316, "VERIFY JWT"))
    b.append(self_msg("app", 352, "USER + ROLE"))
    b.append(msg("app", "db", 404, "WHERE USER_ID", "accent"))
    b.append(msg("db", "app", 440, "ROWS", "muted", dashed=True))
    b.append(msg("app", "traefik", 484, "RESULT", "muted", dashed=True))
    b.append(msg("traefik", "client", 520, "TOOL RESULT", "accent", dashed=True))
    b.append(node(48, 40, 144, 56, "input", "CLIENT", "MCP client"))
    b.append(node(228, 40, 144, 56, "backend", "IDP", "Authentik"))
    b.append(node(408, 40, 144, 56, "backend", "INGRESS", "Traefik"))
    b.append(node(588, 40, 144, 56, "focal", "POD", "player-three"))
    b.append(node(768, 40, 144, 56, "store", "PVC", "SQLite"))
    b.append(
        legend(
            592,
            W,
            [
                ("arrow-link", "Call over HTTPS"),
                ("arrow-muted", "Internal call"),
                ("arrow-dashed", "Return"),
                ("arrow-accent", "User-keyed / success"),
            ],
        )
    )
    return page(
        "p3-sequence",
        "Sequence · Player Three",
        "One tool call, end to end",
        "Sequence of a Player Three tool call: the client signs in with Authentik, Traefik rate-limits and forwards the call, the app verifies the JWT itself and derives the user and role, and every database query is keyed by that user id.",
        W,
        H,
        "\n".join(b),
    )


# --------------------------------------------------------------------------- 3. Control layers
def layers() -> str:
    W, H = 960, 572
    rows = [
        ("L1", "Sign-in gate", "AUTHENTIK", "every sign-in", "group binding · PKCE · 15-min token"),
        ("L2", "Edge", "TRAEFIK", "every request", "TLS · CrowdSec · rate limit"),
        ("L3", "Token check", "CODE", "every request", "JWKS · iss · aud · exp · groups"),
        ("L4", "Role check", "CODE", "every tool call", "admin group · tools/list filter"),
        ("L5", "Keyed data access", "CODE", "every query", "WHERE user_id = caller"),
        ("L6", "Pod isolation", "KUBERNETES", "always", "NetworkPolicy · non-root · no SA token"),
    ]
    x0, wdt, y0, rh = 96, 824, 56, 64
    b = []
    b.append(path(f"M 64,{y0 + 8} V {y0 + rh * 6 - 8}", "muted"))
    b.append(f'<text x="40" y="{y0 - 12}" fill="{SOFT}" font-size="7" font-family="{MONO}" letter-spacing="0.14em">REQUEST</text>')
    b.append(f'<rect x="{x0}" y="{y0}" width="{wdt}" height="{rh * 6}" rx="6" fill="{PAPER}" stroke="{MUTED}" stroke-width="1"/>')
    for i, (idx, name, actor, when, sub) in enumerate(rows):
        y = y0 + i * rh
        focal = idx == "L3"
        if focal:
            b.append(f'<rect x="{x0}" y="{y}" width="{wdt}" height="{rh}" fill="rgba(191,69,32,0.08)" stroke="{ACCENT}" stroke-width="1.2"/>')
        elif i:
            b.append(f'<line x1="{x0}" y1="{y}" x2="{x0 + wdt}" y2="{y}" stroke="rgba(45,49,66,0.12)" stroke-width="1"/>')
        cy = y + rh / 2
        tc = ACCENT if focal else SOFT
        b.append(f'<text x="{x0 + 20}" y="{cy + 3}" fill="{tc}" font-size="9" font-family="{MONO}" letter-spacing="0.14em">{idx}</text>')
        b.append(f'<text x="{x0 + 64}" y="{cy + 5}" fill="{INK}" font-size="14" font-weight="600" font-family="{SANS}">{escape(name)}</text>')
        aw = mask_w(actor, 7, 0.08)
        ac = ACCENT if focal else SOFT
        b.append(f'<rect x="{x0 + 300}" y="{cy - 6}" width="{aw}" height="12" rx="2" fill="transparent" stroke="{ac}" stroke-width="0.8"/>')
        b.append(f'<text x="{x0 + 300 + aw / 2:g}" y="{cy + 3}" fill="{ac}" font-size="7" font-family="{MONO}" text-anchor="middle" letter-spacing="0.08em">{actor}</text>')
        b.append(f'<text x="{x0 + 400}" y="{cy + 3}" fill="{MUTED}" font-size="9" font-family="{MONO}">{escape(when)}</text>')
        b.append(f'<text x="{x0 + wdt - 20}" y="{cy + 3}" fill="{MUTED}" font-size="9" font-family="{MONO}" text-anchor="end">{escape(sub)}</text>')
    hy = y0 - 12
    for x, t in ((x0 + 64, "CONTROL"), (x0 + 300, "ENFORCED BY"), (x0 + 400, "WHEN")):
        b.append(f'<text x="{x}" y="{hy}" fill="{SOFT}" font-size="7" font-family="{MONO}" letter-spacing="0.14em">{t}</text>')
    b.append(f'<text x="{x0 + wdt - 20}" y="{hy}" fill="{SOFT}" font-size="7" font-family="{MONO}" letter-spacing="0.14em" text-anchor="end">MECHANISM</text>')
    ny = y0 + rh * 6 + 32
    b.append(
        f'<text x="{x0}" y="{ny}" fill="{MUTED}" font-size="14" font-style="italic" font-family="\'Instrument Serif\', serif">The token stops at L3: only the user id and role travel further, inside one process.</text>'
    )
    b.append(legend(ny + 40, W, [("focal", "Token check (focal)"), ("backend", "Control")]))
    return page(
        "p3-layers",
        "Control layers · Player Three",
        "Where each control is enforced",
        "Layer stack of Player Three's six security controls in request order: Authentik's group-bound sign-in, Traefik's TLS, CrowdSec and rate limit, the app's own token check, its role check, user-keyed data access, and Kubernetes pod isolation.",
        W,
        H,
        "\n".join(b),
    )


# --------------------------------------------------------------------------- 4. Data model
def entity(x, y, w, name, fields, focal=False):
    h = up4(28 + len(fields) * 16 + 8)
    fill, stroke, _, tagc = KINDS["focal" if focal else "backend"]
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{PAPER}"/>',
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1"/>',
        f'<line x1="{x}" y1="{y + 28}" x2="{x + w}" y2="{y + 28}" stroke="{stroke}" stroke-opacity="0.35" stroke-width="0.8"/>',
        f'<text x="{x + 12}" y="{y + 18}" fill="{tagc}" font-size="7" font-family="{MONO}" letter-spacing="0.08em">TABLE</text>',
        f'<text x="{x + 48}" y="{y + 19}" fill="{INK}" font-size="12" font-weight="600" font-family="{SANS}">{escape(name)}</text>',
    ]
    for i, f in enumerate(fields):
        out.append(f'<text x="{x + 12}" y="{y + 46 + i * 16}" fill="{MUTED}" font-size="9" font-family="{MONO}">{escape(f)}</text>')
    return "\n".join(out), h


def card(x, y, t, anchor="start"):
    return f'<text x="{x}" y="{y}" fill="{SOFT}" font-size="8" font-family="{MONO}" text-anchor="{anchor}">{t}</text>'


def datamodel() -> str:
    W, H = 1072, 540
    b = []
    b.append(line("M 240,120 H 304"))  # users - library
    b.append(line("M 504,120 H 568"))  # library - games
    b.append(line("M 768,120 H 832"))  # games - defs
    b.append(line("M 140,196 V 296"))  # users - links
    b.append(line("M 372,196 V 296"))  # library - snapshots
    b.append(line("M 436,196 V 260 Q 436,268 444,268 H 660 Q 668,268 668,276 V 296"))  # library - unlocks
    b.append(line("M 768,340 H 924 Q 932,340 932,332 V 180"))  # unlocks - defs
    b.append(label(272, 100, "OWNS"))
    b.append(label(536, 100, "OF GAME"))
    b.append(label(800, 100, "DEFINES"))
    b.append(label_left(148, 236, "LINKS"))
    b.append(label_left(380, 236, "HISTORY"))
    b.append(label(552, 248, "PROGRESS"))
    b.append(label(848, 320, "API NAME"))
    for x, y, t, a in (
        (252, 136, "1", "start"), (296, 136, "N", "end"),
        (516, 136, "N", "start"), (560, 136, "1", "end"),
        (780, 136, "1", "start"), (824, 136, "N", "end"),
        (132, 212, "1", "end"), (132, 288, "N", "end"),
        (364, 212, "1", "end"), (364, 288, "N", "end"),
        (428, 212, "1", "end"), (660, 288, "N", "end"),
        (780, 356, "N", "start"), (924, 196, "1", "end"),
    ):
        b.append(card(x, y, t, a))
    users, _ = entity(40, 64, 200, "users", ["# id", "unique (issuer, sub)", "display_name · email", "status", "last_seen_at", "created_at"], focal=True)
    lib, _ = entity(304, 64, 200, "library", ["# user_id, game_id", "-> games", "playtime_forever_min", "playtime_2weeks_min", "last_played_at", "ach_unlocked"])
    games, _ = entity(568, 64, 200, "games", ["# game_id", "name · release_date", "genres · tags (tables)", "deck · vr · controller", "esrb · pegi", "reviews · price", "igdb_id · ttb", "ach_total", "*_fetched_at"])
    adef, _ = entity(832, 64, 200, "achievement_defs", ["# game_id, api_name", "name · description", "hidden · icon", "global_pct", "*_fetched_at"])
    link, _ = entity(40, 296, 200, "linked_accounts", ["# user_id, platform", "unique (platform, account_id)", "status · linked_at", "token_ct  (v2 only)"])
    snap, _ = entity(304, 296, 200, "playtime_snapshots", ["# user_id, day, game_id", "playtime_forever_min"])
    unl, _ = entity(568, 296, 200, "achievement_unlocks", ["# user_id, game_id, api_name", "unlocked_at"])
    b += [users, lib, games, adef, link, snap, unl]
    b.append(
        f'<text x="40" y="460" fill="{MUTED}" font-size="14" font-style="italic" font-family="\'Instrument Serif\', serif">One SQLite file. The catalog and achievement definitions are shared; every row keyed by user_id belongs to one person.</text>'
    )
    b.append(legend(500, W, [("focal", "Root table (# = primary key, -> = reference)"), ("backend", "Table")]))
    return page(
        "p3-datamodel",
        "Data model · Player Three",
        "One file, shared catalog, per-user library",
        "Data model for Player Three's SQLite database: a user owns linked platform accounts, library rows, playtime snapshots and achievement unlocks, while catalog games and their achievement definitions with global rarity are shared by all users.",
        W,
        H,
        "\n".join(b),
    )


# --------------------------------------------------------------------------- 5. Sync pipeline
def syncflow() -> str:
    W, H = 1040, 600
    b = []
    b.append(path("M 104,136 V 88", "muted", dashed=True))  # cron -> alertmanager
    b.append(path("M 168,168 H 248", "muted"))  # cron -> sync users
    b.append(path("M 328,200 V 296", "muted", dashed=True))  # then catalog
    b.append(path("M 408,152 H 856", "accent"))  # sync -> sqlite
    b.append(path("M 408,184 H 584 Q 592,184 592,192 V 216", "link"))  # sync -> steam
    b.append(path("M 408,312 H 616 Q 624,312 624,304 V 280", "link"))  # catalog -> steam
    b.append(path("M 408,344 H 856", "muted"))  # catalog -> sqlite
    b.append(path("M 328,360 V 432 Q 328,440 336,440 H 520", "link"))  # catalog -> igdb
    b.append(path("M 664,60 H 920 Q 928,60 928,68 V 128", "muted", dashed=True))  # app -> requests
    b.append(label_left(112, 106, "ON FAILURE"))
    b.append(label(208, 148, "EVERY 5 MIN"))
    b.append(label_left(336, 240, "THEN"))
    b.append(label(720, 132, "LIBRARY + SNAP", ACCENT))
    b.append(label(496, 164, "OWNED · ACH", LINK))
    b.append(label(512, 292, "APPDETAILS", LINK))
    b.append(label(740, 324, "CATALOG"))
    b.append(label(428, 420, "TIME TO BEAT", LINK))
    b.append(label(792, 40, "SYNC REQUESTS"))
    b.append(node(40, 32, 128, 56, "optional", "ALERT", "Alertmanager"))
    b.append(node(40, 136, 128, 64, "backend", "CRONJOB", "sync --due", "Forbid · */5"))
    b.append(node(248, 136, 160, 64, "focal", "STEP 1-2", "User syncs", "requested, then due"))
    b.append(node(248, 296, 160, 64, "backend", "STEP 3", "Catalog queue", "about 180 per run"))
    b.append(node(520, 32, 144, 56, "backend", "POD", "player-three"))
    b.append(node(520, 216, 144, 64, "external", "EXT", "Steam", "Web API · store"))
    b.append(node(520, 408, 144, 64, "external", "EXT", "IGDB", "Twitch credentials"))
    b.append(node(856, 128, 144, 240, "store", "PVC", "SQLite", "queue + data"))
    b.append(
        legend(
            520,
            W,
            [
                ("focal", "Per-user sync"),
                ("backend", "Job step / pod"),
                ("store", "Store"),
                ("external", "External API"),
                ("optional", "Failure path"),
                ("arrow-link", "API call"),
                ("arrow-dashed", "Async"),
            ],
        )
    )
    return page(
        "p3-sync",
        "Data flow · Player Three",
        "How the library stays fresh",
        "Sync pipeline for Player Three: a CronJob runs every five minutes, first syncing users who asked or are due from Steam into SQLite, then draining a rate-limited catalog queue from the Steam store and IGDB; the app only writes sync requests, and a failed run alerts through Alertmanager.",
        W,
        H,
        "\n".join(b),
    )


if __name__ == "__main__":
    for name, fn in (
        ("architecture", architecture),
        ("sequence", sequence),
        ("layers", layers),
        ("datamodel", datamodel),
        ("sync", syncflow),
    ):
        p = OUT / f"p3-{name}.html"
        p.write_text(fn())
        print("wrote", p)
