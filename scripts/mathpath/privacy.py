"""/privacy/: what the site's analytics collects, and the reader's choice.

Rendered through scripts/build_paths.py beside /reels/, so --check covers it.
It is SHARED CHROME, not course material: it teaches nothing and belongs to no
Subject. The words here describe site/analytics.js; if that file changes what
it sends, this page changes in the same commit.

The choice control is wired by CHOICE_JS, an inline script like every other
script on the site (AGENTS.md section 2: all JavaScript is inline, and the
analytics loader is the only <script src>). It reads and sets the choice only
through window.siteAnalytics, which the deferred loader defines -- so it waits
for DOMContentLoaded, which fires after deferred scripts have run. With
scripting off the control stays hidden and the page says analytics never runs
without JavaScript.
"""

from . import chrome

URL = "/privacy/"
RELATIVE = "privacy/index.html"
UPDATED = "2026-12-23"
MEASUREMENT_ID = "G-3R2W18LWFZ"

GOOGLE_PRIVACY = "https://policies.google.com/privacy"
GOOGLE_OPTOUT = "https://tools.google.com/dlpage/gaoptout"

CSS = """
    body[data-page-kind="privacy"] .privacy { max-width: 72ch; }
    body[data-page-kind="privacy"] .privacy h2 { margin-top: 32px; }
    body[data-page-kind="privacy"] .privacy li { margin: 6px 0; }
    body[data-page-kind="privacy"] .privacy code { font-family: var(--mono); font-size: .92em; }
    body[data-page-kind="privacy"] .choice-box {
      margin: 16px 0; padding: 16px; border: 1px solid var(--line-strong);
      border-radius: var(--radius-sm); background: var(--panel);
    }
    body[data-page-kind="privacy"] .choice-state { margin: 0 0 12px; font-weight: 650; }
    body[data-page-kind="privacy"] .choice-actions { display: flex; flex-wrap: wrap; gap: 8px; }
    body[data-page-kind="privacy"] .choice-actions button {
      min-height: 44px; padding: 8px 18px; cursor: pointer; font: inherit;
      border: 1px solid var(--line-strong); border-radius: 10px;
      background: var(--panel-2); color: var(--text);
    }
    body[data-page-kind="privacy"] .choice-actions button[aria-pressed="true"] { border-color: var(--cyan); box-shadow: inset 0 0 0 1px var(--cyan); }
    body[data-page-kind="privacy"] .choice-actions button:disabled { cursor: not-allowed; opacity: .7; }
"""


CHOICE_JS = """
  /* The "Your choice" control. ES5 only; reads and sets the choice through
     window.siteAnalytics (the first-party analytics loader), and runs on
     DOMContentLoaded, after the deferred loader has defined it. */
  (function () {
    function describe(choice) {
      if (choice === 'gpc') {
        return 'Your browser sends Global Privacy Control, so analytics is off in this ' +
          'browser and Google is not contacted. The buttons are disabled while it is on.';
      }
      if (choice === 'granted') { return 'Allowed. You accepted analytics in this browser.'; }
      if (choice === 'denied') {
        return 'Declined. Analytics is off in this browser and Google is not contacted.';
      }
      return 'No choice saved yet. Visitors in Europe are asked first; elsewhere ' +
        'analytics runs until you decline.';
    }
    function wire() {
      var box = document.getElementById('analyticsChoice');
      var state = document.getElementById('analyticsChoiceState');
      var accept = document.getElementById('analyticsAccept');
      var decline = document.getElementById('analyticsDecline');
      if (!box || !state || !accept || !decline) return;
      function paint() {
        var api = window.siteAnalytics;
        if (!api) {
          state.textContent = 'Analytics did not load on this page, so it is not running.';
          accept.disabled = true;
          decline.disabled = true;
          return;
        }
        var choice = api.choice();
        state.textContent = describe(choice);
        accept.disabled = choice === 'gpc';
        decline.disabled = choice === 'gpc';
        accept.setAttribute('aria-pressed', choice === 'granted' ? 'true' : 'false');
        decline.setAttribute('aria-pressed', choice === 'denied' ? 'true' : 'false');
      }
      function choose(value) {
        var api = window.siteAnalytics;
        if (api && api.choice() !== 'gpc') api.setChoice(value);
        paint();
      }
      accept.addEventListener('click', function () { choose('granted'); });
      decline.addEventListener('click', function () { choose('denied'); });
      box.hidden = false;
      paint();
    }
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', wire);
    } else {
      wire();
    }
  })();
"""


def body():
    return """      <article class="privacy prose">
        <section class="page-head" data-ui="hero">
          <p class="lesson-kind"><span data-ui="page-kind">Privacy</span> &middot; Learn library</p>
          <h1>Privacy and analytics</h1>
          <p class="lesson-lede">This site counts visits with Google Analytics. This page says what that collects, what it never collects, and how to turn it off.</p>
          <p>Last updated {updated}</p>
        </section>

        <h2>What is counted</h2>
        <p>The site uses Google Analytics 4 (measurement ID <code>{gid}</code>) to count:</p>
        <ul>
          <li>visits, and which pages are viewed;</li>
          <li>rough location, to country and city;</li>
          <li>device type and browser type;</li>
          <li>how a visitor arrived (for example a search engine or a link);</li>
          <li>one event, <code>lesson_complete</code>, sent when you press &ldquo;Mark this lesson complete&rdquo;. It names the Subject, course and lesson by their fixed web addresses and nothing else. Unmarking a lesson sends nothing.</li>
        </ul>
        <p>Nothing you type into a lab, a quiz or the feedback panel is sent.</p>

        <h2>Cookies</h2>
        <p>Google Analytics sets two cookies, <code>_ga</code> and <code>_ga_{gid_suffix}</code>, which last up to 2 years. Where consent is required they are set only after you agree: visitors in Europe (the EEA, the UK and Switzerland) are asked first, and nothing loads until they press Accept. If your browser sends Global Privacy Control, analytics does not run at all.</p>

        <h2>What is not done</h2>
        <ul>
          <li>No advertising. Google signals are off and ad personalisation is off.</li>
          <li>Google Analytics does not store full IP addresses.</li>
          <li>Analytics data is kept for 14 months.</li>
          <li>Google acts as the processor of this data. Its policy is at <a href="{privacy}">policies.google.com/privacy</a>, and its browser opt-out add-on is at <a href="{optout}">tools.google.com/dlpage/gaoptout</a>.</li>
        </ul>

        <h2>Your progress stays in your browser</h2>
        <p>Completion marks, recommendations, theme and listening settings are kept in this browser&rsquo;s own storage. Analytics does not receive them: the <code>lesson_complete</code> event above says that a lesson was marked at that moment, never your list of marks.</p>
        <p>Signing in with Microsoft on the Progress page is optional and separate from analytics. It copies your marks to a folder in your own OneDrive and nowhere else. Analytics does not run on the Progress page or on the sign-in page.</p>

        <h2>Your choice</h2>
        <noscript><p>Analytics needs JavaScript. With JavaScript off, analytics never runs and nothing is sent.</p></noscript>
        <div class="choice-box" id="analyticsChoice" data-ui="analytics-choice" hidden>
          <p class="choice-state" id="analyticsChoiceState" role="status" aria-live="polite">Checking&hellip;</p>
          <div class="choice-actions">
            <button type="button" id="analyticsAccept" aria-pressed="false">Allow analytics</button>
            <button type="button" id="analyticsDecline" aria-pressed="false">Decline analytics</button>
          </div>
        </div>
        <p>Your choice is saved in this browser only. Clearing site data for learn.geterdone.io forgets it.</p>

        <h2>Contact</h2>
        <p>Questions about this page: hello@hireanai.net</p>
      </article>
""".format(updated=UPDATED, gid=MEASUREMENT_ID, gid_suffix=MEASUREMENT_ID[2:],
           privacy=GOOGLE_PRIVACY, optout=GOOGLE_OPTOUT)


def page():
    """The /privacy/ document."""
    description = ("What the Learn library's Google Analytics counts, what it never collects, "
                   "and how to turn it off.")
    return "".join([
        chrome.head(title="Privacy | Learn · geterdone.io", description=description,
                    canonical_path=URL, favicon=chrome.FAVICON_PATH, extra_css=CSS,
                    page_kind="privacy"),
        chrome.topbar(up="../"),
        chrome.crumbs([("Learn library", "../"), ("Privacy", None)]),
        '\n    <main id="main">\n',
        body(),
        "    </main>\n",
        chrome.footer(
            "<strong>Privacy.</strong> Analytics counts visits; your progress stays in your browser.",
            "this page describes the site&rsquo;s analytics and is not legal advice.",
            up="../"),
        chrome.close(CHOICE_JS),
    ])
