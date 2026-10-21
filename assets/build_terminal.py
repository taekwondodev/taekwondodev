#!/usr/bin/env python3
"""Generate assets/terminal.svg, the animated banner of the GitHub profile README.

Every animation is SMIL with the same duration (LOOP) and begin time, so the
scenes stay in sync on every repeat. Times below are seconds inside one loop.
Wall-E (the profile picture) sits at the keyboard and types every prompt.
Run: python3 assets/build_terminal.py
"""
from pathlib import Path
from xml.sax.saxutils import escape

LOOP = 32.0
W, H = 900, 340
CW = 9.6  # forced advance per typed character (textLength), font-independent
CPS = 18  # typing speed, characters per second
FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

BG, BAR, BORDER = "#0d1117", "#161b22", "#30363d"
FG, DIM, WHITE = "#c9d1d9", "#8b949e", "#f0f6fc"
GREEN, CYAN, PURPLE, ORANGE = "#3fb950", "#58a6ff", "#bc8cff", "#d29922"

X0 = 40  # left margin of the terminal content
WALLE = (800, 300)  # Wall-E origin: centre of the treads' base
TYPING = []  # (start, chars) of every typed command, filled by prompt()


def anim(attr, frames, mode="linear", tag="animate", extra=""):
    """SMIL animation from (seconds, value) pairs given in non-decreasing time."""
    frames = list(frames)
    if frames[0][0] > 0:
        frames.insert(0, (0, frames[0][1]))
    if frames[-1][0] < LOOP:
        frames.append((LOOP, frames[-1][1]))
    times = [min(t / LOOP, 1) for t, _ in frames]
    times[0], times[-1] = 0, 1
    return (
        f'<{tag} attributeName="{attr}" {extra}dur="{LOOP}s" repeatCount="indefinite" '
        f'calcMode="{mode}" values="{";".join(str(v) for _, v in frames)}" '
        f'keyTimes="{";".join(f"{t:.4f}" for t in times)}"/>'
    )


def show(t0, t1=None, fade=0.25):
    """Opacity animation: fade in at t0, optionally fade out at t1."""
    frames = [(t0, 0), (t0 + 0.12, 1)]
    if t1 is not None:
        frames += [(t1, 1), (t1 + fade, 0)]
    return anim("opacity", frames)


def text(x, y, body, t0, fill=FG, size=16, weight=400, extra=""):
    """A line that appears at t0; body may contain <tspan> markup."""
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" font-weight="{weight}" '
        f'opacity="0" {extra}>{body}{show(t0)}</text>'
    )


def span(s, fill):
    return f'<tspan fill="{fill}">{escape(s)}</tspan>'


def row(y, name, rest, t0, color=PURPLE):
    """An output line with an aligned label column."""
    return text(X0 + 16, y, span(name, color), t0) + text(X0 + 96, y, rest, t0)


def prompt(y, cmd, t0):
    """A prompt whose command is typed from t0. Returns (svg, typing end time)."""
    n, cid = len(cmd), f"clip{int(t0 * 100)}"
    TYPING.append((t0, n))
    x = X0 + 2 * CW
    steps = [(t0 + i / CPS, round(i * CW, 1)) for i in range(n + 1)]
    end = steps[-1][0]
    # The clip window slides right instead of growing from width 0: Safari
    # ignores an empty clipPath and would show the whole command up front.
    full = round(n * CW, 1)
    svg = f"""
<clipPath id="{cid}"><rect x="{x - full}" y="{y - 18}" height="26" width="{full}">{anim("x", [(t, round(x - full + w, 1)) for t, w in steps], "discrete")}</rect></clipPath>
{text(X0, y, span("❯", GREEN), t0 - 0.6)}
<text x="{x}" y="{y}" fill="{WHITE}" font-size="16" textLength="{n * CW:.1f}" lengthAdjust="spacing" clip-path="url(#{cid})">{escape(cmd)}</text>
<rect y="{y - 14}" width="9" height="18" fill="{FG}" opacity="0">
  {anim("x", [(t, round(x + w, 1)) for t, w in steps], "discrete")}
  {anim("opacity", [(t0 - 0.6, 0), (t0 - 0.6, 0.8), (end + 0.3, 0.8), (end + 0.3, 0)], "discrete")}
</rect>"""
    return svg, end


def scene(t0, t1, body):
    return f'<g opacity="0">{show(t0, t1)}{body}\n</g>'


def bar(x, y, t0, t1, width=200):
    fill = anim("width", [(t0, 0), (t1, width)])
    color = anim("fill", [(t1 - 0.01, CYAN), (t1, GREEN)], "discrete")
    return (
        f'<rect x="{x}" y="{y - 11}" width="{width}" height="10" rx="5" fill="#21262d"/>'
        f'<rect x="{x}" y="{y - 11}" width="0" height="10" rx="5" fill="{CYAN}">{fill}{color}</rect>'
    )


def draw(d, t0, t1, stroke, width=4, extra=""):
    """Stroke a path progressively between t0 and t1. Hidden until t0, since
    Safari paints the zero-length dash as a dot with round caps."""
    dash = anim("stroke-dashoffset", [(t0, 1), (t1, 0)]) + anim("opacity", [(0, 0), (t0, 1)], "discrete")
    return (
        f'<path d="{d}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" '
        f'stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" {extra}>{dash}</path>'
    )


def chips(items, y, x, t0):
    """A row of coloured pills appearing one after the other from t0."""
    svg = ""
    for i, (name, color) in enumerate(items):
        w, t = len(name) * CW + 32, t0 + i * 0.12
        svg += (
            f'<g opacity="0">{show(t)}<rect x="{x}" y="{y}" width="{w:.1f}" height="32" rx="16" '
            f'fill="{color}" fill-opacity="0.12" stroke="{color}" stroke-width="1.5"/>'
            f'<circle cx="{x + 14}" cy="{y + 16}" r="4" fill="{color}"/>'
            f'<text x="{x + 24}" y="{y + 21}" fill="{color}" font-size="16">{escape(name)}</text></g>'
        )
        x += w + 12
    return svg


def scene_whoami(T):
    p, end = prompt(84, "whoami", T + 0.6)
    bubble = (
        f'<g opacity="0">{show(end + 1.2)}'
        f'<path d="M652 118 h104 a8 8 0 0 1 8 8 v22 a8 8 0 0 1 -8 8 h-14 l14 14 l-28 -14 h-76 '
        f'a8 8 0 0 1 -8 -8 v-22 a8 8 0 0 1 8 -8 Z" fill="{BAR}" stroke="{BORDER}" stroke-width="1.5"/>'
        f'<text x="704" y="142" fill="{FG}" font-size="14" text-anchor="middle">that\'s me</text></g>'
    )
    body = p + bubble + "".join([
        text(X0, 140, "Davide Galdiero", end + 0.3, WHITE, 34, 700),
        text(X0, 174, "Cloud Security · MSc @ UNISA", end + 0.6, CYAN, 20, 600),
        text(X0, 204, "Italy · @taekwondodev", end + 0.8, DIM, 16),
        text(X0, 244, span("✓ ", GREEN) + span("AWS Certified CloudOps Engineer – Associate", FG), end + 1.2),
        text(X0, 284, span("# terminal-first · agents · secure by default", DIM), end + 1.6),
    ])
    return scene(T, T + 5.2, body), T + 5.2


def scene_orbit(T):
    p, end = prompt(84, "openstack orb create --vcpus 2 --memory 2048 --wait", T + 0.4)
    body = p
    body += row(120, "blazar", escape("▸ lease ACTIVE · private flavor"), end + 0.3)
    body += row(148, "heat", escape("▸ stack CREATE_COMPLETE"), end + 0.8)
    body += row(176, "orb", span("▸ ACTIVE", GREEN) + span(" · ssh ubuntu@172.24.4.18", FG), end + 1.3)
    p2, end2 = prompt(222, "openstack orb delete 7f3a", end + 2.0)
    body += p2 + row(254, "orb", escape("▸ stack · lease · flavor · machine → gone"), end2 + 0.3)
    body += text(X0 + 16, 286, span("✓ nothing left behind", GREEN), end2 + 0.8, weight=700)

    # The orb: a ring drawn on reservation, filled once ACTIVE, dissolved on delete.
    r, ring = 40, "M-40 0 a40 40 0 1 0 80 0 a40 40 0 1 0 -80 0"
    gone = anim("opacity", [(end2 + 0.3, 1), (end2 + 0.9, 0)])
    grow = anim("transform", [(end2 + 0.3, 1), (end2 + 0.9, 1.6)], tag="animateTransform", extra='type="scale" ')
    orbit_path = "M-62 0 a62 18 0 1 0 124 0 a62 18 0 1 0 -124 0"
    body += f"""
<g transform="translate(620 170)"><g>{gone}{grow}
  <circle r="{r}" fill="url(#orb)" opacity="0">{anim("opacity", [(end + 1.0, 0), (end + 1.4, 1)])}</circle>
  {draw(ring, end + 0.3, end + 1.0, PURPLE, 3)}
  <g transform="rotate(-18)" opacity="0">{show(end + 1.3)}
    <path d="{orbit_path}" fill="none" stroke="{CYAN}" stroke-width="1.5" stroke-opacity="0.5"/>
    <circle r="4.5" fill="{CYAN}"><animateMotion dur="2.4s" repeatCount="indefinite" path="{orbit_path}"/></circle>
  </g>
  <text y="66" fill="{DIM}" font-size="13" text-anchor="middle" opacity="0">orb 7f3a{show(end + 1.3)}</text>
</g></g>"""
    return scene(T, T + 8.2, body), T + 8.2


def scene_dev(T):
    p, end = prompt(84, "dev --profile cloud-sec", T + 0.4)
    t = end + 0.3
    rows = [("rs-server", "webauthn + jwt", 2.0), ("lavagna", "feedback round", 1.3), ("MonitorVolume", "native OSD", 2.4)]
    body = p + row(120, "pi", escape("▸ session ready"), t)
    body += row(148, "work", escape("▸ spawning 3 background children"), t + 0.25)
    for i, (repo, label, dur) in enumerate(rows):
        y, start = 186 + i * 32, t + 0.5 + i * 0.15
        body += text(X0 + 16, y, span(f"[{i + 1}] ", DIM) + span(repo, WHITE), start)
        body += f'<g opacity="0">{show(start)}{bar(260, y, start + 0.1, start + dur, 160)}</g>'
        body += text(436, y, escape(label), start, DIM)
        body += text(590, y, span("✓ delivered", GREEN), start + dur)
    body += text(X0 + 16, 300, span("workspace ", PURPLE) + span("▸ 3 worktrees · zero overwrites", GREEN), t + 3.5)
    return scene(T, T + 6.4, body), T + 6.4


def scene_pipeline(T):
    p, end = prompt(84, "pipeline --scan DietiEstate25Backend", T + 0.4)
    stages = [("secrets", "GitGuardian"), ("SAST", "SonarCloud + Semgrep"), ("SCA", "Snyk"),
              ("DAST", "OWASP ZAP"), ("container", "Trivy"), ("deps", "Dependabot")]
    body = p
    for i, (stage, tool) in enumerate(stages):
        y, t = 120 + i * 27, end + 0.3 + i * 0.4
        body += text(X0 + 16, y, escape(stage), t, ORANGE)
        body += text(160, y, escape(tool), t, DIM)
        body += f'<text x="400" y="{y}" fill="{DIM}" font-size="16" opacity="0">…{anim("opacity", [(t, 0), (t, 1), (t + 0.3, 1), (t + 0.3, 0)], "discrete")}</text>'
        body += text(400, y, span("✓ pass", GREEN), t + 0.3)
    done = end + 0.3 + len(stages) * 0.4
    body += text(X0 + 16, 296, span("→ 6/6 gates green · docker push · deploy to kind", GREEN), done + 0.2, weight=700)
    shield = "M0 -86 L66 -62 V-4 C66 38 36 66 0 82 C-36 66 -66 38 -66 -4 V-62 Z"
    body += f'<g transform="translate(590 180)">'
    body += f'<path d="{shield}" fill="{GREEN}" opacity="0">{anim("opacity", [(done, 0), (done + 0.4, 0.12)])}</path>'
    body += draw(shield, end + 0.3, done, GREEN)
    body += draw("M-26 -2 L-7 17 L28 -22", done, done + 0.4, GREEN, 7) + "</g>"
    return scene(T, T + 6.4, body), T + 6.4


def scene_stack(T):
    p, end = prompt(84, "ls ~/stack", T + 0.4)
    langs = [("Java", "#b07219"), ("Python", "#4b8bbe"), ("Rust", "#dea584"),
             ("Go", "#00add8"), ("TypeScript", "#3178c6"), ("Swift", "#f05138")]
    cloud = [("AWS", "#ff9900"), ("Docker", "#2496ed"), ("Kubernetes", "#326ce5"), ("GitHub Actions", "#8b949e")]
    body = p + chips(langs, 104, X0 + 16, end + 0.3) + chips(cloud, 144, X0 + 16, end + 0.9)
    p2, end2 = prompt(214, "cat ~/.now", end + 2.0)
    body += p2 + text(X0 + 16, 244, escape("building orbit: ephemeral sandboxes on OpenStack,"), end2 + 0.3)
    body += text(X0 + 16, 268, escape("and dev: my terminal-first agent distro on Pi."), end2 + 0.4)
    body += text(X0, 306, span("❯", GREEN), end2 + 1.0)
    body += (
        f'<g opacity="0">{show(end2 + 1.0)}<rect x="{X0 + 2 * CW}" y="292" width="9" height="18" fill="{FG}" opacity="0">'
        f'<animate attributeName="opacity" values="0.8;0.8;0;0" keyTimes="0;0.5;0.5;1" calcMode="discrete" dur="1s" repeatCount="indefinite"/></rect></g>'
    )
    return scene(T, LOOP - 0.3, body), LOOP


def wallee():
    """Wall-E at a keyboard: hands alternate on every typed character, eyes
    drop to the keys while typing and lift back to the screen afterwards."""
    yellow, rust, steel, dark = "#e3b341", "#9e6a03", "#6e7681", "#484f58"
    rest, lift = 8, 1  # hand height on the keys and when raised

    def hands(first):
        frames = [(0, rest)]
        for t0, n in TYPING:
            frames += [(t0 + i / CPS, lift if (i + first) % 2 == 0 else rest) for i in range(n)]
            frames.append((t0 + n / CPS, rest))
        return frames

    look = [(0, "-3 -1")]
    for t0, n in TYPING:
        look += [(t0 - 0.25, "-3 -1"), (t0, "0 3"), (t0 + n / CPS, "0 3"), (t0 + n / CPS + 0.3, "-3 -1")]

    def arm(side, first):
        s = -1 if side == "l" else 1
        frames = hands(first)
        d = lambda hy: f"M{36 * s} -64 L{50 * s} -34 L{28 * s} {hy}"
        tube = lambda color, width: (
            f'<path d="{d(rest)}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">'
            f'{anim("d", [(t, d(v)) for t, v in frames], "discrete")}</path>'
        )
        return (
            tube(rust, 10) + tube(yellow, 5)
            + f'<circle cx="{50 * s}" cy="-34" r="4" fill="{steel}" stroke="{dark}" stroke-width="1.5"/>'
            f'<rect x="{28 * s - 9}" y="{rest - 4}" width="18" height="10" rx="3" fill="{steel}" stroke="{dark}" stroke-width="1.5">'
            f'{anim("y", [(t, v - 4) for t, v in frames], "discrete")}</rect>'
        )

    def eye(cx, angle):
        return (
            f'<g transform="translate({cx} -126) rotate({angle})">'
            f'<rect x="-19" y="-15" width="38" height="30" rx="11" fill="{steel}" stroke="{dark}" stroke-width="2"/>'
            f'<circle r="11" fill="{BG}" stroke="{dark}" stroke-width="2"/>'
            f'<circle r="7" fill="none" stroke="{CYAN}" stroke-width="1.5" stroke-opacity="0.6"/>'
            f'<circle cx="-3.5" cy="-3.5" r="2.8" fill="{WHITE}"/>'
            f'<rect x="-19" y="-15" width="38" height="30" rx="11" fill="{steel}" opacity="0">'
            f'<animate attributeName="opacity" values="0;1;0" keyTimes="0;0.94;0.97" calcMode="discrete" dur="4.7s" repeatCount="indefinite"/></rect>'
            f'</g>'
        )

    def tread(s):
        x = 40 if s > 0 else -64
        wheels = "".join(f'<circle cx="{x + 12}" cy="{cy}" r="5" fill="#21262d" stroke="{steel}" stroke-width="1.5"/>' for cy in (-34, -20, -6))
        return f'<rect x="{x}" y="-46" width="24" height="48" rx="10" fill="{BORDER}" stroke="{dark}" stroke-width="2"/>{wheels}'

    keys = "".join(
        f'<rect x="{-58 + c * 10 + r * 2}" y="{12 + r * 5}" width="8" height="3" rx="1" fill="{BORDER}"/>'
        for r in range(2) for c in range(11)
    )
    x, y = WALLE
    return f"""
<g transform="translate({x} {y})" aria-hidden="true">
  {tread(-1)}{tread(1)}
  <rect x="-40" y="-104" width="80" height="70" rx="5" fill="{yellow}" stroke="{rust}" stroke-width="2"/>
  <rect x="-40" y="-104" width="80" height="9" rx="4" fill="{rust}"/>
  <rect x="-30" y="-88" width="60" height="44" rx="3" fill="none" stroke="{rust}" stroke-width="1.5"/>
  <circle cx="-20" cy="-79" r="4" fill="{ORANGE}" stroke="{rust}"/>
  <rect x="-12" y="-82" width="5" height="6" fill="{GREEN}"/><rect x="-5" y="-82" width="5" height="6" fill="{GREEN}"/><rect x="2" y="-82" width="5" height="6" fill="{dark}"/>
  <line x1="-22" y1="-58" x2="22" y2="-58" stroke="{rust}" stroke-width="2"/>
  <rect x="-4" y="-114" width="8" height="12" fill="{steel}" stroke="{dark}" stroke-width="1.5"/>
  <g>{anim("transform", look, tag="animateTransform", extra='type="translate" ')}
    <rect x="-6" y="-122" width="12" height="8" rx="2" fill="{dark}"/>
    {eye(-21, -10)}{eye(21, 10)}
  </g>
  <path d="M-64 4 H64 L74 24 H-74 Z" fill="{BAR}" stroke="{BORDER}" stroke-width="2"/>
  {keys}
  {arm("l", 0)}{arm("r", 1)}
</g>"""


def build():
    TYPING.clear()
    scenes, t = [], 0.0
    for make in (scene_whoami, scene_orbit, scene_dev, scene_pipeline, scene_stack):
        svg, t = make(t)
        scenes.append(svg)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}" role="img" aria-labelledby="title">
<title id="title">Davide Galdiero — Cloud Security · MSc @ UNISA</title>
<defs>
  <radialGradient id="orb" cx="0.35" cy="0.35"><stop offset="0" stop-color="#e2c5ff"/><stop offset="0.55" stop-color="{PURPLE}" stop-opacity="0.75"/><stop offset="1" stop-color="#1f6feb" stop-opacity="0.35"/></radialGradient>
</defs>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="2"/>
<path d="M1 13 a12 12 0 0 1 12 -12 H{W - 13} a12 12 0 0 1 12 12 V40 H1 Z" fill="{BAR}"/>
<line x1="1" y1="40" x2="{W - 1}" y2="40" stroke="{BORDER}" stroke-width="1"/>
<circle cx="24" cy="21" r="6" fill="#ff5f57"/><circle cx="44" cy="21" r="6" fill="#febc2e"/><circle cx="64" cy="21" r="6" fill="#28c840"/>
<text x="{W / 2}" y="26" fill="{DIM}" font-size="13" text-anchor="middle">davide@cloud-sec: ~</text>
{"".join(scenes)}
{wallee()}
</svg>
"""


if __name__ == "__main__":
    out = Path(__file__).with_name("terminal.svg")
    out.write_text(build(), encoding="utf-8")
    print(f"wrote {out}")
