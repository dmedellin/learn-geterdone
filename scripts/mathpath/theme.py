"""The one stylesheet every Discrete Mathematics page carries.

Written once, embedded verbatim in all 117 pages of the path. That is the point:
TestPinnedConventions exists because eight trading packages each arrived with
their own light palette, and a token that is only ever written HERE cannot pick
up a different value on page 40.

THEME RULE. The palette flips through two independent paths -- the explicit
toggle ([data-theme="light"]) and the system preference, for the reader who
never touches the toggle. A component-level `[data-theme="light"] .foo {...}`
rule reaches only the first, so a light-OS reader gets the light ground with
dark-theme ink on that one component. There are none in this file: every
component reads a token.

Light values are the library's pinned ones (LIGHT_PALETTE in
tests/test_site_invariants.py), contrast-checked against --bg #edf4f8.
"""

# The light palette, written once and interpolated into both light paths below,
# so the two can never disagree by a digit. tests/test_site_invariants.py pins
# these same values and fails any page that re-tunes one.
LIGHT_TOKENS = """      color-scheme: light;
      --bg: #edf4f8;
      --bg-2: #f9fbfd;
      --panel: rgba(255, 255, 255, 0.94);
      --panel-solid: #ffffff;
      --panel-2: #f3f8fb;
      --panel-3: #eaf2f7;
      --text: #102433;
      --muted: #4f6373;
      --line: rgba(24, 62, 88, 0.13);
      --line-strong: rgba(24, 62, 88, 0.24);
      --cyan: #0b6875;
      --cyan-2: #0b6d79;
      --green: #0d6e48;
      --red: #b9242e;
      --amber: #8a5a06;
      --purple: #6b46d6;
      --blue: #1d5fd0;
      --on-accent: #ffffff;
      --shadow: 0 22px 55px rgba(39, 77, 101, 0.14);"""


from . import feedback


def _light_block(selector, indent):
    body = "\n".join(
        (indent + line.strip()) if line.strip() else line
        for line in LIGHT_TOKENS.splitlines()
    )
    return "%s%s {\n%s\n%s}" % (indent[:-2], selector, body, indent[:-2])


STYLESHEET = """
    /* ---------------------------------------------------------------------
       DESIGN TOKENS -- the only place a theme-dependent colour may live.

       Two light paths, value-identical, both generated from one Python
       constant (theme.LIGHT_TOKENS): the explicit toggle and the system
       preference. Components read tokens and never name a theme.
       --------------------------------------------------------------------- */
    :root {
      color-scheme: dark;
      --bg: #071019;
      --bg-2: #0b1622;
      --panel: rgba(16, 31, 46, 0.91);
      --panel-solid: #101f2e;
      --panel-2: #142638;
      --panel-3: #182d41;
      --text: #edf7ff;
      --muted: #95aabd;
      --line: rgba(170, 202, 226, 0.16);
      --line-strong: rgba(170, 202, 226, 0.3);
      --cyan: #37d7e7;
      --cyan-2: #91f4ff;
      --green: #41e39b;
      --red: #ff7b86;
      --amber: #ffc857;
      --purple: #b69cff;
      --blue: #8fb6ff;
      --on-accent: #041116;
      --shadow: 0 24px 70px rgba(0, 0, 0, 0.34);
      --radius: 20px;
      --radius-sm: 12px;
      --mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
    }

    /* System preference, only while the reader has made NO explicit choice.
       The :not([data-theme="dark"]) guard is what lets an explicit dark pick
       survive on a light-mode OS. */
__MEDIA_LIGHT__

    /* Explicit choice (localStorage key: learn-theme). Value-identical to the
       block above -- both are generated from the same constant. */
__TOGGLE_LIGHT__

    [data-theme="dark"] { color-scheme: dark; }

    * { box-sizing: border-box; }

    html { scroll-behavior: smooth; }

    body {
      margin: 0;
      min-height: 100vh;
      color: var(--text);
      background:
        radial-gradient(circle at 12% 6%, rgba(55, 215, 231, 0.13), transparent 31rem),
        radial-gradient(circle at 88% 13%, rgba(182, 156, 255, 0.12), transparent 29rem),
        linear-gradient(180deg, var(--bg), var(--bg-2));
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.55;
    }

    button { font: inherit; color: inherit; }
    a { color: inherit; }
    svg { max-width: 100%; }
    p { overflow-wrap: anywhere; }

    @media (prefers-reduced-motion: reduce) {
      html { scroll-behavior: auto; }
      * { animation-duration: 0.001ms !important; transition-duration: 0.001ms !important; }
    }

    :focus-visible {
      outline: 3px solid var(--cyan);
      outline-offset: 3px;
      border-radius: 6px;
    }

    .visually-hidden {
      position: absolute;
      width: 1px;
      height: 1px;
      margin: -1px;
      padding: 0;
      overflow: hidden;
      clip: rect(0 0 0 0);
      white-space: nowrap;
      border: 0;
    }

    .skip-link {
      position: absolute;
      left: 12px;
      top: -100px;
      z-index: 60;
      padding: 11px 15px;
      border-radius: 12px;
      color: var(--on-accent);
      background: var(--cyan-2);
      font-weight: 800;
      font-size: 0.88rem;
      text-decoration: none;
      transition: top 140ms ease;
    }
    .skip-link:focus-visible { top: 12px; }

    .shell {
      width: min(1220px, calc(100% - 28px));
      margin: 0 auto;
      padding: 22px 0 64px;
    }

    /* ---------- Top bar ---------- */
    .topbar {
      position: sticky;
      top: 12px;
      z-index: 20;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 18px;
      padding: 12px 14px;
      border: 1px solid var(--line);
      border-radius: 16px;
      background: color-mix(in srgb, var(--panel-solid) 82%, transparent);
      backdrop-filter: blur(18px);
      box-shadow: var(--shadow);
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 11px;
      text-decoration: none;
      min-width: 0;
    }

    .brand-mark {
      display: grid;
      place-items: center;
      width: 38px;
      height: 38px;
      flex: none;
      border-radius: 11px;
      color: var(--on-accent);
      background: linear-gradient(135deg, var(--cyan-2), var(--cyan));
      font-weight: 800;
      font-size: 0.92rem;
      letter-spacing: 0.02em;
    }
    .brand-mark svg { width: 22px; height: 22px; }

    .brand-copy { display: flex; flex-direction: column; min-width: 0; }
    .brand-copy strong { font-size: 0.98rem; letter-spacing: -0.01em; }
    .brand-copy span {
      font-size: 0.74rem;
      color: var(--muted);
      letter-spacing: 0.05em;
      text-transform: uppercase;
    }

    .topnav { display: flex; gap: 6px; flex-wrap: wrap; }
    .topnav a {
      padding: 8px 12px;
      border-radius: 10px;
      color: var(--muted);
      text-decoration: none;
      font-size: 0.87rem;
      font-weight: 650;
    }
    .topnav a:hover { color: var(--text); background: var(--panel-2); }
    .topnav a[aria-current="page"] { color: var(--text); background: var(--panel-2); }

    /* The masthead is space-between, so the right-hand controls have to be
       ONE child or they get spread apart with the sign-in stranded in the
       middle of the bar. */
    /* The browser's own [hidden] rule is `display: none` at UA precedence, so
       ANY class that sets display beats it. .btn sets inline-flex, which is why
       "Sign out" sat next to "Sign in" on a page that said "Not signed in":
       the attribute was set correctly and did nothing. Author-level and
       !important so hidden means hidden regardless of what else matches. */
    [hidden] { display: none !important; }

    .topbar-actions { display: flex; align-items: center; gap: 8px; flex: none; }

    /* The masthead sign-in. Sized to sit beside the theme toggle rather than
       compete with it: this library locks nothing, so the control has to be
       findable without reading like the price of entry. The dot goes solid
       green only once a session is actually found. */
    .signin-btn {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      flex: none;
      padding: 0 12px;
      height: 40px;
      border: 1px solid var(--line);
      border-radius: 11px;
      background: var(--panel-2);
      color: var(--muted);
      text-decoration: none;
      font-size: 0.84rem;
      font-weight: 650;
      white-space: nowrap;
    }
    .signin-btn:hover { color: var(--text); border-color: var(--line-strong); }
    .signin-btn[aria-current="page"] { color: var(--text); border-color: var(--line-strong); }
    .signin-mark { font-size: 0.6rem; color: var(--line-strong); line-height: 1; }
    .signin-btn.is-in .signin-mark { color: var(--green); }

    /* Narrow masthead: the word goes, the dot stays. The label is hidden
       visually but stays in the DOM, so the control keeps "Sign in" as its
       accessible name rather than becoming an unlabelled target. */
    @media (max-width: 560px) {
      .signin-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); clip-path: inset(50%); white-space: nowrap; }
      .signin-btn { padding: 0; width: 40px; justify-content: center; }
    }

    .icon-btn {
      display: grid;
      place-items: center;
      width: 40px;
      height: 40px;
      flex: none;
      border: 1px solid var(--line);
      border-radius: 11px;
      background: var(--panel-2);
      cursor: pointer;
      font-size: 1.05rem;
    }
    .icon-btn:hover { border-color: var(--line-strong); }

    /* ---------- Breadcrumb ---------- */
    .crumbs {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      margin: 18px 2px 0;
      font-size: 0.82rem;
      color: var(--muted);
    }
    .crumbs a { text-decoration: none; font-weight: 650; }
    .crumbs a:hover { color: var(--text); text-decoration: underline; }
    .crumb-sep { opacity: 0.5; }
    .crumb-current { color: var(--text); font-weight: 650; }

    .noscript-note {
      margin: 18px 0 0;
      padding: 14px 16px;
      border: 1px solid var(--amber);
      border-radius: var(--radius-sm);
      background: var(--panel-2);
      font-size: 0.9rem;
    }

    /* ---------- Hero ---------- */
    .hero {
      display: grid;
      grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
      gap: 26px;
      align-items: center;
      margin-top: 26px;
      padding: 30px;
      border: 1px solid var(--line);
      border-radius: var(--radius);
      background: var(--panel);
      box-shadow: var(--shadow);
    }
    @media (max-width: 900px) { .hero { grid-template-columns: minmax(0, 1fr); } }

    .eyebrow {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 6px 11px;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: var(--panel-2);
      color: var(--cyan);
      font-size: 0.75rem;
      font-weight: 750;
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }
    .pulse {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--cyan);
      box-shadow: 0 0 0 4px color-mix(in srgb, var(--cyan) 22%, transparent);
    }

    .hero h1 {
      margin: 14px 0 10px;
      font-size: clamp(1.85rem, 4.1vw, 2.9rem);
      line-height: 1.1;
      letter-spacing: -0.03em;
    }
    .hero p { margin: 0; color: var(--muted); font-size: 1.02rem; }
    .gradient-text {
      background: linear-gradient(120deg, var(--cyan-2), var(--purple));
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
    }

    .hero-actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 18px; }

    .btn {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 11px 17px;
      border: 1px solid var(--line-strong);
      border-radius: 12px;
      background: var(--panel-2);
      color: var(--text);
      font-weight: 700;
      font-size: 0.9rem;
      text-decoration: none;
      cursor: pointer;
    }
    .btn:hover { border-color: var(--cyan); }
    .btn.primary {
      border-color: transparent;
      background: linear-gradient(120deg, var(--cyan-2), var(--cyan));
      color: var(--on-accent);
    }
    .btn.small { padding: 8px 13px; font-size: 0.83rem; }

    .hero-visual {
      position: relative;
      padding: 16px;
      border: 1px solid var(--line);
      border-radius: var(--radius-sm);
      background: var(--panel-2);
    }
    .hero-visual svg { display: block; width: 100%; height: auto; }
    .float-label {
      position: absolute;
      padding: 5px 10px;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: color-mix(in srgb, var(--panel-solid) 88%, transparent);
      color: var(--muted);
      font-size: 0.7rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }

    /* ---------- Sections and cards ---------- */
    .section { margin-top: 34px; }
    .section-head {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr);
      gap: 18px;
      align-items: end;
      margin-bottom: 16px;
    }
    @media (max-width: 820px) { .section-head { grid-template-columns: minmax(0, 1fr); } }
    .section-head h2 {
      margin: 4px 0 0;
      font-size: clamp(1.3rem, 2.6vw, 1.75rem);
      letter-spacing: -0.02em;
    }
    .section-head > p { margin: 0; color: var(--muted); font-size: 0.94rem; }
    .kicker {
      margin: 0;
      color: var(--cyan);
      font-size: 0.74rem;
      font-weight: 800;
      letter-spacing: 0.09em;
      text-transform: uppercase;
    }

    .card {
      border: 1px solid var(--line);
      border-radius: var(--radius-sm);
      background: var(--panel);
      box-shadow: var(--shadow);
    }
    .card-pad { padding: 18px; }

    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr)); gap: 14px; }
    .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 14px; }
    .grid-4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(215px, 1fr)); gap: 14px; }

    .concept-card { padding: 17px; }
    .concept-card h3 { margin: 11px 0 7px; font-size: 1.02rem; letter-spacing: -0.01em; }
    .concept-card p { margin: 0; color: var(--muted); font-size: 0.9rem; }
    .icon {
      display: grid;
      place-items: center;
      width: 32px;
      height: 32px;
      border-radius: 9px;
      background: var(--panel-3);
      color: var(--cyan);
      font-weight: 800;
      font-size: 0.85rem;
    }

    /* ---------- Mathematical notation ----------
       No web font, no MathML dependency, no external renderer: notation is
       plain characters in a monospace run, styled so it reads as an expression
       rather than as prose. Everything a lesson needs (set builder, quantifiers,
       congruences, binomials) is expressible in Unicode this way, and it stays
       selectable, searchable and screen-reader legible. */
    .math {
      padding: 1px 5px;
      border-radius: 5px;
      background: var(--panel-3);
      font-family: var(--mono);
      font-size: 0.92em;
      white-space: normal;
      overflow-wrap: anywhere;
    }
    .mathblock {
      margin: 12px 0;
      padding: 13px 15px;
      border: 1px solid var(--line);
      border-left: 3px solid var(--cyan);
      border-radius: 9px;
      background: var(--panel-2);
      color: var(--text);
      font-family: var(--mono);
      font-size: 0.92rem;
      line-height: 1.75;
      overflow-x: auto;
      white-space: pre;
    }

    .defbox, .thm, .example {
      margin: 14px 0;
      padding: 14px 16px;
      border: 1px solid var(--line);
      border-radius: 10px;
      background: var(--panel-2);
    }
    .defbox { border-left: 3px solid var(--purple); }
    .thm { border-left: 3px solid var(--amber); }
    .example { border-left: 3px solid var(--green); }
    .defbox > .label, .thm > .label, .example > .label {
      display: block;
      margin-bottom: 6px;
      font-size: 0.71rem;
      font-weight: 800;
      letter-spacing: 0.09em;
      text-transform: uppercase;
    }
    .defbox > .label { color: var(--purple); }
    .thm > .label { color: var(--amber); }
    .example > .label { color: var(--green); }
    .defbox p, .thm p, .example p { margin: 0 0 8px; font-size: 0.92rem; }
    .defbox p:last-child, .thm p:last-child, .example p:last-child { margin-bottom: 0; }

    .proof { margin: 12px 0 0; padding-left: 14px; border-left: 2px solid var(--line-strong); }
    .proof p { margin: 0 0 8px; font-size: 0.9rem; color: var(--muted); }
    .proof p:last-child { margin-bottom: 0; }
    .qed { color: var(--cyan); font-weight: 800; }

    .prose p { font-size: 0.95rem; }
    .prose p:first-child { margin-top: 0; }
    .prose p:last-child { margin-bottom: 0; }
    .prose ul, .prose ol { margin: 10px 0; padding-left: 22px; font-size: 0.93rem; }
    .prose li { margin-bottom: 6px; }
    .prose h3 { margin: 0 0 10px; font-size: 1.05rem; letter-spacing: -0.01em; }

    /* ---------- The lab ---------- */
    .lab-layout {
      display: grid;
      grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
      gap: 14px;
      align-items: start;
    }
    @media (max-width: 980px) { .lab-layout { grid-template-columns: minmax(0, 1fr); } }

    .lab-main { padding: 16px; }
    .lab-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      margin-bottom: 12px;
      padding-bottom: 12px;
      border-bottom: 1px solid var(--line);
    }
    .lab-title { display: flex; flex-direction: column; }
    .lab-title strong { font-size: 0.98rem; }
    .lab-title span { color: var(--muted); font-size: 0.79rem; }
    .inline-legend { display: flex; gap: 12px; flex-wrap: wrap; font-size: 0.76rem; color: var(--muted); }
    .inline-legend span { display: inline-flex; align-items: center; gap: 6px; }
    .legend-swatch { width: 10px; height: 10px; border-radius: 3px; background: currentColor; }
    .tone-cyan { color: var(--cyan); }
    .tone-purple { color: var(--purple); }
    .tone-green { color: var(--green); }
    .tone-amber { color: var(--amber); }
    .tone-red { color: var(--red); }
    .tone-blue { color: var(--blue); }
    .tone-muted { color: var(--muted); }

    .lab-stage {
      min-height: 210px;
      padding: 12px;
      border: 1px solid var(--line);
      border-radius: 10px;
      background: var(--panel-2);
      overflow-x: auto;
    }
    .lab-stage svg { display: block; width: 100%; height: auto; }
    /* Semantic SVG implementations in the generated lab registry use one of
       these three source-owned viewBox widths. On a narrower screen the lab
       stage becomes the named horizontal camera instead of shrinking 10–12px
       labels below a complete raster glyph core. Print keeps authored sizing. */
    @media screen {
      .lab-stage svg[viewBox^="0 0 460 "] { min-width: 460px; }
      .lab-stage svg[viewBox^="0 0 520 "] { min-width: 520px; }
      .lab-stage svg[viewBox^="0 0 660 "] { min-width: 660px; }
    }

    /* ---------- Graphs ----------
       Tokens only. A component override scoped to [data-theme="light"] would
       light the toggle path and leave the reader whose OS is light with a dark
       graph on a light page, which is the exact failure this library pins
       against elsewhere. Everything below inherits from the palette instead. */
    .plot-grid { stroke: var(--line); stroke-width: 1; }
    .plot-axis { stroke: var(--line-strong); stroke-width: 1.6; }
    .plot-tick { fill: var(--muted); font-family: var(--mono); font-size: 11px; }
    .plot-tickmark { stroke: var(--line-strong); stroke-width: 1.6; }
    .plot-curve { fill: none; stroke: var(--cyan); stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; }
    .plot-curve.alt { stroke: var(--purple); }
    .plot-curve.parent { stroke: var(--muted); stroke-width: 1.8; stroke-dasharray: 5 5; }
    .plot-curve.warn { stroke: var(--red); }
    .plot-curve.good { stroke: var(--green); }
    .plot-point { fill: var(--amber); stroke: var(--bg); stroke-width: 1.6; }
    .plot-point.root { fill: var(--green); }
    .plot-point.vertex { fill: var(--purple); }
    /* An open circle is a point the function does NOT take -- a hole, an open
       endpoint. Filled versus hollow is the whole content of several lessons,
       so the two never differ by colour alone. */
    .plot-hole { fill: var(--panel-2); stroke: var(--cyan); stroke-width: 2.2; }
    .plot-asym { stroke: var(--red); stroke-width: 1.5; stroke-dasharray: 6 5; }
    .plot-aux { stroke: var(--muted); stroke-width: 1.4; stroke-dasharray: 4 4; }
    .plot-label { fill: var(--text); font-family: var(--mono); font-size: 12px; }
    .plot-shade { fill: var(--cyan); opacity: 0.16; }
    .plot-shade.alt { fill: var(--purple); opacity: 0.16; }
    .plot-interval { stroke: var(--cyan); stroke-width: 4; }
    .plot-end { stroke: var(--cyan); stroke-width: 2.4; }
    .plot-end.closed { fill: var(--cyan); }
    .plot-end.open { fill: var(--panel-2); }

    .side-panel { display: flex; flex-direction: column; gap: 13px; padding: 17px; }
    .side-panel h3 { margin: 0; font-size: 1rem; }
    .side-panel > p { margin: 0; color: var(--muted); font-size: 0.86rem; }

    .field { display: flex; flex-direction: column; gap: 6px; }
    .field label { color: var(--muted); font-size: 0.78rem; font-weight: 700; }
    .field select, .field input[type="text"], .field input[type="number"] {
      width: 100%;
      padding: 9px 11px;
      border: 1px solid var(--line);
      border-radius: 9px;
      background: var(--panel-2);
      color: var(--text);
      font: inherit;
      font-size: 0.88rem;
    }
    .field select { font-family: inherit; }
    .field input[type="text"], .field input[type="number"] { font-family: var(--mono); }

    .range-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
    .range-value {
      padding: 2px 8px;
      border-radius: 7px;
      background: var(--panel-3);
      color: var(--cyan);
      font-family: var(--mono);
      font-size: 0.82rem;
      font-weight: 700;
    }
    input[type="range"] { width: 100%; accent-color: var(--cyan); }

    .small-copy { color: var(--muted); font-size: 0.8rem; }

    .btn-row { display: flex; gap: 8px; flex-wrap: wrap; }

    .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(94px, 1fr)); gap: 8px; }
    .kpi {
      display: flex;
      flex-direction: column;
      gap: 3px;
      padding: 9px 10px;
      border: 1px solid var(--line);
      border-radius: 9px;
      background: var(--panel-2);
    }
    .kpi span { color: var(--muted); font-size: 0.7rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }
    .kpi strong { font-family: var(--mono); font-size: 0.98rem; overflow-wrap: anywhere; }

    .status-banner {
      padding: 11px 13px;
      border: 1px solid var(--line);
      border-left: 3px solid var(--cyan);
      border-radius: 9px;
      background: var(--panel-2);
      color: var(--text);
      font-size: 0.86rem;
    }

    /* ---------- Tables: truth tables, matrices, traces ---------- */
    .table-wrap { overflow-x: auto; }
    table.tt {
      width: 100%;
      border-collapse: collapse;
      font-family: var(--mono);
      font-size: 0.83rem;
    }
    table.tt caption {
      margin-bottom: 8px;
      color: var(--muted);
      font-family: inherit;
      font-size: 0.8rem;
      text-align: left;
    }
    table.tt th, table.tt td {
      padding: 6px 9px;
      border: 1px solid var(--line);
      text-align: center;
      white-space: nowrap;
    }
    table.tt th { background: var(--panel-3); color: var(--muted); font-weight: 700; }
    table.tt td.t { color: var(--green); font-weight: 700; }
    table.tt td.f { color: var(--red); font-weight: 700; }
    table.tt tr.focus td { background: color-mix(in srgb, var(--cyan) 14%, transparent); }
    table.tt td.on { background: color-mix(in srgb, var(--cyan) 18%, transparent); color: var(--text); }
    table.tt th.rowhead { background: var(--panel-3); text-align: right; }

    .chip {
      display: inline-block;
      margin: 2px 4px 2px 0;
      padding: 3px 9px;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: var(--panel-2);
      font-family: var(--mono);
      font-size: 0.79rem;
    }
    .chip.ok { border-color: var(--green); color: var(--green); }
    .chip.no { border-color: var(--red); color: var(--red); }
    .chip.hi { border-color: var(--cyan); color: var(--cyan); }

    /* ---------- Practice ---------- */
    .practice { display: flex; flex-direction: column; gap: 11px; padding: 18px; }
    .practice-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
    .practice-head h3 { margin: 0; font-size: 1rem; }
    .score {
      padding: 4px 10px;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: var(--panel-2);
      color: var(--muted);
      font-size: 0.76rem;
      font-weight: 700;
    }
    .choice-grid { display: grid; gap: 8px; }
    .choice {
      padding: 10px 13px;
      border: 1px solid var(--line);
      border-radius: 10px;
      background: var(--panel-2);
      color: var(--text);
      font-size: 0.88rem;
      text-align: left;
      cursor: pointer;
    }
    .choice:hover { border-color: var(--cyan); }
    .choice.right { border-color: var(--green); color: var(--green); }
    .choice.wrong { border-color: var(--red); color: var(--red); }
    .feedback {
      padding: 11px 13px;
      border: 1px solid var(--line);
      border-radius: 9px;
      background: var(--panel-2);
      color: var(--muted);
      font-size: 0.85rem;
    }

    /* ---------- Lists, callouts, notes ---------- */
    .lesson-list { display: flex; flex-direction: column; gap: 10px; }
    .lesson-row { display: flex; gap: 12px; align-items: flex-start; }
    .lesson-row .num {
      display: grid;
      place-items: center;
      width: 26px;
      height: 26px;
      flex: none;
      border-radius: 8px;
      background: var(--panel-3);
      color: var(--cyan);
      font-family: var(--mono);
      font-size: 0.78rem;
      font-weight: 800;
    }
    .lesson-row strong { display: block; font-size: 0.92rem; }
    .lesson-row span { display: block; color: var(--muted); font-size: 0.85rem; }

    .callout { display: flex; gap: 12px; align-items: flex-start; }
    .callout .mark {
      display: grid;
      place-items: center;
      width: 28px;
      height: 28px;
      flex: none;
      border-radius: 9px;
      background: var(--panel-3);
      color: var(--green);
      font-weight: 800;
    }
    .callout strong { display: block; font-size: 0.94rem; }
    .callout p { margin: 5px 0 0; color: var(--muted); font-size: 0.88rem; }

    .note {
      padding: 11px 13px;
      border: 1px solid var(--line);
      border-radius: 9px;
      background: var(--panel-2);
      color: var(--muted);
      font-size: 0.85rem;
    }
    .note strong { color: var(--text); }

    .rule-output {
      padding: 13px 15px;
      border: 1px dashed var(--line-strong);
      border-radius: 10px;
      background: var(--panel-2);
      color: var(--muted);
      font-size: 0.89rem;
    }

    /* ---------- Course home: syllabus ---------- */
    .syllabus { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; }
    .syllabus-item {
      display: flex;
      gap: 13px;
      align-items: flex-start;
      padding: 15px;
      border: 1px solid var(--line);
      border-radius: 11px;
      background: var(--panel);
      text-decoration: none;
      box-shadow: var(--shadow);
    }
    .syllabus-item:hover { border-color: var(--cyan); }
    .syllabus-item .num {
      display: grid;
      place-items: center;
      width: 32px;
      height: 32px;
      flex: none;
      border-radius: 9px;
      background: var(--panel-3);
      color: var(--cyan);
      font-family: var(--mono);
      font-size: 0.82rem;
      font-weight: 800;
    }
    .syllabus-item strong { display: block; font-size: 0.95rem; letter-spacing: -0.01em; }
    .syllabus-item span { display: block; margin-top: 4px; color: var(--muted); font-size: 0.85rem; }

    /* ---------- Path page: the spine ---------- */
    .spine { display: flex; flex-direction: column; gap: 12px; }
    .spine-item {
      display: grid;
      grid-template-columns: 46px minmax(0, 1fr);
      gap: 15px;
      align-items: start;
      padding: 17px;
      border: 1px solid var(--line);
      border-radius: 13px;
      background: var(--panel);
      text-decoration: none;
      box-shadow: var(--shadow);
    }
    .spine-item:hover { border-color: var(--cyan); }
    .spine-num {
      display: grid;
      place-items: center;
      width: 46px;
      height: 46px;
      border-radius: 13px;
      background: linear-gradient(135deg, var(--cyan-2), var(--cyan));
      color: var(--on-accent);
      font-family: var(--mono);
      font-size: 1rem;
      font-weight: 800;
    }
    .spine-body strong { display: block; font-size: 1.05rem; letter-spacing: -0.01em; }
    .spine-body p { margin: 6px 0 0; color: var(--muted); font-size: 0.9rem; }
    .spine-meta {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 9px;
      color: var(--muted);
      font-size: 0.76rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }
    .spine-meta span {
      padding: 3px 9px;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: var(--panel-2);
    }

    .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin: 0; }
    .stats > div {
      padding: 13px 15px;
      border: 1px solid var(--line);
      border-radius: 11px;
      background: var(--panel-2);
    }
    .stats dt { color: var(--muted); font-size: 0.72rem; font-weight: 800; letter-spacing: 0.07em; text-transform: uppercase; }
    .stats dd { margin: 5px 0 0; font-size: 1.5rem; font-weight: 800; letter-spacing: -0.02em; }
    .stats dd small { display: block; margin-top: 2px; color: var(--muted); font-size: 0.76rem; font-weight: 600; letter-spacing: 0; }

    /* ---------- The lesson pager ---------- */
    .lesson-nav {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 12px;
      margin-top: 34px;
    }
    .lesson-link {
      display: flex;
      flex-direction: column;
      gap: 4px;
      padding: 15px 17px;
      border: 1px solid var(--line);
      border-radius: 12px;
      background: var(--panel-2);
      text-decoration: none;
    }
    .lesson-link:hover { border-color: var(--cyan); }
    .lesson-link span { color: var(--muted); font-size: 0.74rem; font-weight: 800; letter-spacing: 0.07em; text-transform: uppercase; }
    .lesson-link strong { font-size: 0.94rem; letter-spacing: -0.01em; }
    .lesson-link.next { text-align: right; }
    .lesson-link.prev + .lesson-link.next { grid-column: auto; }

    /* ---------- Course pager (path-nav) ----------
       The course-to-course control, matching the library's existing shape:
       nav.path-nav holding a.path-move prev / a.path-move next. Distinct from
       the LESSON pager (.lesson-nav) on purpose -- one moves within a course,
       the other between courses, and collapsing them would make "next" mean
       two things. */
    .path-nav {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 12px;
      margin-top: 30px;
    }
    .path-move {
      display: flex;
      flex-direction: column;
      gap: 4px;
      padding: 15px 17px;
      border: 1px solid var(--line);
      border-radius: 12px;
      background: var(--panel-2);
      text-decoration: none;
    }
    .path-move:hover { border-color: var(--cyan); }
    .path-move span { color: var(--muted); font-size: 0.74rem; font-weight: 800; letter-spacing: 0.07em; text-transform: uppercase; }
    .path-move strong { font-size: 0.94rem; letter-spacing: -0.01em; }
    .path-move.next { text-align: right; }
    .path-move.is-complete { border-color: var(--line-strong); background: var(--panel-3); }

    /* ---------- Completion marks ----------
       A note the reader makes to themselves, kept in localStorage. Never a
       network request on a lesson page, and never a gate: the material reads
       identically whether or not anything is ticked. */
    .progress-bar {
      display: flex;
      flex-direction: column;
      gap: 7px;
      margin-top: 22px;
      padding: 15px 17px;
      border: 1px solid var(--line);
      border-radius: 12px;
      background: var(--panel-2);
    }
    .progress-toggle {
      display: inline-flex;
      align-items: center;
      gap: 10px;
      align-self: flex-start;
      padding: 10px 16px;
      border: 1px solid var(--line-strong);
      border-radius: 10px;
      background: var(--panel);
      color: var(--text);
      font: inherit;
      font-weight: 700;
      cursor: pointer;
    }
    .progress-toggle:hover { border-color: var(--cyan); }
    .progress-toggle .progress-tick {
      display: grid;
      place-items: center;
      width: 20px;
      height: 20px;
      border-radius: 6px;
      border: 1px solid var(--line-strong);
      background: var(--panel-2);
      color: transparent;
      font-size: 0.8rem;
      font-weight: 900;
    }
    .progress-toggle.is-done { border-color: var(--green); color: var(--green); }
    .progress-toggle.is-done .progress-tick {
      border-color: var(--green);
      background: var(--green);
      color: var(--on-accent);
    }
    .progress-note { margin: 0; color: var(--muted); font-size: 0.82rem; }
    .progress-note a { color: var(--cyan); }
    .course-progress {
      margin: 0;
      color: var(--muted);
      font-size: 0.82rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }
    .syllabus-item.is-done .num { background: var(--green); color: var(--on-accent); }
    .spine-progress { color: var(--green); font-weight: 750; }

    /* ---------- Footer ---------- */
    .footer {
      margin-top: 40px;
      padding-top: 20px;
      border-top: 1px solid var(--line);
      color: var(--muted);
      font-size: 0.84rem;
    }
    .footer p { margin: 0 0 7px; }
    .footer a { font-weight: 650; }
"""


# A `code` body block (render._codeblock). Shipped only on a lesson that draws
# one, through chrome.head(extra_css=...), so no other page changes weight.
# Theme tokens only, so both themes and both light paths come for free.
# The line number is generated content (a CSS counter), which a selection never
# includes: copying the listing copies the code alone. The block scrolls
# sideways inside itself; `max-width: 100%` and `min-width: 0` keep a long line
# from widening the card, and with it the page, at phone width.
CODE_CSS = """
    .codeblock {
      margin: 12px 0;
      padding: 12px 14px 12px 0;
      max-width: 100%;
      min-width: 0;
      border: 1px solid var(--line);
      border-left: 3px solid var(--cyan);
      border-radius: 9px;
      background: var(--panel-2);
      color: var(--text);
      font-family: var(--mono);
      font-size: 0.88rem;
      line-height: 1.6;
      overflow-x: auto;
      white-space: pre;
      tab-size: 4;
      counter-reset: code-line;
    }
    .codeblock code {
      display: block;
      width: max-content;
      min-width: 100%;
      padding: 0;
      border: 0;
      background: none;
      color: inherit;
      font: inherit;
      white-space: pre;
    }
    .codeblock .cl { counter-increment: code-line; }
    .codeblock .cl::before {
      content: counter(code-line);
      display: inline-block;
      box-sizing: border-box;
      width: 3.2em;
      margin-right: 12px;
      padding-right: 10px;
      border-right: 1px solid var(--line);
      color: var(--muted);
      text-align: right;
      -webkit-user-select: none;
      user-select: none;
    }
    /* A flagged line: a glyph and bold in the gutter (not colour alone). The
       word "flagged" is the generated content's alternative text, so a
       screen reader hears it, nobody sees it, and a copy never carries it.
       The first declaration is for a browser without alternative text. */
    .codeblock .flag::before {
      content: "\\25B6\\00A0" counter(code-line);
      content: "\\25B6\\00A0" counter(code-line) / "flagged, line " counter(code-line);
      color: var(--text);
      font-weight: 700;
    }
"""

# Shared visitor chrome. This exact block is also inlined by the Trading patcher.
UI_CSS = """
    body[data-page-kind] {
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 16px;
      line-height: 1.65;
    }
    body[data-page-kind] .shell { width: min(1160px, calc(100% - 32px)); margin: 0 auto; padding: 16px 0 48px; }
    body[data-page-kind] .skip-link { position: absolute; top: -100px; left: 12px; z-index: 60; padding: 12px 16px; border-radius: 10px; background: var(--cyan); color: var(--on-accent); }
    body[data-page-kind] .skip-link:focus-visible { top: 12px; }
    [data-ui="masthead"] {
      display: grid; grid-template-columns: auto minmax(0, 1fr) auto;
      align-items: center; gap: 16px; padding: 10px 14px;
      border: 1px solid var(--line); border-radius: 16px;
      background: var(--panel); color: var(--text);
    }
    [data-ui="masthead"] .brand { display: flex; gap: 10px; align-items: center; text-decoration: none; min-width: 44px; min-height: 44px; }
    [data-ui="masthead"] .brand-mark { display: grid; place-items: center; width: 38px; height: 38px; border-radius: 10px; background: var(--cyan); color: var(--on-accent); flex: none; }
    [data-ui="masthead"] .brand-mark svg { width: 23px; height: 23px; }
    [data-ui="masthead"] .brand-copy strong { font-size: 1rem; letter-spacing: 0; }
    [data-ui="masthead"] .brand-copy { display: block; }
    [data-ui="masthead"] .topnav { display: flex; justify-content: center; gap: 4px; flex-wrap: wrap; }
    [data-ui="masthead"] .topnav a { display: inline-flex; align-items: center; min-height: 44px; padding: 8px 12px; font-size: .9rem; border-radius: 10px; }
    [data-ui="masthead"] .topbar-actions { display: flex; align-items: center; gap: 8px; }
    [data-ui="masthead"] .signin-btn { min-width: 44px; min-height: 44px; padding: 8px 10px; }
    [data-ui="masthead"] .signin-label { display: inline; }
    [data-ui="masthead"] .icon-btn { display: inline-flex; justify-content: center; align-items: center; min-width: 44px; width: 44px; height: 44px; }
    [data-ui="breadcrumbs"] { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 22px 0; font-size: .88rem; color: var(--muted); overflow-wrap: anywhere; }
    [data-ui="breadcrumbs"] a { display: inline-flex; align-items: center; min-height: 44px; }
    [data-ui="hero"] { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, .9fr); gap: 28px; margin: 24px 0 32px; padding: 28px; border: 1px solid var(--line); border-radius: 18px; background: var(--panel); align-items: center; }
    [data-ui="hero"]:not(:has(> :nth-child(2))) { grid-template-columns: minmax(0, 1fr); }
    [data-ui="hero"] > * { min-width: 0; }
    [data-ui="hero"] h1 { font-size: clamp(2rem, 3.5vw, 3.2rem); line-height: 1.12; letter-spacing: -.035em; margin: 14px 0 18px; max-width: 24ch; overflow-wrap: anywhere; }
    [data-ui="hero"] > div:first-child > p { max-width: 65ch; font-size: 1.05rem; line-height: 1.7; }
    /* --muted measures 3.91:1 dark and 4.19:1 light against the hero panel, and
       the eyebrow is 12.8px, so it needs 4.5:1. --cyan reaches it dark (5.37:1)
       but not light (4.33:1); --text clears both (8.63:1 / 10.66:1) and matches
       the page-kind rule below. Size and letter-spacing carry the de-emphasis. */
    [data-ui="hero"] .eyebrow { display: block; color: var(--text); font-size: .8rem; letter-spacing: .04em; }
    [data-ui="page-kind"] { color: var(--text); }
    [data-ui="hero"] .hero-visual, [data-ui="hero"] .hero-card { width: 100%; min-width: 0; margin: 0; border-radius: 14px; }
    [data-ui="hero"] .mathblock { white-space: pre-wrap; overflow-wrap: anywhere; }
    [data-ui="primary-actions"] { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 22px; }
    [data-ui="primary-actions"] .icon-btn { min-width: 44px; min-height: 44px; }
    body[data-page-kind] .btn { display: inline-flex; align-items: center; justify-content: center; min-height: 44px; padding: 10px 16px; border: 1px solid var(--line-strong); border-radius: 10px; background: var(--panel-2); color: var(--text); font: inherit; font-size: .9rem; font-weight: 650; text-decoration: none; white-space: normal; }
    body[data-page-kind] .btn.primary { background: var(--cyan); border-color: var(--cyan); color: var(--on-accent); }
    /* A label remains readable when a plotted curve crosses behind it.
       Node labels with accent ink already sit on their own filled shapes. */
    body[data-page-kind] svg text:not([fill="var(--on-accent)"]) {
      paint-order: stroke; stroke: var(--panel-2); stroke-width: 3px; stroke-linejoin: round;
    }
    /* Lab controls share the same hit-box floor as the navigation, including
       buttons created after load by quizzes and interactive tables. */
    body[data-page-kind] button, body[data-page-kind] [role="button"],
    body[data-page-kind] select, body[data-page-kind] summary,
    body[data-page-kind] input[type="button"], body[data-page-kind] input[type="submit"],
    body[data-page-kind] input[type="reset"] { min-width: 44px; min-height: 44px; }
    /* Table cells ignore min-height; their height is a minimum row size. */
    body[data-page-kind] td[role="button"] { height: 44px; }
    body[data-page-kind] .kpi-grid { grid-template-columns: repeat(auto-fit, minmax(min(100%, 140px), 1fr)); }
    body[data-page-kind] .kpi { min-width: 0; overflow-wrap: anywhere; }
    body[data-page-kind] .section { margin-top: 32px; }
    body[data-page-kind] h2 { font-size: clamp(1.45rem, 2.3vw, 2rem); line-height: 1.25; letter-spacing: -.02em; }
    body[data-page-kind] .section-head { margin-bottom: 18px; }
    /* 72ch is a readable measure for a bare paragraph, but .prose is the lesson
       body CARD, not the text inside it. Capping the card left every generated
       Algebra and Discrete Mathematics lesson 659px wide in a 1160px column,
       with half the row empty beside a visible card edge, while every sibling
       section stayed full width. The card was full width before this branch;
       the definition boxes and math blocks it contains still are. */
    body[data-page-kind] .section-head p { max-width: 72ch; }
    body[data-page-kind] .card, body[data-page-kind] .note-card, body[data-page-kind] .course-card, body[data-page-kind] .lesson-card { border: 1px solid var(--line); border-radius: 14px; background: var(--panel); }
    body[data-page-kind] .card-pad, body[data-page-kind] .note-card, body[data-page-kind] .course-card { padding: 22px; }
    body[data-page-kind] .grid-3, body[data-page-kind] .overview-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 18px; }
    [data-ui="metadata"] .stats, dl[data-ui="metadata"] { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 14px; }
    [data-ui="metadata"] dt { color: var(--muted); font-size: .85rem; }
    [data-ui="metadata"] dd { font-size: 1.35rem; line-height: 1.3; margin: 8px 0 0; }
    [data-ui="metadata"] dl > div, dl[data-ui="metadata"] > div { padding: 18px; border: 1px solid var(--line); border-radius: 14px; background: var(--panel); }
    [data-ui="course-list"] .spine, .subject-courses { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
    [data-ui="course-list"] .spine-item { display: block; padding: 22px; border: 1px solid var(--line); border-radius: 14px; background: var(--panel); }
    [data-ui="lesson-list"] .course-track, [data-ui="lesson-list"] .syllabus { margin: 0; padding: 0; list-style: none; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
    [data-ui="lesson-list"] .course-step { display: block; margin: 0; padding: 0; min-width: 0; container-type: inline-size; container-name: lesson-step; }
    /* Legacy rows use a 296px thumbnail at a 760px viewport. In the shared
       two-column grid, orientation must instead respect the card's width. */
    @container lesson-step (max-width: 560px) {
      [data-ui="lesson-list"] .course-step .lesson-card { flex-direction: column; }
      [data-ui="lesson-list"] .course-step .thumb { width: auto; border-right: 0; border-bottom: 1px solid var(--line); }
    }
    [data-ui="lesson-list"] .step-rail, [data-ui="lesson-list"] .course-step::before, [data-ui="lesson-list"] .course-step::after { display: none; }
    [data-ui="lesson-list"] .syllabus-item { padding: 22px; border: 1px solid var(--line); border-radius: 14px; background: var(--panel); }
    [data-ui="lesson-list"] .lesson-link { display: flex; align-items: center; min-height: 44px; }
    body[data-page-kind] .lesson-state { display: block; margin-top: 10px; color: var(--muted); font-size: .8rem; font-weight: 650; }
    body[data-page-kind] .is-done .lesson-state { color: var(--green); }
    [data-ui="lesson-navigation"], [data-ui="course-navigation"] { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-top: 32px; }
    [data-ui="lesson-navigation"] > a, [data-ui="course-navigation"] > a { min-width: 0; padding: 18px; border: 1px solid var(--line); border-radius: 14px; background: var(--panel); overflow-wrap: anywhere; }
    [data-ui="footer"] { margin-top: 36px; padding-top: 22px; border-top: 1px solid var(--line); font-size: .84rem; color: var(--muted); }
    body[data-page-kind] [hidden] { display: none !important; }
    @media (pointer: coarse) {
      /* The native slider remains its manipulation target. This floor also
         applies to controls created later by a lab, without script patching. */
      body[data-page-kind] input:not([type="hidden"]), body[data-page-kind] textarea,
      body[data-page-kind] select, body[data-page-kind] button,
      body[data-page-kind] [role="button"], body[data-page-kind] summary,
      body[data-page-kind] a[href] { min-width: 44px; min-height: 44px; box-sizing: border-box; }
      body[data-page-kind] label:has(input[type="checkbox"]),
      body[data-page-kind] label:has(input[type="radio"]),
      body[data-page-kind] label:has(input[type="file"]) {
        display: inline-flex; align-items: center; min-width: 44px; min-height: 44px;
      }
    }
    /* Prose links wrap inside one hit box at every width. A fragmented inline
       anchor can have a bounding center in its surrounding paragraph. */
    body[data-page-kind] p a[href], body[data-page-kind] .reference a[href],
    body[data-page-kind] .reference-list a[href], body[data-page-kind] h3 a[href],
    body[data-page-kind] .stage-nav a[href] {
      display: inline-flex; align-items: center; vertical-align: middle;
      max-width: 100%; white-space: normal; overflow-wrap: anywhere;
    }
    /* The hero's right column carries a monospace key block, and the block is
       authored to a fixed 46 characters because it is `white-space: pre-wrap`
       -- a line that does not fit is not reflowed, it is broken.
       The column holds 46 only while the shell is at its full 1160px, which
       takes a 1192px viewport. Below that it shrinks fast: 41 characters at
       1100, 37 at 1024, 31 at 900, and 22 at 721 -- one pixel above the old
       720px collapse, where the same block jumps back to 63. Every width in
       that range was WORSE than stacking, so the hero now stacks below the
       width its own content was written for. Measured in Chrome, not derived.
       This subsumes the supplemental-only collapse that used to sit at 920. */
    @media (max-width: 1191px) {
      [data-ui="hero"] { grid-template-columns: minmax(0, 1fr); }
    }
    @media (max-width: 720px) {
      [data-ui="masthead"] { grid-template-columns: minmax(0, 1fr) auto; position: static; gap: 8px; padding: 10px; }
      [data-ui="masthead"] .brand { grid-column: 1; grid-row: 1; }
      [data-ui="masthead"] .topbar-actions { grid-column: 2; grid-row: 1; }
      [data-ui="masthead"] .topnav { display: flex; grid-column: 1 / -1; grid-row: 2; justify-content: flex-start; }
      [data-ui="masthead"] .topnav a { padding-inline: 10px; }
      [data-ui="hero"] { grid-template-columns: minmax(0, 1fr); gap: 20px; padding: 20px; }
      [data-ui="hero"] .float-label { max-width: calc(100% - 32px); white-space: normal; }
      [data-ui="course-list"] .spine, .subject-courses, [data-ui="lesson-list"] .course-track, [data-ui="lesson-list"] .syllabus { grid-template-columns: minmax(0, 1fr); }
      [data-ui="lesson-navigation"], [data-ui="course-navigation"] { grid-template-columns: minmax(0, 1fr); }
      [data-ui="lesson-navigation"] > a, [data-ui="course-navigation"] > a { grid-column: 1; }
    }
    /* A phone shows the lesson's course as a back link and nothing else: the
       four-level trail wrapped to three lines above every lesson.
       Generated and Trading lessons share the trail's shape, so the rule is
       in UI_CSS and reaches both (LESSON-LAYOUT-BACKLOG L-5, L-12). */
    @media (max-width: 720px) {
      body[data-page-kind="lesson"] [data-ui="breadcrumbs"] > :not(:nth-child(5)) { display: none; }
      body[data-page-kind="lesson"] [data-ui="breadcrumbs"] > a:nth-child(5)::before { content: "\\2039\\00a0"; }
      body[data-page-kind="lesson"] [data-ui="breadcrumbs"] { margin: 12px 0 4px; }
    }
    /* Consent banner, drawn by the first-party analytics loader only where
       consent is asked first (never on the two sign-in pages). It inverts the
       page's own ink (--text on --bg), so it reads at body-text contrast in
       both themes, and Accept and Decline are the same control. Tokens only:
       these rules also ride into the trading pages through
       add_progress_marks.py. */
    .ga-consent {
      position: fixed; left: 16px; right: 16px; bottom: 16px; z-index: 1000;
      max-width: 36rem; margin: 0 auto; padding: 14px 16px;
      display: flex; flex-wrap: wrap; align-items: center; gap: 12px;
      background: var(--text); color: var(--bg);
      border: 1px solid var(--line-strong); border-radius: 16px;
      font-size: .94rem; line-height: 1.45;
    }
    .ga-consent__text { margin: 0; flex: 1 1 16rem; }
    .ga-consent__text a { color: inherit; text-decoration: underline; }
    .ga-consent__actions { display: flex; gap: 8px; }
    .ga-consent__button {
      font: inherit; min-height: 44px; padding: 8px 16px; cursor: pointer;
      border: 1px solid currentColor; border-radius: 10px; background: transparent; color: inherit;
    }
    .ga-consent__button:focus-visible, .ga-consent__text a:focus-visible { outline: 3px solid currentColor; outline-offset: 2px; }
    @media print { .ga-consent { display: none; } }
"""


# Reading mode: the generated lesson, course and Subject pages built around
# their content (docs/LESSON-LAYOUT-BACKLOG.md). Appended AFTER UI_CSS so these
# rules win over the shared hero card at equal specificity. Only stylesheet()
# carries it: the hand-written Trading pages take UI_CSS through
# add_progress_marks.py and never see this block.
#
# The measure: a 38rem column, which at the 17px reading size holds about 72
# characters of running prose (WCAG 1.4.8 caps a line at 80; the old card ran
# ~150 on a laptop). Measured in Chrome, not derived from `ch`, which in this
# font stack is wider than an average letter. A code listing of the full 80
# columns scrolls a little inside it, as it already did on a phone.
READING_CSS = """
    body[data-page-kind] .reading-col { max-width: 38rem; margin-inline: auto; }
    body[data-page-kind] .reading p, body[data-page-kind] .reading li,
    body[data-page-kind] .in-brief li, body[data-page-kind] .lesson-summary > p {
      font-size: 1.0625rem; line-height: 1.75;
    }
    body[data-page-kind] .reading { padding: 0; border: 0; background: none; }
    body[data-page-kind] .reading-col > h2 { margin: 0 0 14px; }

    body[data-page-kind="lesson"] [data-ui="hero"].lesson-head {
      display: block; max-width: 38rem; margin: 6px auto 0; padding: 0;
      border: 0; border-radius: 0; background: none; box-shadow: none;
    }
    body[data-page-kind="lesson"] .lesson-head h1 {
      font-size: clamp(1.9rem, 3.4vw, 2.8rem); margin: 8px 0 12px; max-width: 26ch;
    }
    .lesson-kind { margin: 0; font-size: .85rem; font-weight: 650; color: var(--text); letter-spacing: .01em; }
    body[data-page-kind="lesson"] .lesson-head .lesson-lede {
      margin: 0; font-size: 1.15rem; line-height: 1.6; color: var(--text);
    }
    body[data-page-kind="lesson"] .lesson-head .hero-actions { margin-top: 16px; }
    body[data-page-kind="lesson"] .lesson-head .hero-actions:empty { display: none; }

    body[data-page-kind] .in-brief h2, body[data-page-kind] .lesson-summary h2 { font-size: 1.2rem; letter-spacing: -.01em; }
    body[data-page-kind] .in-brief ul, body[data-page-kind] .key-ideas { margin: 0; padding-left: 1.2em; }
    body[data-page-kind] .in-brief li { margin-bottom: 4px; }
    body[data-page-kind] .key-ideas li { margin-bottom: 10px; font-size: 1.0625rem; line-height: 1.75; }
    body[data-page-kind] .lesson-summary h3 { margin: 22px 0 8px; font-size: 1.05rem; }
    body[data-page-kind] .key-figure { margin: 18px 0 0; }
    body[data-page-kind] .key-figure figcaption { margin-top: 8px; font-size: .85rem; color: var(--text); }

    /* Course and Subject pages: a short head, then the list, then "More about"
       (docs/LESSON-LAYOUT-BACKLOG.md C-1, S-1). One centred column, so the
       order of the list reads top to bottom. */
    body[data-page-kind="course"] #main > *, body[data-page-kind="subject"] #main > *,
    body[data-page-kind="course"] [data-ui="course-navigation"] { max-width: 46rem; margin-inline: auto; }
    body[data-page-kind] [data-ui="hero"].page-head {
      display: block; margin-top: 6px; margin-bottom: 0; padding: 0;
      border: 0; border-radius: 0; background: none; box-shadow: none;
    }
    body[data-page-kind] .page-head h1 { font-size: clamp(1.9rem, 3.4vw, 2.8rem); margin: 8px 0 12px; max-width: 26ch; }
    body[data-page-kind] [data-ui="hero"].page-head > .lesson-lede { margin: 0; font-size: 1.1rem; line-height: 1.6; color: var(--text); }
    body[data-page-kind] dl.meta-line {
      display: flex; flex-wrap: wrap; gap: 4px 20px; margin: 14px 0 0; padding: 0;
    }
    body[data-page-kind] dl.meta-line > div {
      display: flex; gap: 6px; align-items: baseline; padding: 0; border: 0; border-radius: 0; background: none;
    }
    body[data-page-kind] dl.meta-line dt { font-size: .85rem; color: var(--text); }
    body[data-page-kind] dl.meta-line dd { margin: 0; font-size: .95rem; font-weight: 700; line-height: 1.4; }
    body[data-page-kind] .page-head .hero-actions { margin-top: 18px; }
    body[data-page-kind] .list-head { margin-bottom: 14px; }
    body[data-page-kind] .list-head h2 { margin: 0 0 6px; }
    body[data-page-kind] .list-head p { margin: 0; color: var(--muted); font-size: .94rem; }
    body[data-page-kind] .list-head .course-progress:empty { display: none; }
    body[data-page-kind="subject"] [data-ui="course-list"] .spine,
    body[data-page-kind="course"] [data-ui="lesson-list"] .syllabus { grid-template-columns: minmax(0, 1fr); gap: 10px; }
    body[data-page-kind="subject"] [data-ui="course-list"] .spine-item,
    body[data-page-kind="course"] [data-ui="lesson-list"] .syllabus-item { padding: 16px 18px; }
    body[data-page-kind] details.more { border-top: 1px solid var(--line); padding-top: 6px; }
    body[data-page-kind] details.more > summary {
      display: flex; align-items: center; gap: 10px; cursor: pointer; list-style: none;
    }
    body[data-page-kind] details.more > summary::-webkit-details-marker { display: none; }
    body[data-page-kind] details.more > summary::before { content: "+"; font-weight: 700; width: 1em; text-align: center; }
    body[data-page-kind] details.more[open] > summary::before { content: "\\2212"; }
    body[data-page-kind] details.more > summary { min-height: 48px; font-size: 1.15rem; font-weight: 700; }
    body[data-page-kind] .more-part { margin-top: 18px; }
    body[data-page-kind] .more-part h2 { margin: 22px 0 8px; font-size: 1.25rem; }
    body[data-page-kind] .more-part h3 { margin: 18px 0 8px; font-size: 1.05rem; }
    body[data-page-kind] .outcome h3 { margin: 16px 0 4px; }
    body[data-page-kind] .outcome p { margin: 0; }
    body[data-page-kind] .more-part p { line-height: 1.7; }

    /* Reading mode (Release 2): the slim lesson bar is the one thing that
       stays on screen, so the masthead scrolls away on a lesson. */
    body[data-page-kind="lesson"] [data-ui="masthead"] { position: static; }
    body[data-page-kind] .lesson-bar {
      position: sticky; top: 0; z-index: 30; display: flex; align-items: center; gap: 10px;
      max-width: 46rem; margin: 0 auto 10px; padding: 4px 8px 4px 14px;
      border: 1px solid var(--line); border-top: 0; border-radius: 0 0 12px 12px;
      background: color-mix(in srgb, var(--panel-solid) 92%, transparent); backdrop-filter: blur(14px);
    }
    body[data-page-kind] .lesson-bar .bar-course {
      display: block; flex: 1 1 auto; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
      line-height: 44px; font-size: .88rem; font-weight: 650; color: var(--text); text-decoration: none;
    }
    body[data-page-kind] .lesson-bar .bar-steps { display: flex; gap: 2px; margin: 0; padding: 0; list-style: none; flex: none; }
    body[data-page-kind] .lesson-bar .bar-steps a {
      display: inline-flex; align-items: center; min-height: 44px; padding: 0 10px; border-radius: 9px;
      font-size: .88rem; font-weight: 650; color: var(--text); text-decoration: none;
    }
    body[data-page-kind] .lesson-bar .bar-steps a[aria-current] { background: var(--cyan); color: var(--on-accent); }
    body[data-page-kind] .lesson-bar .bar-actions { flex: none; }
    body[data-page-kind] .lesson-bar .bar-actions:empty { display: none; }
    body[data-page-kind] .lesson-bar .bar-actions .btn { min-height: 44px; padding: 6px 12px; }
    body[data-page-kind="lesson"] :is(#read, #lab, #process, #practice, #check, #recap) { scroll-margin-top: 64px; }
    body[data-page-kind] .lesson-reading .lab-block { margin: 30px 0; }
    body[data-page-kind] .lesson-reading .reading-col + .reading-col { margin-top: 0; }
    body[data-page-kind] .reading-col > .lead-in { margin: 0 0 12px; font-size: 1rem; line-height: 1.65; }
    body[data-page-kind] #check h3 { margin: 0 0 12px; font-size: 1.2rem; letter-spacing: -.01em; }
    body[data-page-kind] #check h3 ~ h3 { margin-top: 28px; }
    body[data-page-kind] #check .note { margin-top: 12px; }
    body[data-page-kind] .recall-list { display: flex; flex-direction: column; gap: 8px; margin: 4px 0 6px; }
    body[data-page-kind] .recall { padding: 0 16px; border: 1px solid var(--line); border-radius: 12px; background: var(--panel); }
    body[data-page-kind] .recall > summary {
      display: flex; align-items: center; gap: 10px; min-height: 48px; cursor: pointer; list-style: none; font-weight: 650;
    }
    body[data-page-kind] .recall > summary::-webkit-details-marker { display: none; }
    body[data-page-kind] .recall > summary::before { content: "+"; width: 1em; text-align: center; font-weight: 700; }
    body[data-page-kind] .recall[open] > summary::before { content: "\\2212"; }
    body[data-page-kind] .recall > p { margin: 0 0 14px; font-size: 1.0625rem; line-height: 1.75; }
    @media (max-width: 560px) {
      body[data-page-kind] .lesson-bar { padding: 4px 6px; gap: 4px; }
      body[data-page-kind] .lesson-bar .bar-course { display: none; }
      body[data-page-kind] .lesson-bar .bar-steps { flex: 1 1 auto; justify-content: space-between; }
      body[data-page-kind] .lesson-bar .bar-steps a { padding: 0 8px; }
    }
"""

def stylesheet():
    """The stylesheet, with both light paths rendered from LIGHT_TOKENS."""
    return (
        STYLESHEET
        .replace(
            "__MEDIA_LIGHT__",
            "    @media (prefers-color-scheme: light) {\n"
            + _light_block(':root:not([data-theme="dark"])', "        ")
            + "\n    }",
        )
        .replace("__TOGGLE_LIGHT__", _light_block('[data-theme="light"]', "      "))
    ) + feedback.CSS + UI_CSS + READING_CSS
