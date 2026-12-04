#!/usr/bin/env python3
"""Generate assets/terminal.svg, the animated banner of the GitHub profile README.

Wall-E sits at his keyboard beside a Rex window, opens dev from the shell and asks it
about Davide. The window draws dev as it really looks in rose-pine-moon: the
dev-header logo, the dev-hush band (WALL-E chasing EVE at sunset) while dev works
with thinking and tools hidden, the final-reply background, and the dev-footer
editor, subagent list and HUD.

Every animation is SMIL with the same duration (LOOP) and begin time, so all of it
stays in sync on every repeat. Times are seconds inside one loop. plan() lays out
the conversation on a timeline first; the drawing functions only read it.
Run: python3 assets/build_terminal.py
"""
import base64
import math
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).parent
LOGO = HERE / "dev-logo.png"

# Canvas: the window on the left, Wall-E's desk on the right.
W, H = 900, 540
WIN_W = 700
TITLE_H = 34
FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
FS, CW, RH = 13, 7.9, 20  # font size, cell width, row height
CX, CY = 14, 46  # left edge of column 0, top of row 0
COLS = int((WIN_W - 2 * CX) / CW)
ROWS = 24

# Rows from the bottom up, as dev-footer stacks them under the editor.
HUD2, HUD1 = ROWS - 1, ROWS - 2
LIST = (ROWS - 5, ROWS - 4)
EDIT_BOTTOM, EDIT_ROW, EDIT_TOP = ROWS - 6, ROWS - 7, ROWS - 8
BAND_ROWS = 4
BAND_TOP = EDIT_TOP - BAND_ROWS
VIEW_IDLE = EDIT_TOP - 1  # transcript rows when idle; one blank row above the editor
VIEW_WORKING = BAND_TOP  # the hush band takes the four rows above the editor

# rose-pine-moon, the theme of Pi, Rex and every dev extension.
BASE, SURFACE, OVERLAY = "#232136", "#2a273f", "#393552"
MUTED, SUBTLE, TEXT = "#6e6a86", "#908caa", "#e0def4"
LOVE, GOLD, ROSE, PINE, FOAM, IRIS = "#eb6f92", "#f6c177", "#ea9a97", "#3e8fb0", "#9ccfd8", "#c4a7e7"
HL_MED = "#44415a"
REPLY_BG = "#313137"  # dev-final-reply-bg: userMessageBg in OKHSL, saturation 0.08, lightness +0.03
TITLE_BAR = "#1f1d2e"

# Pi theme roles mapped to rose-pine-moon (themes/rose-pine-moon.json).
STYLE = {
    "t": (TEXT, 400), "b": (TEXT, 700), "h": (IRIS, 700), "li": (IRIS, 400), "c": (ROSE, 400),
    "m": (SUBTLE, 400), "d": (MUTED, 400), "ok": (FOAM, 400), "g": (GOLD, 400), "acc": (IRIS, 700),
}

LOOP = 0.0  # set by build() once the timeline is planned
KEYS = []  # time of every key Wall-E presses, for his hands


# ---------------------------------------------------------------- SMIL helpers

def anim(attr, frames, mode="linear", tag="animate", extra=""):
    """SMIL animation from (seconds, value) pairs given in non-decreasing time."""
    frames = list(frames)
    if frames[0][0] > 0:
        frames.insert(0, (0, frames[0][1]))
    if frames[-1][0] < LOOP:
        frames.append((LOOP, frames[-1][1]))
    times = [min(max(t / LOOP, 0), 1) for t, _ in frames]
    times[0], times[-1] = 0, 1
    assert all(a <= b for a, b in zip(times, times[1:])), f"{attr}: keyTimes go backwards"
    return (
        f'<{tag} attributeName="{attr}" {extra}dur="{LOOP:.2f}s" repeatCount="indefinite" '
        f'calcMode="{mode}" values="{";".join(str(v) for _, v in frames)}" '
        f'keyTimes="{";".join(f"{t:.5f}" for t in times)}"/>'
    )


def eased(attr, frames, tag="animate", extra=""):
    """Like anim(), but each change eases out over its own interval: frames are
    (t, value) and a value change between two frames uses the strong ease-out.
    Frames sharing a time are spread by a millisecond, as a spline needs an interval."""
    frames = list(frames)
    for i in range(1, len(frames)):
        if frames[i][0] <= frames[i - 1][0]:
            frames[i] = (frames[i - 1][0] + 0.001, frames[i][1])
    if frames[0][0] > 0:
        frames.insert(0, (0, frames[0][1]))
    if frames[-1][0] < LOOP:
        frames.append((LOOP, frames[-1][1]))
    times = [min(max(t / LOOP, 0), 1) for t, _ in frames]
    times[0], times[-1] = 0, 1
    assert all(a <= b for a, b in zip(times, times[1:])), f"{attr}: keyTimes go backwards"
    splines = ";".join(
        "0.23 1 0.32 1" if a[1] != b[1] else "0 0 1 1" for a, b in zip(frames, frames[1:])
    )
    return (
        f'<{tag} attributeName="{attr}" {extra}dur="{LOOP:.2f}s" repeatCount="indefinite" '
        f'calcMode="spline" keySplines="{splines}" values="{";".join(str(v) for _, v in frames)}" '
        f'keyTimes="{";".join(f"{t:.5f}" for t in times)}"/>'
    )


def vis(t0, t1=None):
    """Terminal output is instant: visible from t0, hidden again at t1."""
    frames = [(0, 0), (t0, 1)]
    if t1 is not None:
        frames.append((t1, 0))
    return anim("opacity", frames, "discrete")


def gate(t0, t1, body):
    return f'<g opacity="0">{vis(t0, t1)}{body}</g>'


def fade(t0, t1, body, dur=0.22, out=0.15, rise=0):
    """Enter at t0 with an ease-out fade, rising `rise` px into place; leave faster at t1."""
    frames = [(0, 0), (t0, 0), (t0 + dur, 1)]
    if t1 is not None:
        frames += [(t1, 1), (t1 + out, 0)]
    if rise:
        move = eased("transform", [(t0, f"0 {rise}"), (t0 + dur, "0 0")], tag="animateTransform", extra='type="translate" ')
        body = f"<g>{move}{body}</g>"
    return f'<g opacity="0">{eased("opacity", frames)}{body}</g>'


def cycle(frames, period):
    """An element group cycling through `frames` (svg strings) forever, one each period/len."""
    n, out = len(frames), ""
    for i, f in enumerate(frames):
        out += (
            f'<g opacity="0">{f}<animate attributeName="opacity" values="0;1;0" '
            f'keyTimes="0;{i / n:.4f};{(i + 1) / n:.4f}" calcMode="discrete" dur="{period}s" '
            f'repeatCount="indefinite"/></g>'
        )
    return out


# ---------------------------------------------------------------- terminal cells

def cx(col):
    return round(CX + col * CW, 2)


def top(row):
    return CY + row * RH


def base(row):
    return top(row) + 14


def cell(col, row, s, color=TEXT, weight=400):
    """Text on one row from a column. Runs of spaces become separate cells, since
    an SVG in an <img> collapses whitespace."""
    if not s.strip():
        return ""
    lead = len(s) - len(s.lstrip(" "))
    col, s = col + lead, s.strip(" ")
    if "  " in s:
        head, rest = s.split("  ", 1)
        return cell(col, row, head, color, weight) + cell(col + len(head), row, "  " + rest, color, weight)
    w = f' font-weight="{weight}"' if weight != 400 else ""
    # Pin the run to its cells: monospace advances differ by font (SF Mono 0.62 em, Menlo 0.60).
    fit = f' textLength="{len(s) * CW:.1f}" lengthAdjust="spacing"' if len(s) > 1 else ""
    return f'<text x="{cx(col)}" y="{base(row)}" fill="{color}"{w}{fit}>{escape(s)}</text>'


def spans(col, row, parts):
    """One terminal line from (text, style) parts, each placed on its own cell so the
    columns hold whatever the viewer's monospace font is."""
    out = ""
    for s, style in parts:
        color, weight = STYLE[style]
        out += cell(col, row, s, color, weight)
        col += len(s)
    return out


def width(parts):
    return sum(len(s) for s, _ in parts)


def hline(row, color):
    y = top(row) + 10
    return f'<line x1="{cx(0)}" y1="{y}" x2="{cx(COLS)}" y2="{y}" stroke="{color}"/>'


def jitter(i, seed):
    """Deterministic keystroke spacing between 55 and 105 ms."""
    v = math.sin(i * 12.9898 + seed * 78.233) * 43758.5453
    return 0.055 + 0.05 * (v - math.floor(v))


def typing(s, t0, seed):
    """Times at which each character of s appears, typed from t0."""
    times, t = [], t0
    for i in range(len(s)):
        times.append(t)
        t += jitter(i, seed)
    return times, t


def typed(col, row, s, times, color=TEXT, cursor=True, hide=None):
    """Characters revealed one by one, each its own cell, with a block cursor ahead."""
    out = ""
    for i, (ch, t) in enumerate(zip(s, times)):
        if ch != " ":
            out += f'<g opacity="0">{vis(t, hide)}{cell(col + i, row, ch, color)}</g>'
    if cursor:
        xs = [(0, cx(col))] + [(t, cx(col + i + 1)) for i, t in enumerate(times)]
        if hide is not None:
            xs.append((hide, cx(col)))
        out += (
            f'<rect x="{cx(col)}" y="{top(row) + 2}" width="{CW}" height="{RH - 4}" fill="{TEXT}">'
            f'{anim("x", xs, "discrete")}</rect>'
        )
    return out


# ---------------------------------------------------------------- the conversation

QUESTIONS = [
    ("who made you?", [
        [("Davide Galdiero", "b"), (". He works in cloud security and builds the tools he uses.", "t")],
        [],
        [("- ", "li"), ("Cloud Security · MSc @ UNISA · Italy", "t")],
        [("- ", "li"), ("AWS Certified CloudOps Engineer – Associate", "t")],
        [("- ", "li"), ("He built me on Pi, so he never has to leave the terminal.", "t")],
    ], None),
    ("what is he building?", [
        [("Building now", "h")],
        [],
        [("- ", "li"), ("dev", "b"), (" — me: profiles, background work, safe parallel sessions", "t")],
        [("- ", "li"), ("rs-auth", "b"), (" — passkey SSO in Rust: OAuth 2.1, OIDC, post-quantum JWKS", "t")],
        [("- ", "li"), ("orbit", "b"), (" — ephemeral OpenStack sandboxes, gone on delete ", "t"), ("(university)", "m")],
        [("- ", "li"), ("lavagna", "b"), (" — browser rounds for agent conversations", "t")],
        [("- ", "li"), ("dev-hush", "c"), (", ", "t"), ("dev-footer", "c"), (", ", "t"), ("dev-header", "c"), (", ", "t"),
         ("terminal-status-title", "c")],
        [("  the scene, HUD, header and title you see", "t")],
    ], [("reader", "rs-auth readme", 2.6, 9), ("reader", "orbit readme", 2.1, 7)]),
    ("how does he ship?", [
        [("Through security gates. Every push to ", "t"), ("rs-auth", "b"), (" runs:", "t")],
        [],
        [("  ", "t"), ("secrets  ", "g"), (" gitleaks              ", "t"), ("SAST ", "g"), (" SonarCloud", "t")],
        [("  ", "t"), ("SCA      ", "g"), (" cargo-deny            ", "t"), ("CI   ", "g"), (" zizmor", "t")],
        [("  ", "t"), ("container", "g"), (" Trivy config + image", "t")],
        [],
        [("✓ 5/5 gates green", "ok"), (" → publish to GHCR → attest", "m")],
        [],
        [("His university Spring Boot API ", "t"), ("DietiEstate25Backend", "b"), (" ships the same way:", "t")],
        [("  GitGuardian · SonarCloud + Semgrep · Snyk · OWASP ZAP · Trivy → Docker Hub", "m")],
    ], None),
    ("what's his stack?", [
        [("- ", "li"), ("languages", "b"), ("  Java · Python · Rust · Go · TypeScript · Swift", "t")],
        [("- ", "li"), ("cloud    ", "b"), ("  AWS · OpenStack · Docker · Kubernetes · GitHub Actions", "t")],
        [("- ", "li"), ("daily    ", "b"), ("  Rex · fish · Neovim · rose-pine-moon · and me", "t")],
        [],
        [("His pinned repositories are right below. ", "t"), ("↓", "acc")],
    ], None),
]

# HUD telemetry after each reply: context %, cost, cache hit, tokens of the run.
TELEMETRY = [(6, 0.04, 96.8, 9), (11, 0.12, 97.1, 14), (14, 0.17, 97.4, 8), (17, 0.21, 97.6, 7)]


def plan():
    """Lay the whole loop out in time. Returns the timeline every drawing function reads."""
    KEYS.clear()
    p = {"shell_cmd": None, "turns": [], "tui": None}
    t = 0.9
    times, t = typing("dev", t, 1)
    KEYS.extend(times)
    p["shell_cmd"] = times
    t += 0.35
    KEYS.append(t)  # Enter
    p["tui"] = t + 0.25
    t = p["tui"] + 1.4
    for qi, (question, reply, children) in enumerate(QUESTIONS):
        times, t = typing(question, t, qi + 3)
        KEYS.extend(times)
        t += 0.3
        KEYS.append(t)
        enter = t
        turn = {"q": question, "times": times, "enter": enter, "reply": reply, "children": []}
        think = 1.3
        if children:
            for i, (title, task, dur, turns) in enumerate(children):
                start = enter + 0.6 + i * 0.25
                turn["children"].append((title, task, start, start + dur, turns))
            think = max(c[3] for c in turn["children"]) - enter + 0.6
        first = enter + think
        turn["lines"] = [first + i * 0.13 for i in range(len(reply))]
        turn["settle"] = turn["lines"][-1] + 0.35
        p["turns"].append(turn)
        t = turn["settle"] + 4.6 + 0.04 * len(reply)
    p["end"] = t + 0.6
    return p


def working(p):
    return [(turn["enter"], turn["settle"]) for turn in p["turns"]]


# ---------------------------------------------------------------- the shell

def powerline(row):
    """The starship prompt: os, directory and git segments, then ❯ on the next line."""
    y0, h = top(row) + 1, RH - 2
    segs = [("#a3aed2", None, 3), ("#769ff0", ("~/Developer/taekwondodev", "#e3e5e5", 1), 26), ("#394260", ("main", "#769ff0", 3), 8)]
    out, x = "", cx(0)
    for i, (bg, label, cols) in enumerate(segs):
        w = cols * CW
        out += f'<rect x="{x}" y="{y0}" width="{w + 1}" height="{h}" fill="{bg}"/>'
        if label:
            text, color, pad = label
            out += f'<text x="{x + pad * CW}" y="{base(row)}" fill="{color}">{escape(text)}</text>'
        if i == 0:  # the apple of the os segment
            ax, ay = x + 1.5 * CW, top(row) + 10.5
            out += (
                f'<path d="M{ax} {ay - 2.4} c-1.6 -1.6 -4.6 -0.6 -4.4 2.4 c0.2 2.8 2 4.6 3.1 4.4 c0.7 -0.1 0.9 -0.4 1.3 -0.4 '
                f'c0.4 0 0.6 0.3 1.3 0.4 c1.1 0.2 2.9 -1.6 3.1 -4.4 c0.2 -3 -2.8 -4 -4.4 -2.4 Z" fill="#090c0c"/>'
                f'<path d="M{ax + 0.2} {ay - 2.6} c0 -1.4 0.8 -2.4 2 -2.6 c0 1.3 -0.8 2.4 -2 2.6 Z" fill="#090c0c"/>'
            )
        if i == 2:  # branch glyph
            bx, by = x + 1.5 * CW, top(row) + 10
            out += (
                f'<g stroke="#769ff0" stroke-width="1.2" fill="none"><circle cx="{bx - 2}" cy="{by + 4}" r="1.3"/>'
                f'<circle cx="{bx - 2}" cy="{by - 4}" r="1.3"/><circle cx="{bx + 2.5}" cy="{by - 2.5}" r="1.3"/>'
                f'<path d="M{bx - 2} {by - 2.7} V{by + 2.7} M{bx + 2.5} {by - 1.2} c0 2.5 -4.5 2 -4.5 4.2"/></g>'
            )
        x += w
        nxt = segs[i + 1][0] if i + 1 < len(segs) else None
        out += f'<path d="M{x} {y0} l{h / 2} {h / 2} l{-h / 2} {h / 2} Z" fill="{bg}"/>' if nxt is None else (
            f'<rect x="{x}" y="{y0}" width="{h / 2 + 1}" height="{h}" fill="{nxt}"/>'
            f'<path d="M{x} {y0} l{h / 2} {h / 2} l{-h / 2} {h / 2} Z" fill="{bg}"/>'
        )
    return out


def shell(p):
    hide = p["tui"]
    out = powerline(0) + cell(0, 2, "❯", PINE, 700) + typed(2, 2, "dev", p["shell_cmd"])
    return fade(0, hide, out, dur=0.3, out=0.12)


# ---------------------------------------------------------------- dev-header

def header(t0):
    """dev-header: the logo over four rows, the identity and key hints beside it."""
    data = base64.b64encode(LOGO.read_bytes()).decode()
    size = 8 * CW  # maxWidthCells 8 within maxHeightCells 4: the square fits the width
    out = f'<image x="{cx(0)}" y="{top(0) + (4 * RH - size) / 2}" width="{size}" height="{size}" href="data:image/png;base64,{data}"/>'
    indent = 10
    out += spans(indent, 1, [("dev", "acc"), (" general", "c"), (" · Pi 1.8.0", "d")])
    hints = [("escape", "d"), (" interrupt", "m"), (" · ", "m"), ("ctrl+c/ctrl+d", "d"), (" clear/exit", "m"),
             (" · ", "m"), ("/", "d"), (" commands", "m"), (" · ", "m"), ("!", "d"), (" bash", "m")]
    room, fitted = COLS - indent, []
    for s, st in hints:
        if width(fitted) + len(s) > room - 1:
            fitted.append((s[: room - 1 - width(fitted)] + "…", st))
            break
        fitted.append((s, st))
    out += spans(indent, 2, fitted)
    return fade(t0, None, out, dur=0.3, rise=6)


# ---------------------------------------------------------------- transcript

def transcript(p):
    """Header, questions and replies on virtual rows, scrolled so the newest line sits
    right above the hush band while dev works and above the editor once it settles."""
    rows_used = 5  # header rows and the spacer below it
    content = [(p["tui"], rows_used)]
    body = header(p["tui"])
    for turn in p["turns"]:
        r = rows_used + 1  # spacer, then the user message: one padded row each side
        q = turn["q"]
        body += fade(turn["enter"], None,
                     f'<rect x="{cx(0)}" y="{top(r)}" width="{COLS * CW}" height="{3 * RH}" fill="{SURFACE}"/>'
                     + cell(1, r + 1, q, TEXT), rise=8)
        rows_used = r + 3
        content.append((turn["enter"], rows_used))
        reply_top = rows_used  # assistant spacer row, then the lines
        n = len(turn["reply"])
        body += fade(turn["settle"], None,
                     f'<rect x="{cx(0)}" y="{top(reply_top)}" width="{COLS * CW}" height="{(n + 1) * RH}" fill="{REPLY_BG}"/>', dur=0.3)
        for i, (parts, t) in enumerate(zip(turn["reply"], turn["lines"])):
            assert width(parts) <= COLS - 2, (width(parts), parts)
            body += fade(t, None, spans(1, reply_top + 1 + i, parts), dur=0.2, rise=4)
            content.append((t, reply_top + 2 + i))
        rows_used = reply_top + 1 + n

    def view(t):
        return VIEW_WORKING if any(a <= t < b for a, b in working(p)) else VIEW_IDLE

    # Each change eases over 0.25 s. One arriving mid-ease retargets that ease and
    # extends it, so the scroll keeps up with streamed lines instead of queueing behind.
    events = sorted({t for t, _ in content} | {b for _, b in working(p)})
    frames, last, free = [], 0, 0.0
    for t in events:
        used = max(r for tc, r in content if tc <= t)
        scroll = max(0, used - view(t))
        if scroll != last:
            if t < free:
                frames[-1] = (t + 0.25, f"0 {-scroll * RH}")
            else:
                frames += [(t, f"0 {-last * RH}"), (t + 0.25, f"0 {-scroll * RH}")]
            last, free = scroll, t + 0.25
    clip = f'<clipPath id="view"><rect x="0" y="{top(0)}" width="{WIN_W}" height="{VIEW_IDLE * RH}"/></clipPath>'
    move = eased("transform", frames or [(0, "0 0")], tag="animateTransform", extra='type="translate" ')
    return clip + f'<g clip-path="url(#view)"><g>{move}{body}</g></g>'


# ---------------------------------------------------------------- dev-hush band

LEAF = "#80d450"
STEM = "#529c3e"
GLINT = "#f5f5eb"
EVE_EYE = "#60d6ff"
THRUSTER = "#82cdff"
SHADOW = "#141220"


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, k):
    a, b = rgb(a), rgb(b)
    return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(a, b))


RIM = mix(GOLD, ROSE, 0.3)
BAND_PERIOD = 20.0  # one there-and-back of the chase, as in dev-hush


def hush_hash(n):
    s = math.sin(n * 127.1 + 311.7) * 43758.5453
    return s - math.floor(s)


def wall_e_shapes():
    """WALL-E in local units facing right, origin on the ground (dev-hush characters.ts).
    Returns (body, accents): body shapes take the silhouette colour from `color`."""
    def rrect(x0, y0, x1, y1, r):
        return f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" rx="{r}"/>'

    def capsule(x0, y0, x1, y1, r):
        return f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="currentColor" stroke-width="{2 * r}" stroke-linecap="round"/>'

    body = (
        '<path d="M-25 -3 H25 L21 -23 H-21 Z" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'
        '<path d="M-28 0 H28 L23 -21 H-23 Z" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'
        + "".join(rrect(x - 1.2, -22.6, x + 1.2, -20, 0.6) for x in range(-20, 21, 5))
        + capsule(8, -46, 30, -50, 2.4)
        + rrect(-21, -61, 21, -23, 2.5) + rrect(-21, -63, 21, -58, 1.5)
        + capsule(5, -61, 8, -72, 2.6)
        + rrect(-3, -88, 15, -72, 5.5) + rrect(7, -87, 27, -70.5, 6) + rrect(8, -89.5, 25, -86.5, 1.4)
        + rrect(29, -60, 39, -43, 1.8) + rrect(29, -49, 46, -43, 3)
        + '<ellipse cx="34" cy="-60" rx="5" ry="1.6"/>'
        + capsule(10, -43, 31, -47, 2.8) + rrect(29, -51, 35, -44, 1.5)
    )
    accents = (
        f'<circle cx="22" cy="-80.6" r="1.5" fill="{GLINT}"/>'
        f'<line x1="34" y1="-60" x2="34.6" y2="-73" stroke="{STEM}" stroke-width="2" stroke-linecap="round"/>'
        f'<ellipse cx="29.6" cy="-72" rx="5.2" ry="2.3" fill="{LEAF}" transform="rotate({math.degrees(-0.55):.1f} 29.6 -72)"/>'
        f'<ellipse cx="39.4" cy="-75" rx="5.6" ry="2.4" fill="{LEAF}" transform="rotate({math.degrees(0.5):.1f} 39.4 -75)"/>'
    )
    return body, accents


def egg(cx_, cy_, rx, ry):
    pts = []
    for i in range(48):
        a = 2 * math.pi * i / 48
        dy = math.sin(a)
        k = 1 - 0.42 * max(0.0, dy) ** 2
        pts.append(f"{cx_ + rx * math.cos(a) * k:.2f} {cy_ + ry * dy:.2f}")
    return f'<path d="M{" L".join(pts)} Z"/>'


def eve_shapes():
    def ell(x, y, rx, ry, rot=0.0, fill=None):
        f = f' fill="{fill}"' if fill else ""
        return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}"{f} transform="rotate({math.degrees(rot):.1f} {x} {y})"/>'

    body = (
        ell(-8, -37, 4, 15, 0.38) + egg(0, -31, 15.5, 30) + ell(1.5, -72, 14, 10.5) + ell(-4, -36, 4.6, 16, 0.32)
    )
    accents = (
        '<circle cx="0" cy="2" r="15" fill="url(#thruster)"/>'
        + ell(4.2, -71.6, 3.6, 2.4, 0.18, EVE_EYE).replace("/>", ' opacity="0.35"/>')
        + ell(10.4, -71.6, 3.6, 2.4, -0.18, EVE_EYE).replace("/>", ' opacity="0.35"/>')
        + ell(4.2, -71.6, 2.6, 1.6, 0.18, EVE_EYE) + ell(10.4, -71.6, 2.6, 1.6, -0.18, EVE_EYE)
    )
    return body, accents


def chase(scene_t, band_w, band_h):
    """Positions of WALL-E and EVE at scene time t, as dev-hush's renderBacklit computes them."""
    s = 0.8 * band_h / 92
    leg = BAND_PERIOD / 2
    margin = 50 * s
    run = band_w - 2 * margin

    def at(tt):
        phase = math.pi * tt / leg
        x = margin + run * (0.5 - 0.5 * math.cos(phase))
        sn = math.sin(phase)
        return x, (1 if sn >= 0 else -1), 0.14 + 0.86 * abs(sn) ** 0.6

    ex, ef, esq = at(scene_t + leg * 0.15)
    wx, wf, wsq = at(scene_t + leg * 0.15 - 1.6)
    apart = (ex - wx) / (46 * s)
    meet = math.exp(-apart * apart) if ef != wf else 0
    hop = 34 * meet
    ground = 0.93 * band_h
    ey = ground - (16 + 3 * math.sin(scene_t * 2.1) + hop) * s
    lean = 0.14 * esq - hop * 0.004 * ef
    return {"s": s, "ground": ground, "wall": (wx, wf * wsq), "eve": (ex, ey, ef * esq, lean)}


def hush_band(p):
    """The dev-hush working scene in the four rows above the editor, shown while one
    agent run is active. Scene time only advances while it is shown, so every working
    period resumes the chase where the previous one froze."""
    bw, bh = COLS * CW, BAND_ROWS * RH
    x0, y0 = cx(0), top(BAND_TOP)
    sun_x, horizon = bw * 0.68, 0.93 * bh

    # Backdrop: glow, half-sunk sun, low skyline, the horizon glowing only near the sun.
    towers = ""
    spacing = 0.75 * bh
    for i in range(-1, math.ceil(bw / spacing) + 2):
        if hush_hash(71 + i * 3.1) < 0.12:
            continue
        w = spacing * (0.45 + 0.5 * hush_hash(71 + i * 5.7))
        x = i * spacing + spacing * 0.3 * hush_hash(71 + i * 1.3)
        h = 0.08 * bh + (0.26 - 0.08) * bh * hush_hash(71 + i * 7.9)
        tilt = (hush_hash(71 + i * 2.2) - 0.5) * w * 0.25
        towers += (f'<path d="M{x:.1f} {horizon + 2:.1f} H{x + w:.1f} V{horizon - h + tilt:.1f} '
                   f'L{x + w / 2:.1f} {horizon - h - w * 0.06:.1f} L{x:.1f} {horizon - h - tilt:.1f} Z"/>')
    backdrop = (
        f'<rect width="{bw}" height="{bh}" fill="{BASE}"/>'
        f'<circle cx="{sun_x}" cy="{horizon}" r="{bh * 1.6}" fill="url(#glow)"/>'
        f'<circle cx="{sun_x}" cy="{horizon}" r="{bh * 0.26}" fill="{mix(GOLD, ROSE, 0.35)}"/>'
        f'<g fill="{mix(BASE, LOVE, 0.12)}">{towers}</g>'
        f'<rect y="{horizon}" width="{bw}" height="{bh - horizon}" fill="{BASE}"/>'
        f'<rect y="{horizon}" width="{bw}" height="1" fill="url(#horizon)"/>'
    )

    # Sample the chase at 10 Hz of video time inside each working period.
    # Start mid-run rather than turning at the edge, so the first glimpse is the chase.
    periods, samples, scene_t = working(p), [], 2.4
    for a, b in periods:
        n = max(1, round((b - a) / 0.1))
        for i in range(n + 1):
            t = a + (b - a) * i / n
            samples.append((t, scene_t + (t - a), chase(scene_t + (t - a), bw, bh)))
        scene_t += b - a
    s = samples[0][2]["s"]

    def track(fn):
        return [(t, fn(c)) for t, _, c in samples]

    def rim_of(x):
        near = math.exp(-(((x - sun_x) / (bw * 0.45)) ** 2))
        return 0.35 + 0.65 * near, (1 if sun_x - x >= 0 else -1)

    wall_body, wall_acc = wall_e_shapes()
    eve_body, eve_acc = eve_shapes()
    defs = (f'<g id="wb">{wall_body}</g><g id="wa">{wall_acc}</g>'
            f'<g id="eb">{eve_body}</g><g id="ea">{eve_acc}</g>')

    def figure(pos, scale, rotate, body, acc):
        rim_op = track(lambda c: f"{rim_of(pos(c)[0])[0]:.2f}")
        rim_dx = track(lambda c: f"{rim_of(pos(c)[0])[1]} -0.6")
        place = anim("transform", track(lambda c: f"{pos(c)[0]:.1f} {pos(c)[1]:.1f}"), tag="animateTransform", extra='type="translate" ')
        flip = anim("transform", track(lambda c: f"{scale(c) * s:.3f} {s:.3f}"), tag="animateTransform", extra='type="scale" ')
        turn = anim("transform", track(lambda c: f"{math.degrees(rotate(c)):.1f}"), tag="animateTransform", extra='type="rotate" ') if rotate else ""
        inner = lambda content: f'<g>{place}<g>{flip}<g>{turn}{content}</g></g></g>'
        rim = (f'<g color="{RIM}" fill="{RIM}" opacity="0.5">{anim("opacity", rim_op)}'
               f'<g>{anim("transform", rim_dx, tag="animateTransform", extra="type=\"translate\" ")}'
               f'{inner(f"<use href=\"#{body}\"/><use href=\"#{acc}\"/>")}</g></g>')
        solid = f'<g color="{SHADOW}" fill="{SHADOW}">{inner(f"<use href=\"#{body}\"/>")}</g>{inner(f"<use href=\"#{acc}\"/>")}'
        return rim + solid

    wall = figure(lambda c: (c["wall"][0], c["ground"]), lambda c: c["wall"][1], None, "wb", "wa")
    eve = figure(lambda c: (c["eve"][0], c["eve"][1]), lambda c: c["eve"][2], lambda c: c["eve"][3], "eb", "ea")

    show = eased("opacity", [(0, 0)] + [f for a, b in periods for f in ((a, 0), (a + 0.25, 1), (b, 1), (b + 0.12, 0))])
    # A clipPath rather than a nested <svg>: Chrome gives a nested <svg> its own timeline.
    defs += f'<clipPath id="band"><rect width="{bw}" height="{bh}"/></clipPath>'
    return defs, (f'<g opacity="0" transform="translate({x0} {y0})">{show}'
                  f'<g clip-path="url(#band)">{backdrop}{wall}{eve}</g></g>')


# ---------------------------------------------------------------- dev-footer

def icon_folder(col, row, color=PINE):
    x, y = cx(col), top(row) + 4
    return f'<path d="M{x} {y + 2} q0 -1.5 1.5 -1.5 h3 l1.5 1.8 h4.5 q1.5 0 1.5 1.5 v6.2 q0 1.5 -1.5 1.5 h-9 q-1.5 0 -1.5 -1.5 Z" fill="{color}"/>'


def icon_branch(col, row, color=IRIS):
    x, y = cx(col) + 3, top(row) + 10
    return (f'<g stroke="{color}" stroke-width="1.3" fill="none"><circle cx="{x}" cy="{y + 4.5}" r="1.5"/>'
            f'<circle cx="{x}" cy="{y - 4.5}" r="1.5"/><circle cx="{x + 5}" cy="{y - 3}" r="1.5"/>'
            f'<path d="M{x} {y - 3} V{y + 3} M{x + 5} {y - 1.5} c0 3 -5 2 -5 4.5"/></g>')


def icon_brain(col, row, color=PINE):
    x, y = cx(col) + 4, top(row) + 10
    return (f'<g fill="{color}"><path d="M{x - 0.6} {y - 6} c-2.6 0 -4.6 1.6 -4.6 3.8 c-1.2 0.8 -1.4 3.4 0 4.4 '
            f'c0 2 1.8 3.8 4.6 3.8 Z"/><path d="M{x + 0.6} {y - 6} c2.6 0 4.6 1.6 4.6 3.8 c1.2 0.8 1.4 3.4 0 4.4 '
            f'c0 2 -1.8 3.8 -4.6 3.8 Z"/></g>')


def icon_clock(col, row, color=FOAM):
    x, y = cx(col) + 4, top(row) + 10
    return (f'<circle cx="{x}" cy="{y}" r="5.5" fill="{color}"/>'
            f'<path d="M{x} {y - 3} V{y} L{x + 2.2} {y + 1.4}" stroke="{BASE}" stroke-width="1.3" fill="none" stroke-linecap="round"/>')


def editor(p):
    """The editor between rose borders (thinking level high), with Wall-E's questions typed in."""
    out = hline(EDIT_TOP, ROSE) + hline(EDIT_BOTTOM, ROSE)
    xs = [(0, cx(1))]
    for turn in p["turns"]:
        for i, ch in enumerate(turn["q"]):
            if ch != " ":
                out += f'<g opacity="0">{vis(turn["times"][i], turn["enter"])}{cell(1 + i, EDIT_ROW, ch)}</g>'
        xs += [(t, cx(2 + i)) for i, t in enumerate(turn["times"])] + [(turn["enter"], cx(1))]
    out += (f'<rect x="{cx(1)}" y="{top(EDIT_ROW) + 2}" width="{CW}" height="{RH - 4}" fill="{TEXT}">'
            f'{anim("x", xs, "discrete")}</rect>')
    return out


def subagents(p):
    """dev-footer's list of background children: spinner while running, ✓ once done,
    kept until the next message from the owner."""
    out = ""
    turns = p["turns"]
    for k, turn in enumerate(turns):
        until = turns[k + 1]["enter"] if k + 1 < len(turns) else None
        for i, (title, task, start, done, turns_n) in enumerate(turn["children"]):
            row = LIST[i]
            spinner = cycle([cell(0, row, ch, IRIS) for ch in "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"], 1.0)
            # Running crossfades to done; the whole row fades in on start and out on `until`.
            body = fade(start, done, spinner + cell(3, row, title, IRIS, 700), dur=0, out=0.2)
            body += fade(done, None, cell(0, row, "✓", FOAM) + cell(3, row, title, SUBTLE, 700), dur=0.2)
            body += cell(13, row, task, SUBTLE)
            secs = math.ceil(done - start)
            for sec in range(secs + 1):
                t0 = start + sec
                t1 = min(start + sec + 1, done) if sec < secs else None
                if t0 > done and sec < secs:
                    break
                n = max(1, round(turns_n * min(sec, done - start) / (done - start)))
                right = f"sonnet-5-5 · ↻ {n} · {12 if sec else 4}% · 0m {sec:02d}s"
                body += gate(t0 if sec < secs else done, t1, cell(COLS - len(right), row, right, SUBTLE))
            out += fade(start, until, body, dur=0.2, rise=4)
    return out


def gauge(col, row, percent, cells=10):
    filled = round(percent / 100 * cells)
    y = top(row) + 10
    x0, xm, x1 = cx(col), cx(col + filled), cx(col + cells)
    return (f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="{OVERLAY}" stroke-width="1.2"/>'
            + (f'<line x1="{x0}" y1="{y}" x2="{xm}" y2="{y}" stroke="{PINE}" stroke-width="2.2"/>' if filled else ""))


SPARK = "⡀⣀⣄⣤⣦⣶⣷⣿"


def hud(p):
    """dev-footer's HUD: place and model on the first row, telemetry on the second."""
    left = (icon_folder(0, HUD1) + cell(3, HUD1, "taekwondodev", TEXT, 700)
            + icon_branch(18, HUD1) + cell(21, HUD1, "main", TEXT))
    model, thinking = "claude-opus-5-5", "high"  # dev-footer shows the raw model id
    right = (cell(COLS - len(thinking) - 2 - len(model), HUD1, model, TEXT)
             + cell(COLS - len(thinking), HUD1, thinking, ROSE))
    out = gate(p["tui"], None, left + right)

    # Telemetry phases: before the first reply, then after each settle until the next.
    settles = [turn["settle"] for turn in p["turns"]]
    phases = [(p["tui"], settles[0], 3, None)] + [
        (s, settles[i + 1] if i + 1 < len(settles) else None, TELEMETRY[i], i) for i, s in enumerate(settles)
    ]
    for start, end, tel, idx in phases:
        if idx is None:
            pct, cost, hit, runs = tel, None, None, []
        else:
            pct, cost, hit, _ = tel
            runs = [x[3] for x in TELEMETRY[: idx + 1]]
        # Build right-aligned groups from the right edge, three spaces apart.
        groups = []
        if runs:
            peak = max(runs)
            spark = "".join(SPARK[round(r / peak * (len(SPARK) - 1))] for r in runs)
            groups.append(("spark", spark))
        if cost is not None:
            groups.append(("clock", "5:00"))
            groups.append(("hit", f"{hit:.1f}%"))
            groups.append(("cost", f"${cost:.2f}"))
        groups.append(("ctx", f"{pct}%"))
        col = COLS
        body = ""
        clock_col = None
        for kind, s in groups:
            col -= len(s)
            if kind == "spark":
                body += cell(col, HUD2, s[:-1], SUBTLE) + cell(col + len(s) - 1, HUD2, s[-1], FOAM)
            elif kind == "clock":
                clock_col = col
                col -= 3
                body += icon_clock(col, HUD2)
            elif kind == "hit":
                body += cell(col, HUD2, s, SUBTLE)
            elif kind == "cost":
                body += cell(col, HUD2, s, TEXT)
            elif kind == "ctx":
                body += cell(col, HUD2, s, TEXT)
                col -= 11
                body += gauge(col, HUD2, pct)
                col -= 3
                body += icon_brain(col, HUD2)
            col -= 3
        if clock_col is not None:  # the cache clock counts down once a second
            stop = end if end is not None else LOOP
            sec = 0
            while start + sec < stop:
                left_s = 300 - sec
                last = start + sec + 1 >= stop
                body += gate(start + sec, None if last else start + sec + 1,
                             cell(clock_col, HUD2, f"{left_s // 60}:{left_s % 60:02d}", SUBTLE))
                sec += 1
        # Values change in place: the old ones leave before the new ones arrive, so they never overlap.
        out += fade(start + 0.08, end, body, dur=0.22, out=0.08)
    return out


def title_bar(p):
    """Rex's title: the shell's directory, then terminal-status-title's `<status> | name`."""
    mid = WIN_W / 2
    out = fade(0, p["tui"], f'<text x="{mid}" y="22" fill="{SUBTLE}" font-size="12" text-anchor="middle">'
               '~/Developer/taekwondodev</text>', dur=0.3, out=0.12)
    name = lambda t0, t1: fade(t0, t1, f'<text x="{mid - 34}" y="22" fill="{SUBTLE}" font-size="12">| taekwondodev</text>')
    out += name(p["tui"], None)
    glyph = lambda t0, t1, ch, color: fade(t0, t1, f'<text x="{mid - 50}" y="22" fill="{color}" font-size="12">{ch}</text>')
    out += glyph(p["tui"], p["turns"][0]["enter"], "○", SUBTLE)
    for k, (a, b) in enumerate(working(p)):
        nxt = p["turns"][k + 1]["enter"] if k + 1 < len(p["turns"]) else None
        spin = cycle([f'<text x="{mid - 50}" y="22" fill="{IRIS}" font-size="12">{ch}</text>' for ch in "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"], 1.2)
        out += fade(a, b, spin, dur=0.15, out=0.12)
        out += glyph(b, nxt, "✓", FOAM)
    return out


# ---------------------------------------------------------------- Wall-E

def wallee(p):
    """Wall-E at his keyboard: hands alternate on every key, eyes drop to the keys while
    typing and lift back to the screen, and he recognises himself in the first reply."""
    yellow, rust, steel, dark = GOLD, "#b4743a", "#8a8799", "#56526e"
    rest, lift = 8, 1

    def hands(first):
        keys = sorted(KEYS)
        frames = [(0, rest)]
        for i, t in enumerate(keys):
            frames.append((t, lift if (i + first) % 2 == 0 else rest))
            if i + 1 == len(keys) or keys[i + 1] - t > 0.2:  # end of a burst: both hands down
                frames.append((t + 0.09, rest))
        return frames

    look = [(0, "-3 -1")]
    bursts, cur = [], [KEYS[0], KEYS[0]]
    for t in KEYS[1:]:
        if t - cur[1] < 0.5:
            cur[1] = t
        else:
            bursts.append(cur)
            cur = [t, t]
    bursts.append(cur)
    for a, b in bursts:
        look += [(a - 0.3, "-3 -1"), (a - 0.1, "0 3"), (b + 0.1, "0 3"), (b + 0.35, "-3 -1")]

    def arm(side, first):
        s = -1 if side == "l" else 1
        frames = hands(first)
        d = lambda hy: f"M{36 * s} -64 L{50 * s} -34 L{28 * s} {hy}"
        tube = lambda color, w: (
            f'<path d="{d(rest)}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round">'
            f'{anim("d", [(t, d(v)) for t, v in frames], "discrete")}</path>'
        )
        return (
            tube(rust, 10) + tube(yellow, 5)
            + f'<circle cx="{50 * s}" cy="-34" r="4" fill="{steel}" stroke="{dark}" stroke-width="1.5"/>'
            f'<rect x="{28 * s - 9}" y="{rest - 4}" width="18" height="10" rx="3" fill="{steel}" stroke="{dark}" stroke-width="1.5">'
            f'{anim("y", [(t, v - 4) for t, v in frames], "discrete")}</rect>'
        )

    def eye(cx_, angle):
        return (
            f'<g transform="translate({cx_} -126) rotate({angle})">'
            f'<rect x="-19" y="-15" width="38" height="30" rx="11" fill="{steel}" stroke="{dark}" stroke-width="2"/>'
            f'<circle r="11" fill="{BASE}" stroke="{dark}" stroke-width="2"/>'
            f'<circle r="7" fill="none" stroke="{FOAM}" stroke-width="1.5" stroke-opacity="0.6"/>'
            f'<circle cx="-3.5" cy="-3.5" r="2.8" fill="{TEXT}"/>'
            f'<rect x="-19" y="-15" width="38" height="30" rx="11" fill="{steel}" opacity="0">'
            f'<animate attributeName="opacity" values="0;1;0" keyTimes="0;0.94;0.97" calcMode="discrete" dur="4.7s" repeatCount="indefinite"/></rect>'
            f'</g>'
        )

    def tread(s):
        x = 40 if s > 0 else -64
        wheels = "".join(f'<circle cx="{x + 12}" cy="{cy}" r="5" fill="{SURFACE}" stroke="{steel}" stroke-width="1.5"/>' for cy in (-34, -20, -6))
        return f'<rect x="{x}" y="-46" width="24" height="48" rx="10" fill="{OVERLAY}" stroke="{dark}" stroke-width="2"/>{wheels}'

    keys = "".join(
        f'<rect x="{-58 + c * 10 + r * 2}" y="{12 + r * 5}" width="8" height="3" rx="1" fill="{HL_MED}"/>'
        for r in range(2) for c in range(11)
    )
    # "that's me" once dev names Davide: the bubble rises from Wall-E and settles.
    first = p["turns"][0]
    t_b0, t_b1 = first["lines"][0] + 0.5, first["settle"] + 3.2
    bubble = (
        f'<g opacity="0">'
        f'{eased("opacity", [(t_b0, 0), (t_b0 + 0.25, 1), (t_b1, 1), (t_b1 + 0.2, 0)])}'
        f'<g>{eased("transform", [(t_b0, "0 6"), (t_b0 + 0.3, "0 0")], tag="animateTransform", extra='type="translate" ')}'
        f'<path d="M-52 -196 h104 a8 8 0 0 1 8 8 v22 a8 8 0 0 1 -8 8 h-40 l-10 12 l-2 -12 h-52 '
        f'a8 8 0 0 1 -8 -8 v-22 a8 8 0 0 1 8 -8 Z" fill="{SURFACE}" stroke="{OVERLAY}" stroke-width="1.5"/>'
        f'<text x="0" y="-172" fill="{TEXT}" font-size="14" text-anchor="middle">that\'s me</text></g></g>'
    )
    return f"""
<g transform="translate(800 {H - 34}) scale(1.08)" aria-hidden="true">
  <ellipse cx="0" cy="26" rx="86" ry="6" fill="#000" opacity="0.18"/>
  {tread(-1)}{tread(1)}
  <rect x="-40" y="-104" width="80" height="70" rx="5" fill="{yellow}" stroke="{rust}" stroke-width="2"/>
  <rect x="-40" y="-104" width="80" height="9" rx="4" fill="{rust}"/>
  <rect x="-30" y="-88" width="60" height="44" rx="3" fill="none" stroke="{rust}" stroke-width="1.5"/>
  <circle cx="-20" cy="-79" r="4" fill="{LOVE}" stroke="{rust}"/>
  <rect x="-12" y="-82" width="5" height="6" fill="{FOAM}"/><rect x="-5" y="-82" width="5" height="6" fill="{FOAM}"/><rect x="2" y="-82" width="5" height="6" fill="{dark}"/>
  <line x1="-22" y1="-58" x2="22" y2="-58" stroke="{rust}" stroke-width="2"/>
  <rect x="-4" y="-114" width="8" height="12" fill="{steel}" stroke="{dark}" stroke-width="1.5"/>
  <g>{anim("transform", look, tag="animateTransform", extra='type="translate" ')}
    <rect x="-6" y="-122" width="12" height="8" rx="2" fill="{dark}"/>
    {eye(-21, -10)}{eye(21, 10)}
  </g>
  <path d="M-64 4 H64 L74 24 H-74 Z" fill="{SURFACE}" stroke="{OVERLAY}" stroke-width="2"/>
  {keys}
  {arm("l", 0)}{arm("r", 1)}
  {bubble}
</g>"""


# ---------------------------------------------------------------- assembly

def build():
    global LOOP
    p = plan()
    LOOP = round(p["end"], 2)
    band_defs, band = hush_band(p)
    tui_hide = LOOP - 0.45
    tui = transcript(p) + band + editor(p) + subagents(p) + hud(p)
    # Eases in on launch; a slower fade at the end hands the loop back to the shell.
    tui = fade(p["tui"], tui_hide, tui, dur=0.25, out=0.4)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}" font-size="{FS}" xml:space="preserve" role="img" aria-labelledby="title">
<title id="title">Wall-E opens dev, Davide Galdiero's agent distro, and asks it about him: cloud security, dev, rs-auth, orbit, lavagna, security gates and stack</title>
<defs>
  <filter id="shadow" x="-10%" y="-10%" width="120%" height="130%"><feDropShadow dx="0" dy="8" stdDeviation="10" flood-color="#000" flood-opacity="0.35"/></filter>
  <radialGradient id="glow"><stop offset="0" stop-color="{mix(BASE, LOVE, 0.5)}" stop-opacity="0.35"/><stop offset="0.3" stop-color="{mix(BASE, LOVE, 0.5)}" stop-opacity="0.2"/><stop offset="1" stop-color="{mix(BASE, LOVE, 0.5)}" stop-opacity="0"/></radialGradient>
  <linearGradient id="horizon"><stop offset="0" stop-color="{BASE}"/><stop offset="0.48" stop-color="{mix(BASE, mix(GOLD, ROSE, 0.4), 0.85)}"/><stop offset="0.88" stop-color="{BASE}"/></linearGradient>
  <radialGradient id="thruster"><stop offset="0" stop-color="{THRUSTER}" stop-opacity="0.5"/><stop offset="1" stop-color="{THRUSTER}" stop-opacity="0"/></radialGradient>
  {band_defs}
</defs>
<g filter="url(#shadow)"><rect x="1" y="1" width="{WIN_W - 2}" height="{H - 12}" rx="12" fill="{BASE}" stroke="{OVERLAY}" stroke-width="1.5"/></g>
<path d="M1.75 13 a11.25 11.25 0 0 1 11.25 -11.25 H{WIN_W - 13} a11.25 11.25 0 0 1 11.25 11.25 V{TITLE_H} H1.75 Z" fill="{TITLE_BAR}"/>
<line x1="1.75" y1="{TITLE_H}" x2="{WIN_W - 1.75}" y2="{TITLE_H}" stroke="{OVERLAY}" stroke-width="1"/>
<circle cx="22" cy="17" r="6" fill="#ff5f57"/><circle cx="42" cy="17" r="6" fill="#febc2e"/><circle cx="62" cy="17" r="6" fill="#28c840"/>
{title_bar(p)}
{shell(p)}
{tui}
{wallee(p)}
</svg>
"""


if __name__ == "__main__":
    out = HERE / "terminal.svg"
    out.write_text(build(), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, loop {LOOP}s)")
