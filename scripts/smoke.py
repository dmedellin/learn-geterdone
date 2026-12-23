#!/usr/bin/env python3
"""Production smoke client for the learn.geterdone.io course library.

Standard library only, by design: this runs on the production host and inside the
release workflow, where installing third-party packages is not a permitted mutation.

It implements the blocking acceptance checks declared in release/contract.schema.json
(``acceptance.checks``) and uses the identical check ids, so a smoke report line maps
one-to-one onto a contract check:

    internal-health     /healthz is 200 and never cached
    learn-index         / is 200 HTML, is the site index, and links to the path
    trading-path        /paths/trading/ is 200 and is that document: it lists
                        every course on the path, and the last one as a LINK
    capstone-iren-lab   the dated real-data capstone is 200 and is that document:
    capstone-iren-slides
                        its canonical tag, the security, the REAL-DATA notice
                        that replaces the synthetic-examples disclaimer (which
                        would be false there), and the as-of date
    capstone-iren-dataset
                        the capstone's dataset is 200, is served as JSON, and
                        parses
    course-home         /market-structure/ is 200 and is that document
    lesson-page         /market-structure/market-structure/ is 200 and is that
                        document
    lesson-<slug>       one check per remaining lab of course 1, Market
                        Structure: 200 HTML, its own canonical tag, and the
                        educational-use disclaimer
    course2-home        /trade-setup-execution/ is 200 and is that document
    course2-lesson-<slug>
                        one check per lesson of course 2, Trade Setup and
                        Execution, on the same terms
    course3-home        /options-trading/ is 200 and is that document
    course3-lesson-<slug>
                        one check per lesson of course 3, Options Trading, on
                        the same terms
    course4-home        /technical-indicators/ is 200 and is that document
    course4-lesson-<slug>
                        one check per lesson of course 4, Technical Indicators,
                        on the same terms
    journal-schema      /trade-setup-execution/trade-journal-schema.json is 200,
                        is served as JSON, and parses
    trade-plan-schema   /options-trading/options-trade-plan-schema.json is 200,
                        is served as JSON, and parses
    indicator-rule-schema
                        /technical-indicators/indicator-rule-schema.json is 200,
                        is served as JSON, and parses
    self-containment    served HTML references no origin but its own, on EVERY
                        published page
    security-headers    the application security header policy is present
    unknown-path-404    an unknown path is a real 404, not a soft 200 or a redirect

The published URL space: the site index at /, the path page at /paths/trading/,
a home per course (/market-structure/, /trade-setup-execution/, /options-trading/,
/technical-indicators/, /volume-and-order-flow/, /trading-risk-management/,
/backtesting-and-trading-systems/ and /algorithmic-and-automated-trading/), and
each course's lessons beneath its own home -- 128 HTML pages -- plus the two
pages of the dated real-data CAPSTONE under /paths/trading/, for 130, and eight
published JSON assets (seven course schemas and the capstone's dataset). Checking
one page and calling the site smoke-tested is how a hundred and twenty-nine
broken pages ship, so every published URL gets its own check id and its own line
in the report.

Usage:
    python3 scripts/smoke.py https://learn.geterdone.io
    python3 scripts/smoke.py http://127.0.0.1:<LOOPBACK_PORT> --timeout 5
    python3 scripts/smoke.py https://learn.geterdone.io --json

Exit status:
    0  every check passed
    1  at least one check failed (per-check detail is printed)
    2  usage or configuration error

Per platform-ops docs/RELEASE_SAFETY_GATES.md, there is no warning-only result: a
missing, malformed, timed-out, or unexpectedly redirected response is a failure.
"""

from __future__ import annotations

import argparse
import html
import http.client
import json
from html.parser import HTMLParser
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

MAX_BODY_BYTES = 8 * 1024 * 1024
USER_AGENT = "learn-geterdone-smoke/1"

# The published URL space -- the site index, the paths layer, then a course, then
# that course's lessons:
#
#     /                                          the site index (paths + search)
#     /paths/trading/                            the trading PATH PAGE
#     /market-structure/                         course 1 home
#     /market-structure/<lesson>/                course 1's seven labs, in order
#     /trade-setup-execution/                    course 2 home
#     /trade-setup-execution/<lesson>/           course 2's fifteen lessons, in order
#     /trade-setup-execution/trade-journal-schema.json   published JSON asset
#     /options-trading/                          course 3 home
#     /options-trading/<lesson>/                 course 3's sixteen lessons, in order
#     /options-trading/options-trade-plan-schema.json    published JSON asset
#     /technical-indicators/                     course 4 home
#     /technical-indicators/<lesson>/            course 4's sixteen lessons, in order
#     /technical-indicators/indicator-rule-schema.json   published JSON asset
#     /volume-and-order-flow/                    course 5 home
#     /volume-and-order-flow/<lesson>/           course 5's sixteen lessons, in order
#     /volume-and-order-flow/volume-order-flow-rule-schema.json  published JSON asset
#     /trading-risk-management/                  course 6 home
#     /trading-risk-management/<lesson>/         course 6's sixteen lessons, in order
#     /trading-risk-management/trading-risk-plan-schema.json     published JSON asset
#     /backtesting-and-trading-systems/          course 7 home
#     /backtesting-and-trading-systems/<lesson>/ course 7's sixteen lessons, in order
#     /backtesting-and-trading-systems/trading-system-specification-schema.json
#                                                published JSON asset
#     /algorithmic-and-automated-trading/        course 8 home
#     /algorithmic-and-automated-trading/<lesson>/
#                                                course 8's sixteen lessons, in order
#     /algorithmic-and-automated-trading/automated-trading-system-schema.json
#                                                published JSON asset
#     /analytics.js                              the first-party analytics loader
#
# The path page is NOT a course home and NOT a lesson. It is probed by its own
# check id (trading-path) with its own markers, because it is the only page that
# shows the WHOLE path in one place: every other page proves at most that its own
# course exists, and nothing else would notice if an entry silently vanished from
# the spine.
#
# The seven FLAT lesson URLs this site used to serve are retired with no redirect
# stub behind them, and so is course 1's old /market-structure-lab/ prefix (that
# slug named the whole site, not the course). They are not probed here and must
# not be re-added: a path in this file is a path that must answer 200.
#
# Below: (check id, URL path, markers that must appear VERBATIM in the served
# body of that document). The ids are the acceptance-check ids in
# release/contract.json, so one report line maps onto one contract check.
# tests/test_site_invariants.py REQUIRED_PAGES and NON_HTML_ASSETS declare the
# same URL space against the files on disk.
#
# Course 1's lab 01 is NOT listed in COURSE_1_LESSONS: it is addressed through
# --lesson-path/--lesson-marker under the contract id "lesson-page", and course
# 1's home through --course-path/--course-marker, so those flags keep working.
# Courses 2 and 3 arrived after those flags existed and are addressed only by the
# map.
DISCLAIMER_MARKER = "Educational use only"
CANONICAL_ORIGIN = "https://learn.geterdone.io"

SITE_INDEX_PATH = "/"
PATH_PAGE_PATH = "/paths/trading/"
COURSE_PATH = "/market-structure/"
LESSON_01_PATH = COURSE_PATH + "market-structure/"
COURSE_2_PATH = "/trade-setup-execution/"
JOURNAL_SCHEMA_PATH = COURSE_2_PATH + "trade-journal-schema.json"
COURSE_3_PATH = "/options-trading/"
TRADE_PLAN_SCHEMA_PATH = COURSE_3_PATH + "options-trade-plan-schema.json"
COURSE_4_PATH = "/technical-indicators/"
INDICATOR_SCHEMA_PATH = COURSE_4_PATH + "indicator-rule-schema.json"
COURSE_5_PATH = "/volume-and-order-flow/"
VOLUME_RULE_SCHEMA_PATH = COURSE_5_PATH + "volume-order-flow-rule-schema.json"
COURSE_6_PATH = "/trading-risk-management/"
RISK_PLAN_SCHEMA_PATH = COURSE_6_PATH + "trading-risk-plan-schema.json"
COURSE_7_PATH = "/backtesting-and-trading-systems/"
SYSTEM_SPEC_SCHEMA_PATH = COURSE_7_PATH + "trading-system-specification-schema.json"
COURSE_8_PATH = "/algorithmic-and-automated-trading/"
AUTOMATED_SYSTEM_SCHEMA_PATH = COURSE_8_PATH + "automated-trading-system-schema.json"
ANALYTICS_LOADER_PATH = "/analytics.js"

# The capstone: a dated, REAL-DATA worked example published UNDER the path page.
# Two documents and one dataset. They are not a ninth course and not lessons, so
# they are probed by their own ids with their own markers rather than folded into
# the course lists -- whose markers include the educational-use / synthetic
# disclaimer these pages must NOT carry, because their data is real.
CAPSTONE_PATH = PATH_PAGE_PATH + "iren-analysis-2026-08-16/"
CAPSTONE_SLIDES_PATH = CAPSTONE_PATH + "slides/"
CAPSTONE_DATASET_PATH = CAPSTONE_PATH + "iren-analysis-data.json"
CAPSTONE_AS_OF_MARKER = "August 16, 2026"

# ---------------------------------------------------------------------------
# The second path: DISCRETE MATHEMATICS
# ---------------------------------------------------------------------------
# Eight courses and 106 lessons, published at /paths/discrete-math/ and at eight
# top-level course homes. Declared as DATA and expanded below, because these
# pages are GENERATED from content/discrete_math/ -- hand-writing 115 blocks
# would be copying a list that already exists, and the copy is what drifts.
#
# The material marker differs from the trading path's. Every course page of that
# path promises its charts are synthetic; a mathematics page cannot promise that
# and promises instead that a worked example is not a proof. Asserting the wrong
# one would pass while checking nothing, so each path carries its own.
MATH_PATH_PAGE_PATH = "/paths/discrete-math/"
MATH_MATERIAL_MARKER = "a worked example is not a proof"

ALGEBRA_PATH_PAGE_PATH = "/paths/algebra/"
ALGEBRA_MATERIAL_MARKER = (
    "a step that gives the right answer here is not thereby a valid rule"
)


MATH_COURSES = (
    ("logic-and-proof", "Logic and Proof", (
        "propositions-and-truth-values", "logical-connectives", "truth-tables",
        "conditional-statements", "logical-equivalence",
        "tautologies-and-satisfiability", "normal-forms-and-boolean-algebra",
        "predicates-and-quantifiers", "nested-quantifiers",
        "negating-quantified-statements", "rules-of-inference", "direct-proof",
        "contraposition-and-contradiction", "proof-by-cases-and-counterexample",
    )),
    ("sets-relations-functions", "Sets, Relations, and Functions", (
        "sets-and-membership", "subsets-and-power-sets", "set-operations",
        "set-identities", "cartesian-products-and-tuples", "binary-relations",
        "properties-of-relations", "equivalence-relations-and-partitions",
        "partial-orders", "functions", "injective-surjective-bijective",
        "composition-and-inverses", "cardinality-and-countability",
        "the-pigeonhole-principle",
    )),
    ("induction-and-recursion", "Induction and Recursion", (
        "the-well-ordering-principle", "mathematical-induction",
        "induction-with-sums-and-products",
        "induction-with-inequalities-and-divisibility", "strong-induction",
        "recursive-definitions", "structural-induction", "recursive-algorithms",
        "recurrence-relations", "solving-linear-recurrences",
        "divide-and-conquer-recurrences", "loop-invariants-and-correctness",
    )),
    ("combinatorics-and-counting", "Combinatorics and Counting", (
        "sum-and-product-rules", "counting-with-restrictions", "permutations",
        "combinations", "binomial-coefficients", "the-binomial-theorem",
        "permutations-with-repetition", "combinations-with-repetition",
        "inclusion-exclusion", "derangements", "generalized-pigeonhole",
        "generating-functions", "combinatorial-proof",
        "choosing-a-counting-method",
    )),
    ("discrete-probability", "Discrete Probability", (
        "sample-spaces-and-events", "computing-probabilities",
        "probability-axioms", "conditional-probability", "independence",
        "bayes-theorem", "random-variables", "expected-value",
        "linearity-of-expectation", "variance", "binomial-distribution",
        "geometric-distribution",
    )),
    ("number-theory-and-cryptography", "Number Theory and Cryptography", (
        "divisibility-and-the-division-algorithm", "primes-and-factorisation",
        "the-sieve-of-eratosthenes", "greatest-common-divisor",
        "the-euclidean-algorithm", "bezout-and-modular-inverses",
        "modular-arithmetic", "modular-exponentiation", "linear-congruences",
        "chinese-remainder-theorem", "fermat-and-euler",
        "hashing-and-pseudorandom-numbers", "classical-ciphers",
        "rsa-encryption",
    )),
    ("graphs-and-trees", "Graphs and Trees", (
        "graphs-and-graph-models", "degree-and-the-handshake-theorem",
        "graph-representations", "paths-and-connectivity", "graph-isomorphism",
        "bipartite-graphs", "euler-and-hamilton", "graph-traversal",
        "shortest-paths", "trees", "tree-traversals", "spanning-trees",
        "graph-colouring", "planar-graphs",
    )),
    ("algorithms-and-complexity", "Algorithms and Complexity", (
        "algorithms-and-pseudocode", "correctness-and-termination",
        "growth-of-functions", "big-o-notation",
        "analysing-iterative-algorithms", "searching-and-sorting",
        "divide-and-conquer", "recursion-trees-and-amortised-analysis",
        "greedy-algorithms", "dynamic-programming", "complexity-classes",
        "decidability-and-the-halting-problem",
    )),
)


def canonical_marker(path):
    """The marker that proves WHICH document was served.

    Course and lesson paths overlap by construction: /trade-setup-execution/ is a
    prefix of /trade-setup-execution/confluence/, and every course home links to
    every one of its lessons, so a bare path substring is satisfied by several
    different documents -- the home passes the lesson's check and the lesson
    passes the home's. A page has exactly ONE rel=canonical, and the closing
    quote ends the prefix, so the full opening tag is satisfied by exactly one
    document in the whole site. That is what makes these checks independent
    evidence rather than a shared 200.
    """
    return '<link rel="canonical" href="%s%s"' % (CANONICAL_ORIGIN, path)


def page_markers(path, *extra):
    """Identity (the canonical tag), then whatever else the page must carry.

    Every course and lesson page is trading material, so the educational-use
    disclaimer is part of every page check, never an extra. The site index and
    the path page are shared chrome and are checked with their own markers: a
    subject-specific disclaimer is not theirs to carry.
    """
    return (canonical_marker(path),) + tuple(extra) + (DISCLAIMER_MARKER,)


def generated_page_markers(path, material, *extra):
    """Identity, then what a GENERATED course page owes its reader.

    Deliberately not page_markers(): the trading path's promise is that its
    charts are synthetic, and on a mathematics or algebra page that sentence
    would be meaningless. What is asserted instead is the promise those pages
    actually make. The promise is a PARAMETER rather than a constant, because it
    differs per subject -- discrete mathematics warns that a worked example is
    not a proof, algebra that a step which happens to work is not a rule -- and
    asserting the wrong one would pass while checking nothing. Every path keeps
    the educational-use line.
    """
    return (
        (canonical_marker(path),)
        + tuple(extra)
        + (DISCLAIMER_MARKER, material)
    )


def real_data_page_markers(path, *extra):
    """Identity, then the notice a REAL-DATA page owes its reader.

    Deliberately NOT page_markers(): that appends the educational-use /
    synthetic-examples disclaimer, and on a page built from real market data
    that sentence is false. What replaces it is strictly more, not less --
    the data is real, this is not advice, it is not a signal, and the as-of
    DATE, because the analysis ages and a reader arriving months later must be
    able to see that it is a snapshot rather than a live view. A served page
    that dropped the date would pass a bare 200 and mislead every reader after
    the first week, so the date is a marker like any other.

    tests/test_site_invariants.py REAL_DATA_PAGES asserts the same requirement
    against the files on disk, phrase for phrase.
    """
    return (canonical_marker(path),) + tuple(extra) + (
        "real market data",
        "not a trade signal",
        CAPSTONE_AS_OF_MARKER,
    )


# (check id, path, markers) for the capstone's two pages. Ids are under the 72
# characters release/contract.schema.json allows.
CAPSTONE_PAGES = (
    (
        "capstone-iren-lab",
        CAPSTONE_PATH,
        real_data_page_markers(CAPSTONE_PATH, "IREN"),
    ),
    (
        "capstone-iren-slides",
        CAPSTONE_SLIDES_PATH,
        real_data_page_markers(CAPSTONE_SLIDES_PATH, "IREN"),
    ),
)

COURSE_1_TITLE_MARKER = "Market Structure"
COURSE_2_TITLE_MARKER = "Trade Setup and Execution"
COURSE_3_TITLE_MARKER = "Options Trading"
COURSE_4_TITLE_MARKER = "Technical Indicators"
COURSE_5_TITLE_MARKER = "Volume and Order Flow"
COURSE_6_TITLE_MARKER = "Trading Risk Management"
COURSE_7_TITLE_MARKER = "Backtesting and Trading Systems"
COURSE_8_TITLE_MARKER = "Algorithmic and Automated Trading"

# The path page's markers. They are NOT page_markers(): the path page is shared
# chrome, not course material, so the educational-use disclaimer is not part of
# its identity -- the same frame is meant to hold a mathematics path next. The
# canonical tag proves WHICH document was served; the other three prove the two
# halves of the path actually rendered: a published course, an announced one,
# and the words that mark an announced one as unavailable.
#
# These markers used to MOVE as the path advanced: they named the last published
# course and the first announced one, so the pair changed at every course launch
# and proved the published/announced boundary had rendered on the correct side.
# There is no boundary left. Course 8 shipped, the path is complete, and
# "Not yet available" is retired from this tuple rather than kept as a marker
# that would now FAIL against a correct page -- a smoke check that demands stale
# copy is worse than no check.
#
# What replaces it is the fact that is true from here on: the LAST course on the
# path is named, and it is named as a link to its own home. The href is what
# distinguishes "the spine lists course 8" from "the spine still mentions course
# 8 as an announcement", which is the same thing the retired marker was for.
PATH_PAGE_MARKERS = (
    canonical_marker(PATH_PAGE_PATH),
    COURSE_7_TITLE_MARKER,
    COURSE_8_TITLE_MARKER,
    'href="../..%s"' % COURSE_8_PATH,
)

# Course 1, labs 02-07. Lab titles avoid "&" on purpose: a title may be served
# escaped or raw, and the marker must match the bytes either way.
COURSE_LESSONS = (
    (
        "lesson-ranges-breakouts-liquidity",
        COURSE_PATH + "ranges-breakouts-liquidity/",
        page_markers(COURSE_PATH + "ranges-breakouts-liquidity/", "Liquidity Sweeps Lab"),
    ),
    (
        "lesson-multi-timeframe-market-structure",
        COURSE_PATH + "multi-timeframe-market-structure/",
        page_markers(COURSE_PATH + "multi-timeframe-market-structure/",
                     "Multi-Timeframe Market Structure Lab"),
    ),
    (
        "lesson-pullbacks-entry-models",
        COURSE_PATH + "pullbacks-entry-models/",
        page_markers(COURSE_PATH + "pullbacks-entry-models/", "Entry Models Lab"),
    ),
    (
        "lesson-invalidation-stops-risk-reward",
        COURSE_PATH + "invalidation-stops-risk-reward/",
        page_markers(COURSE_PATH + "invalidation-stops-risk-reward/", "Reward-to-Risk Lab"),
    ),
    (
        "lesson-volume-relative-strength",
        COURSE_PATH + "volume-relative-strength/",
        page_markers(COURSE_PATH + "volume-relative-strength/", "Relative Strength Lab"),
    ),
    (
        "lesson-options-contract-selection",
        COURSE_PATH + "options-contract-selection/",
        page_markers(COURSE_PATH + "options-contract-selection/",
                     "Options Contract Selection Lab"),
    ),
)

# Course 2, lessons 01-15, in course order. The check ids are course-scoped:
# course 1's ids are unprefixed for historical reasons and cannot change without
# invalidating recorded evidence, but a slug is only unique WITHIN a course, so
# every later course names its course in the id. Two courses that both teach
# "confluence" must not collide into one check.
COURSE_2_LESSON_SLUGS = (
    "trade-thesis",
    "support-resistance",
    "confluence",
    "breakout-setups",
    "pullback-setups",
    "reversal-setups",
    "entry-confirmation",
    "stop-loss-placement",
    "profit-targets",
    "risk-to-reward",
    "position-sizing",
    "trade-management",
    "backtesting",
    "trading-journal",
    "performance-review",
)

COURSE_2_LESSONS = tuple(
    (
        "course2-lesson-%s" % slug,
        COURSE_2_PATH + slug + "/",
        page_markers(COURSE_2_PATH + slug + "/", COURSE_2_TITLE_MARKER),
    )
    for slug in COURSE_2_LESSON_SLUGS
)

# Course 3, lessons 01-16, in course order, on the same terms as course 2: the
# ids name the course because a slug is unique only within one.
COURSE_3_LESSON_SLUGS = (
    "options-contract-fundamentals",
    "calls-and-puts",
    "moneyness",
    "option-premium",
    "option-chain-and-liquidity",
    "expiration-and-time-decay",
    "implied-volatility",
    "delta-and-gamma",
    "theta-and-vega",
    "long-calls-and-long-puts",
    "covered-calls",
    "cash-secured-puts",
    "vertical-debit-spreads",
    "vertical-credit-spreads",
    "exercise-assignment-and-expiration",
    "options-trade-planning",
)

COURSE_3_LESSONS = tuple(
    (
        "course3-lesson-%s" % slug,
        COURSE_3_PATH + slug + "/",
        page_markers(COURSE_3_PATH + slug + "/", COURSE_3_TITLE_MARKER),
    )
    for slug in COURSE_3_LESSON_SLUGS
)

# Course 4, lessons 01-16, in course order, on the same terms.
COURSE_4_LESSON_SLUGS = (
    "technical-indicator-fundamentals",
    "moving-averages",
    "moving-average-crossovers",
    "relative-strength-index",
    "stochastic-oscillator",
    "macd",
    "average-directional-index",
    "average-true-range",
    "bollinger-bands",
    "keltner-channels",
    "donchian-channels",
    "rate-of-change-and-momentum",
    "indicator-divergence",
    "combining-indicators",
    "indicator-selection-by-market-regime",
    "indicator-based-trading-rules",
)

COURSE_4_LESSONS = tuple(
    (
        "course4-lesson-%s" % slug,
        COURSE_4_PATH + slug + "/",
        page_markers(COURSE_4_PATH + slug + "/", COURSE_4_TITLE_MARKER),
    )
    for slug in COURSE_4_LESSON_SLUGS
)

# Course 5, lessons 01-16, in course order, on the same terms.
COURSE_5_LESSON_SLUGS = (
    "volume-fundamentals",
    "price-volume-relationships",
    "relative-volume-and-volume-spikes",
    "volume-confirmation",
    "on-balance-volume",
    "accumulation-distribution-and-chaikin-money-flow",
    "volume-weighted-average-price",
    "anchored-volume-weighted-average-price",
    "volume-profile",
    "value-area-poc-hvn-lvn",
    "bid-ask-spread-and-order-types",
    "time-and-sales",
    "footprint-charts-and-bid-ask-delta",
    "cumulative-volume-delta",
    "order-book-and-market-depth",
    "volume-and-order-flow-trading-rules",
)

COURSE_5_LESSONS = tuple(
    (
        "course5-lesson-%s" % slug,
        COURSE_5_PATH + slug + "/",
        page_markers(COURSE_5_PATH + slug + "/", COURSE_5_TITLE_MARKER),
    )
    for slug in COURSE_5_LESSON_SLUGS
)

# Course 6, lessons 01-16, in course order, on the same terms.
COURSE_6_LESSON_SLUGS = (
    "risk-management-fundamentals",
    "account-risk-and-risk-budget",
    "risk-per-trade",
    "stop-loss-and-structural-invalidation",
    "position-sizing",
    "reward-to-risk-and-r-multiples",
    "win-rate-average-win-loss-and-expectancy",
    "losing-streaks-and-drawdown",
    "risk-of-ruin",
    "volatility-and-atr-based-risk",
    "gap-slippage-liquidity-and-execution-risk",
    "leverage-and-margin-risk",
    "correlation-concentration-and-portfolio-exposure",
    "options-risk-management",
    "daily-and-weekly-risk-limits",
    "trading-risk-plan",
)

# The check id carries the course number, not the slug alone: course 2 and
# course 6 both ship a "position-sizing" lesson, and two checks with one id
# would collapse into a single report line for two different URLs.
COURSE_6_LESSONS = tuple(
    (
        "course6-lesson-%s" % slug,
        COURSE_6_PATH + slug + "/",
        page_markers(COURSE_6_PATH + slug + "/", COURSE_6_TITLE_MARKER),
    )
    for slug in COURSE_6_LESSON_SLUGS
)

# Course 7, lessons 01-16, in course order, on the same terms.
COURSE_7_LESSON_SLUGS = (
    "backtesting-fundamentals",
    "testable-trading-rules-and-hypotheses",
    "historical-data-and-data-quality",
    "survivorship-selection-and-corporate-actions",
    "timeframes-sessions-and-bar-construction",
    "signal-timing-look-ahead-bias-and-data-leakage",
    "trade-execution-simulation",
    "position-sizing-and-portfolio-accounting",
    "transaction-costs-spread-slippage-and-liquidity",
    "trade-log-equity-curve-and-drawdown",
    "performance-metrics-and-expectancy",
    "benchmarking-and-risk-adjusted-performance",
    "in-sample-validation-and-out-of-sample-data",
    "walk-forward-testing",
    "overfitting-sensitivity-monte-carlo-and-stress-testing",
    "trading-system-specification-and-backtest-report",
)

COURSE_7_LESSONS = tuple(
    (
        "course7-lesson-%s" % slug,
        COURSE_7_PATH + slug + "/",
        page_markers(COURSE_7_PATH + slug + "/", COURSE_7_TITLE_MARKER),
    )
    for slug in COURSE_7_LESSON_SLUGS
)

# Course 8, lessons 01-16, in course order, on the same terms.
COURSE_8_LESSON_SLUGS = (
    "algorithmic-and-automated-trading-fundamentals",
    "trading-system-architecture-and-components",
    "market-data-ingestion-and-normalization",
    "time-sessions-events-and-scheduling",
    "signal-engine-and-strategy-state",
    "portfolio-position-and-risk-engine",
    "broker-apis-and-order-lifecycle",
    "order-management-and-execution",
    "paper-trading-and-forward-testing",
    "scanners-alerts-and-human-approval",
    "reliability-idempotency-retries-and-recovery",
    "observability-logging-and-auditability",
    "security-secrets-permissions-and-kill-switches",
    "deployment-environments-and-configuration",
    "ai-assisted-and-agentic-trading-workflows",
    "automated-trading-system-specification-and-production-readiness",
)

# A check id is a REPORT KEY, and release/contract.schema.json caps it at 72
# characters. Course 8's lesson 16 has the longest slug in the library, and
# "course8-lesson-" + that slug is 78 -- so this one id is shortened HERE,
# explicitly, next to the rule that forces it, rather than by truncating every
# id in the file to fit the worst case. The id must stay identical to the one in
# release/contract.json: one smoke report line maps onto one acceptance check,
# and tests/test_site_invariants.py asserts exactly that in
# TestDeclaredUrlSpaceAgrees.test_smoke_check_ids_are_release_contract_check_ids.
CHECK_ID_OVERRIDES = {
    "automated-trading-system-specification-and-production-readiness":
        "course8-lesson-system-specification-and-production-readiness",
}


def lesson_check_id(course_number, slug):
    return CHECK_ID_OVERRIDES.get(slug, "course%d-lesson-%s" % (course_number, slug))


COURSE_8_LESSONS = tuple(
    (
        lesson_check_id(8, slug),
        COURSE_8_PATH + slug + "/",
        page_markers(COURSE_8_PATH + slug + "/", COURSE_8_TITLE_MARKER),
    )
    for slug in COURSE_8_LESSON_SLUGS
)

# (check id, URL path, markers) for every course home addressed by the map.
# Course 1's home is not here: it comes from --course-path/--course-marker.
COURSE_HOMES = (
    (
        "course2-home",
        COURSE_2_PATH,
        page_markers(COURSE_2_PATH, COURSE_2_TITLE_MARKER),
    ),
    (
        "course3-home",
        COURSE_3_PATH,
        page_markers(COURSE_3_PATH, COURSE_3_TITLE_MARKER),
    ),
    (
        "course4-home",
        COURSE_4_PATH,
        page_markers(COURSE_4_PATH, COURSE_4_TITLE_MARKER),
    ),
    (
        "course5-home",
        COURSE_5_PATH,
        page_markers(COURSE_5_PATH, COURSE_5_TITLE_MARKER),
    ),
    (
        "course6-home",
        COURSE_6_PATH,
        page_markers(COURSE_6_PATH, COURSE_6_TITLE_MARKER),
    ),
    (
        "course7-home",
        COURSE_7_PATH,
        page_markers(COURSE_7_PATH, COURSE_7_TITLE_MARKER),
    ),
    (
        "course8-home",
        COURSE_8_PATH,
        page_markers(COURSE_8_PATH, COURSE_8_TITLE_MARKER),
    ),
)

# Published, and not documents. The lessons that export and import these shapes
# point the reader at the files, so each is a live URL like any other -- but an
# HTML-shaped assertion against a JSON body proves nothing, so each gets a check
# that fits what it is: served as JSON, parses, and declares the schema id its
# lessons exchange. Each id also discriminates: no HTML page served by mistake at
# one of these paths would contain that string inside valid JSON. A second asset
# is a second ENTRY here, never a reason to loosen a page check so both fit one.
# (check id, URL path, markers) for the discrete mathematics path: its path
# page, its eight course homes and its 106 lessons. Generated from MATH_COURSES
# for the same reason the pages are generated from the content package -- one
# declaration, expanded, rather than 115 hand-written blocks that can drift.
MATH_PATH_PAGE_MARKERS = (
    canonical_marker(MATH_PATH_PAGE_PATH),
    MATH_COURSES[0][1],
    MATH_COURSES[-1][1],
    'href="../../%s/"' % MATH_COURSES[-1][0],
)

MATH_COURSE_HOMES = tuple(
    (
        "math-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, MATH_MATERIAL_MARKER, title),
    )
    for number, (slug, title, _lessons) in enumerate(MATH_COURSES, start=1)
)

MATH_COURSE_LESSONS = tuple(
    (
        "math-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), MATH_MATERIAL_MARKER, title),
    )
    for number, (slug, title, lessons) in enumerate(MATH_COURSES, start=1)
    for lesson in lessons
)

# ---------------------------------------------------------------------------
# The third path: ALGEBRA. Same shape, its own material promise.
# ---------------------------------------------------------------------------
# Lesson order here is CONTENT order, and a test asserts it stays that way.
# It drifted once and the damage surfaced in the release contract, whose
# per-lesson descriptions were generated from this ordering and so numbered
# sixteen lessons by a position they no longer occupied.
ALGEBRA_COURSES = (
    ("algebra-foundations", "Foundations of Algebra", (
        "real-numbers-and-the-number-line", "order-of-operations",
        "algebraic-expressions-and-terms", "properties-of-the-real-numbers",
        "absolute-value", "integer-exponents", "scientific-notation",
        "roots-and-radicals", "rational-exponents", "the-distributive-law",
        "combining-like-terms", "evaluating-expressions",
        "translating-words-into-algebra"
    )),
    ("linear-equations-and-inequalities", "Linear Equations and Inequalities", (
        "what-it-means-to-solve-an-equation", "one-and-two-step-equations",
        "variables-on-both-sides", "equations-with-fractions",
        "literal-equations-and-formulas", "identities-and-contradictions",
        "ratio-proportion-and-percent", "modelling-with-linear-equations",
        "linear-inequalities", "compound-inequalities",
        "absolute-value-equations", "absolute-value-inequalities",
        "interval-and-set-builder-notation"
    )),
    ("lines-functions-and-graphs", "Lines, Functions and Graphs", (
        "the-coordinate-plane", "graphing-a-linear-equation", "slope",
        "slope-intercept-form", "point-slope-and-standard-form",
        "parallel-and-perpendicular-lines",
        "linear-inequalities-in-two-variables", "what-a-function-is",
        "function-notation", "domain-and-range", "piecewise-functions",
        "transformations-of-graphs", "composition-of-functions",
        "inverse-functions"
    )),
    ("polynomials-and-factoring", "Polynomials and Factoring", (
        "polynomials-degree-and-standard-form",
        "adding-and-subtracting-polynomials", "multiplying-polynomials",
        "special-products", "factoring-out-the-greatest-common-factor",
        "factoring-by-grouping", "factoring-simple-trinomials",
        "the-ac-method", "factoring-special-forms",
        "polynomial-long-division",
        "synthetic-division-and-the-remainder-theorem",
        "the-factor-theorem-and-rational-roots",
        "graphs-of-polynomial-functions"
    )),
    ("rational-and-radical-expressions", "Rational and Radical Expressions", (
        "rational-expressions-and-their-domains",
        "simplifying-rational-expressions",
        "multiplying-and-dividing-rational-expressions",
        "adding-and-subtracting-rational-expressions", "complex-fractions",
        "solving-rational-equations", "graphs-and-asymptotes",
        "simplifying-radical-expressions", "operations-with-radicals",
        "rationalizing-denominators", "solving-radical-equations",
        "radical-functions-and-their-graphs"
    )),
    ("quadratics-and-complex-numbers", "Quadratics and Complex Numbers", (
        "quadratic-equations-and-the-zero-product-property",
        "solving-by-factoring", "the-square-root-property",
        "completing-the-square", "the-quadratic-formula",
        "the-discriminant", "complex-numbers",
        "operations-with-complex-numbers", "complex-roots-of-quadratics",
        "graphs-of-quadratic-functions",
        "vertex-form-and-the-axis-of-symmetry",
        "maximum-and-minimum-problems", "quadratic-inequalities",
        "equations-reducible-to-quadratic-form"
    )),
    ("exponential-and-logarithmic-functions", "Exponential and Logarithmic Functions", (
        "exponential-functions", "growth-and-decay", "the-number-e",
        "what-a-logarithm-is", "logarithmic-functions-and-their-graphs",
        "the-laws-of-logarithms", "common-and-natural-logarithms",
        "change-of-base", "solving-exponential-equations",
        "solving-logarithmic-equations",
        "compound-interest-and-continuous-growth", "logarithmic-scales"
    )),
    ("systems-and-matrices", "Systems and Matrices", (
        "systems-of-two-linear-equations", "solving-by-substitution",
        "solving-by-elimination", "systems-in-three-variables",
        "matrices-and-row-operations", "gaussian-elimination",
        "matrix-arithmetic", "determinants-and-cramers-rule",
        "inverse-matrices", "systems-of-inequalities-and-linear-programming"
    )),
    ("sequences-and-series", "Sequences and Series", (
        "sequences-and-recursion", "sigma-notation",
        "arithmetic-sequences-and-series", "geometric-sequences-and-series",
        "partial-sums-and-telescoping", "infinite-geometric-series",
        "repeating-decimals-as-series",
        "annuities-and-accumulated-payments", "pascals-triangle",
        "the-binomial-theorem", "the-general-term-of-an-expansion"
    )),
)

ALGEBRA_PATH_PAGE_MARKERS = (
    canonical_marker(ALGEBRA_PATH_PAGE_PATH),
    ALGEBRA_COURSES[0][1],
    ALGEBRA_COURSES[-1][1],
    'href="../../%s/"' % ALGEBRA_COURSES[-1][0],
)

ALGEBRA_COURSE_HOMES = tuple(
    (
        "algebra-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, ALGEBRA_MATERIAL_MARKER, title),
    )
    for number, (slug, title, _lessons) in enumerate(ALGEBRA_COURSES, start=1)
)

ALGEBRA_COURSE_LESSONS = tuple(
    (
        "algebra-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), ALGEBRA_MATERIAL_MARKER, title),
    )
    for number, (slug, title, lessons) in enumerate(ALGEBRA_COURSES, start=1)
    for lesson in lessons
)

# The System Design path. Generated from content/system_design/ and kept in the
# same shape as the two paths above it: one row per course, and the check ids
# built from it so smoke and the invariant suite cannot probe different sets.
SYSDESIGN_PATH_PAGE_PATH = "/paths/system-design/"
SYSDESIGN_MATERIAL_MARKER = "only as true as its assumptions"
SYSDESIGN_COURSES = (
    ("capacity-estimation", "Capacity Estimation", (
        "orders-of-magnitude", "rates-and-the-day-in-seconds",
        "read-write-ratio", "storage-from-ingest-and-retention",
        "bandwidth-bits-and-overhead", "latency-numbers-on-a-log-scale",
        "peak-to-average", "from-request-cost-to-machine-count",
        "memory-and-the-working-set", "triangulating-an-estimate"
    )),
    ("latency-and-the-tail", "Latency and the Tail", (
        "latency-is-not-throughput", "the-speed-of-light-floor",
        "round-trips-not-bytes", "serial-sums-parallel-maxes",
        "percentiles-from-a-sample", "tail-amplification-under-fan-out",
        "hedged-requests", "percentiles-do-not-add", "latency-budgets",
        "timeouts-and-retries-in-the-budget", "packet-loss-and-throughput"
    )),
    ("queues-and-utilisation", "Queues and Utilisation", (
        "arrival-rate-service-rate-utilisation", "littles-law-from-a-trace",
        "sizing-with-littles-law", "why-queues-form-below-full-utilisation",
        "memoryless-waiting", "poisson-arrivals-and-bursts",
        "the-mm1-queue", "the-knee", "variability-and-kingman",
        "many-servers-and-pooling", "bounded-queues-and-loss",
        "token-buckets-and-rate-limiting", "transient-overload-and-backlog"
    )),
    ("caching-and-hit-rates", "Caching and Hit Rates", (
        "hit-rate-and-backend-load", "average-latency-under-a-cache",
        "popularity-is-skewed", "cache-size-and-hit-rate",
        "replacement-policies-on-a-trace", "ttl-and-staleness",
        "cache-stampedes", "write-policies", "multi-level-caches",
        "cdn-egress-and-origin-load"
    )),
    ("availability-and-failure", "Availability and Failure", (
        "nines-and-downtime", "mtbf-and-mttr", "chains-multiply",
        "redundancy-and-parallel-paths", "k-of-n-and-quorums",
        "correlated-failure", "error-budgets",
        "retries-and-request-amplification", "retry-storms",
        "backoff-and-jitter", "load-shedding-and-circuit-breakers",
        "replica-loss-and-durability", "shuffle-sharding"
    )),
    ("replication-and-consistency", "Replication and Consistency", (
        "reads-scale-writes-do-not",
        "synchronous-writes-wait-for-the-slowest",
        "replication-lag-and-stale-reads", "quorums-overlap",
        "quorum-latency", "sloppy-quorums",
        "majorities-and-fault-tolerance", "randomised-election-timeouts",
        "lamport-clocks", "vector-clocks-and-concurrency",
        "physical-clocks-and-drift", "linearizability-by-enumeration",
        "conflict-resolution-counted"
    )),
    ("partitioning-and-load-balancing", "Partitioning and Load Balancing", (
        "how-many-shards", "hash-partitioning-and-imbalance",
        "rehashing-when-n-changes", "consistent-hashing-and-virtual-nodes",
        "range-partitioning-and-hot-ranges", "hot-keys-and-salting",
        "stragglers", "the-power-of-two-choices", "scatter-gather-cost",
        "local-vs-global-secondary-indexes", "cross-shard-transactions",
        "rebalancing-cost"
    )),
    ("storage-engines-and-indexes", "Storage Engines and Indexes", (
        "sequential-vs-random-io", "the-height-of-a-b-tree",
        "hash-vs-tree-for-ranges", "the-write-cost-of-an-index",
        "write-amplification-in-lsm-trees", "bloom-filters",
        "the-rum-trade-off", "fsync-and-group-commit",
        "row-vs-column-storage", "working-set-and-the-page-cache",
        "rpo-and-rto"
    )),
    ("scaling-laws-and-cost", "Scaling Laws and Cost", (
        "amdahls-law", "the-universal-scalability-law",
        "batching-cost-and-latency", "vertical-vs-horizontal",
        "utilisation-and-waste", "reserved-vs-on-demand", "autoscaling-lag",
        "cost-per-request", "storage-tiers", "compress-or-not",
        "move-the-data-or-the-compute"
    )),
    ("measuring-systems", "Measuring Systems", (
        "slis-as-ratios", "percentiles-do-not-average",
        "histograms-and-bucket-error", "coordinated-omission",
        "scrape-intervals", "sampling-and-rare-events",
        "metric-cardinality", "how-long-to-run-a-load-test",
        "burn-rate-alerts", "threshold-alerts-and-false-alarms"
    )),
)

SYSDESIGN_PATH_PAGE_MARKERS = (
    canonical_marker(SYSDESIGN_PATH_PAGE_PATH),
    SYSDESIGN_COURSES[0][1],
    SYSDESIGN_COURSES[-1][1],
    'href="../../%s/"' % SYSDESIGN_COURSES[-1][0],
)

SYSDESIGN_COURSE_HOMES = tuple(
    (
        "sysdesign-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, SYSDESIGN_MATERIAL_MARKER, title),
    )
    for number, (slug, title, _lessons) in enumerate(SYSDESIGN_COURSES, start=1)
)

SYSDESIGN_COURSE_LESSONS = tuple(
    (
        "sysdesign-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), SYSDESIGN_MATERIAL_MARKER, title),
    )
    for number, (slug, title, lessons) in enumerate(SYSDESIGN_COURSES, start=1)
    for lesson in lessons
)

# The Algorithms path. Generated from content/algorithms/ and kept in the
# same shape as the three paths above it: one row per course, and the check
# ids built from it so smoke and the invariant suite cannot probe different
# URL sets.
ALGO_PATH_PAGE_PATH = "/paths/algorithms/"
ALGO_MATERIAL_MARKER = "a count on one input is not a bound"
ALGO_COURSES = (
    ("data-structures", "Data Structures", (
        "arrays-linked-lists-and-the-cost-model",
        "stacks-queues-and-the-two-stack-queue",
        "priority-queues-and-binary-heaps", "building-a-heap-in-linear-time",
        "hashing-with-chaining", "open-addressing-and-linear-probing",
        "resizing-and-the-load-factor", "binary-search-trees",
        "the-shape-problem-and-random-bsts", "rotations-and-the-avl-invariant",
        "avl-insertion", "augmenting-a-tree", "union-find",
        "choosing-a-structure"
    )),
    ("sorting-and-selection", "Sorting and Selection", (
        "what-a-sort-must-promise", "partitioning",
        "quicksort-and-its-worst-case", "randomised-quicksort", "heapsort",
        "counting-sort", "radix-sort", "bucket-sort-and-average-case-claims",
        "quickselect", "median-of-medians", "adversary-arguments",
        "k-way-merge-and-external-sorting"
    )),
    ("graph-algorithms", "Graph Algorithms", (
        "depth-first-search-and-the-timestamps", "topological-order",
        "bridges-and-cut-vertices", "strongly-connected-components",
        "the-cut-property", "kruskals-algorithm", "prims-algorithm",
        "relaxation-and-dijkstras-schedule",
        "negative-weights-and-bellman-ford",
        "shortest-and-longest-paths-in-a-dag", "augmenting-paths",
        "max-flow-and-min-cut", "bipartite-matching"
    )),
    ("greedy-and-matroids", "Greedy Algorithms and Matroids", (
        "greedy-rules-and-the-optimum", "the-exchange-argument",
        "interval-partitioning-and-the-depth", "huffman-codes",
        "why-huffman-is-optimal", "independence-systems-and-matroids",
        "greedy-for-every-weighting", "stable-matching-and-who-it-favours",
        "caching-and-the-offline-bound", "fractional-and-0-1-knapsack"
    )),
    ("dynamic-programming", "Dynamic Programming and Optimal Substructure", (
        "where-the-greedy-choice-fails",
        "overlapping-subproblems-and-the-memo",
        "the-fill-order-is-part-of-the-algorithm",
        "every-bracketing-and-the-one-the-table-found",
        "the-knapsack-table-and-what-each-cell-reads",
        "one-row-and-the-direction-of-the-loop",
        "edit-distance-and-performing-the-script",
        "the-tails-array-is-not-the-subsequence",
        "combinations-or-ordered-sequences", "dynamic-programming-on-a-tree",
        "won-and-lost-positions", "subsets-as-a-table-and-where-it-loses"
    )),
    ("strings-and-pattern-matching", "Strings and Pattern Matching", (
        "naive-matching-and-the-two-numbers",
        "where-the-simple-algorithm-wins", "the-text-built-to-reach-the-bound",
        "borders-and-the-failure-function", "the-amortised-bound-as-a-count",
        "the-matcher-as-a-machine", "shifting-by-more-than-one",
        "the-text-where-nothing-is-skipped",
        "a-rolling-hash-and-its-collisions", "choosing-a-modulus",
        "one-pass-for-every-word", "the-suffix-array-and-what-it-answers"
    )),
    ("geometric-algorithms", "Geometric Algorithms", (
        "the-orientation-test", "the-magnitude-where-doubles-lose-the-sign",
        "the-vertex-a-rounded-determinant-deletes",
        "the-convex-hull-and-its-definition",
        "three-answers-on-a-square-with-midpoints", "the-two-furthest-points",
        "do-two-segments-meet", "four-zero-signs-and-two-different-answers",
        "the-sweep-line-and-the-work-it-does-not-save",
        "the-doubled-area-and-what-its-sign-carries",
        "inside-by-parity-and-by-winding", "the-closest-pair-and-the-strip"
    )),
    ("randomised-algorithms", "Randomised Algorithms", (
        "uniform-sampling-and-the-shuffle-that-is-not",
        "the-cost-is-a-distribution", "from-an-expectation-to-a-probability",
        "balls-in-bins-and-the-birthday-bound", "universal-hashing",
        "the-probabilistic-method", "where-the-7m-8-argument-stops",
        "kargers-contraction", "repetition-and-the-probability-it-buys",
        "witnesses-liars-and-one-sided-error", "treaps", "skip-lists",
        "bloom-filters", "the-count-min-sketch"
    )),
    ("intractability-and-approximation", "Intractability and Approximation", (
        "decision-search-and-the-certificate", "a-reduction-is-a-construction",
        "what-the-solution-map-preserves", "one-structure-three-problems",
        "numbers-as-gadgets", "circuits-tours-and-the-chain",
        "a-bound-the-search-can-see", "parameterising-the-budget",
        "twice-a-matching", "the-hypothesis-doing-the-work",
        "charging-every-element", "accuracy-by-the-epsilon",
        "what-a-measurement-settles"
    )),
)

ALGO_PATH_PAGE_MARKERS = (
    canonical_marker(ALGO_PATH_PAGE_PATH),
    ALGO_COURSES[0][1],
    ALGO_COURSES[-1][1],
    'href="../../%s/"' % ALGO_COURSES[-1][0],
)

ALGO_COURSE_HOMES = tuple(
    (
        "algo-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, ALGO_MATERIAL_MARKER, title),
    )
    for number, (slug, title, _lessons) in enumerate(ALGO_COURSES, start=1)
)

ALGO_COURSE_LESSONS = tuple(
    (
        "algo-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), ALGO_MATERIAL_MARKER, title),
    )
    for number, (slug, title, lessons) in enumerate(ALGO_COURSES, start=1)
    for lesson in lessons
)

# The Operations Research path. Generated from content/operations_research/
# and kept in the same shape as the four paths above it: one row per course,
# and the check ids built from it so smoke and the invariant suite cannot
# probe different URL sets.
OR_PATH_PAGE_PATH = "/paths/operations-research/"
OR_MATERIAL_MARKER = "optimal for the model you wrote down"
OR_COURSES = (
    ("linear-programming-models", "Linear Programming Models", (
        "decision-variables-objective-and-constraints",
        "product-mix-and-resource-constraints",
        "covering-diet-and-minimisation-models",
        "blending-and-ratio-constraints",
        "multiperiod-planning-and-balance-constraints",
        "reformulations-that-keep-linearity",
        "goal-programming-and-deviation-variables",
        "standard-form-slack-and-surplus", "basic-solutions-and-corners",
        "convexity-and-why-a-local-optimum-is-global"
    )),
    ("the-simplex-method", "The Simplex Method", (
        "adjacent-corners-and-the-simplex-idea", "the-simplex-tableau",
        "the-ratio-test", "reduced-costs-and-the-optimality-test",
        "artificial-variables-and-two-phase-simplex",
        "unbounded-and-alternative-optima-in-the-tableau",
        "degeneracy-cycling-and-blands-rule",
        "the-tableau-as-a-matrix-product",
        "termination-and-the-klee-minty-cube"
    )),
    ("duality-and-sensitivity-analysis", "Duality and Sensitivity Analysis", (
        "the-dual-problem", "weak-duality-and-certificates-of-optimality",
        "strong-duality-from-the-final-tableau", "complementary-slackness",
        "shadow-prices-and-right-hand-side-ranging",
        "objective-coefficient-ranging-and-reduced-costs",
        "pricing-a-new-activity-and-adding-a-constraint",
        "the-dual-simplex-method",
        "parametric-objectives-and-the-pareto-front",
        "zero-sum-games-and-the-minimax-theorem"
    )),
    ("networks-flows-paths-and-assignments", "Networks: Flows, Paths and Assignments", (
        "arcs-capacities-and-conservation", "the-minimum-cost-flow-programme",
        "the-transportation-problem",
        "potentials-and-the-stepping-stone-cycle",
        "total-unimodularity-and-integer-corners", "the-assignment-problem",
        "project-networks-and-the-critical-path",
        "shortest-paths-and-node-potentials", "maximum-flow-and-minimum-cut",
        "bipartite-matching-and-halls-condition"
    )),
    ("integer-programming", "Integer Programming", (
        "when-rounding-fails-the-lp-relaxation",
        "binary-variables-and-logical-constraints",
        "the-knapsack-and-set-covering-models",
        "fixed-charges-facility-location-and-big-m",
        "either-or-constraints-and-disjunctions", "branch-and-bound",
        "incumbents-bounds-and-the-optimality-gap",
        "cutting-planes-and-gomory-cuts", "the-travelling-salesman-problem"
    )),
    ("scheduling", "Scheduling", (
        "one-machine-and-six-objectives",
        "shortest-processing-time-and-the-adjacent-exchange",
        "smiths-rule-and-weighted-completion-time",
        "earliest-due-date-and-maximum-lateness",
        "minimising-the-number-of-late-jobs",
        "two-machines-in-series-and-johnsons-rule",
        "machines-in-parallel-and-the-lpt-bound",
        "the-job-shop-and-disjunctive-orientations",
        "crashing-a-project-and-the-time-cost-curve"
    )),
    ("dynamic-programming-and-sequential-decisions", "Dynamic Programming and Sequential Decisions", (
        "filling-the-table-from-the-end", "the-state-is-what-is-left",
        "wagner-whitin-and-the-order-intervals",
        "silver-meal-and-least-unit-cost", "the-stochastic-recursion",
        "folding-a-decision-tree-back", "thresholds-and-when-to-stop-looking",
        "the-secretary-problem-exactly", "value-iteration-and-the-fixed-point"
    )),
    ("inventory-models", "Inventory Models", (
        "the-economic-order-quantity", "the-order-quantity-as-a-discriminant",
        "all-units-price-breaks", "production-runs-and-planned-backorders",
        "the-newsvendor-and-the-critical-ratio",
        "reorder-points-and-two-service-levels",
        "periodic-review-and-the-base-stock-level"
    )),
    ("markov-chains-decisions-and-queues", "Markov Chains, Decisions and Queues", (
        "transition-matrices-and-the-support-digraph",
        "communicating-classes-recurrence-and-period",
        "the-steady-state-as-a-linear-system",
        "absorbing-states-and-the-fundamental-matrix",
        "markov-decision-processes-and-policy-iteration",
        "the-cut-equation-and-every-queue-from-it",
        "the-mm1-chain-and-the-cost-of-truncation",
        "more-servers-and-erlang-c-read-off-pi",
        "finite-buffers-blocking-and-the-admitted-rate",
        "the-poisson-limit-and-where-exactness-stops"
    )),
    ("simulation-and-variance-reduction", "Simulation and Variance Reduction", (
        "random-numbers-and-inverse-transform-sampling",
        "monte-carlo-and-the-standard-error", "how-sure-chebyshevs-bound",
        "discrete-event-simulation-of-a-queue",
        "warm-up-and-the-initial-transient", "common-random-numbers",
        "antithetic-variates", "control-variates",
        "importance-sampling-for-rare-events"
    )),
)

OR_PATH_PAGE_MARKERS = (
    canonical_marker(OR_PATH_PAGE_PATH),
    OR_COURSES[0][1],
    OR_COURSES[-1][1],
    'href="../../%s/"' % OR_COURSES[-1][0],
)

OR_COURSE_HOMES = tuple(
    (
        "or-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, OR_MATERIAL_MARKER, title),
    )
    for number, (slug, title, _lessons) in enumerate(OR_COURSES, start=1)
)

OR_COURSE_LESSONS = tuple(
    (
        "or-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), OR_MATERIAL_MARKER, title),
    )
    for number, (slug, title, lessons) in enumerate(OR_COURSES, start=1)
    for lesson in lessons
)

# The Philosophy path. Generated from content/philosophy/ and kept in the
# same shape as the paths above it: one row per course, and the check ids built
# from it so smoke and the invariant suite cannot probe different URL sets.
PHIL_PATH_PAGE_PATH = "/paths/philosophy/"
PHIL_MATERIAL_MARKER = "only as good as the premises"
PHIL_COURSES = (
    ("arguments-and-validity", "Arguments and Validity", (
        "premises-conclusions-and-standard-form",
        "validity-and-soundness",
        "truth-values-and-the-connectives",
        "the-conditional",
        "validity-by-truth-table",
        "equivalence-de-morgan-and-contraposition",
        "consistency-and-belief-sets",
        "categorical-statements-and-immediate-inference",
        "the-square-of-opposition-and-existential-import",
        "syllogisms-tested-by-venn-regions",
        "quantifiers-and-their-order",
        "fallacies-and-the-counterexample-method",
    )),
    ("knowledge-and-evidence", "Knowledge and Evidence", (
        "belief-truth-and-justification",
        "gettier-cases-and-the-fourth-condition",
        "reliabilism-and-the-clairvoyant",
        "skepticism-and-the-closure-argument",
        "the-regress-of-justification",
        "credence-and-the-dutch-book",
        "conditional-credence-and-base-rates",
        "updating-on-evidence",
        "testimony-and-independent-witnesses",
        "reference-classes-and-statistical-evidence",
        "the-lottery-paradox",
        "the-preface-paradox",
    )),
    ("science-induction-and-causation", "Science, Induction and Causation", (
        "enumerative-induction-and-humes-problem",
        "grue-and-the-new-riddle",
        "confirmation-and-the-weight-of-evidence",
        "falsification-and-what-a-theory-forbids",
        "the-raven-paradox",
        "the-duhem-quine-problem",
        "mills-methods-and-the-common-factor",
        "correlation-confounding-and-simpsons-paradox",
        "counterfactual-causation-and-the-but-for-test",
        "preemption-and-overdetermination",
    )),
    ("decision-and-rationality", "Decision and Rationality", (
        "preference-transitivity-and-the-money-pump",
        "the-decision-matrix-and-dominance",
        "maximin-maximax-and-minimax-regret",
        "expected-value-and-expected-utility",
        "risk-aversion-and-the-value-of-information",
        "the-allais-paradox-and-the-sure-thing-principle",
        "ambiguity-and-the-ellsberg-urn",
        "pascals-wager",
        "newcombs-problem",
        "the-st-petersburg-game",
    )),
    ("games-and-the-social-contract", "Games and the Social Contract", (
        "strategic-form-and-best-responses",
        "the-prisoners-dilemma",
        "nash-equilibrium-in-pure-and-mixed-strategies",
        "coordination-conventions-and-the-stag-hunt",
        "repeated-games-and-reciprocity",
        "the-shadow-of-the-future",
        "humes-farmers-and-convention",
        "hobbes-and-the-state-of-nature",
        "the-tragedy-of-the-commons",
        "public-goods-and-free-riding",
        "the-evolution-of-cooperation",
    )),
    ("ethics-and-welfare", "Ethics and the Arithmetic of Welfare", (
        "is-and-ought",
        "defining-good-and-the-open-question",
        "utilitarianism-and-the-sum-of-welfare",
        "total-average-and-the-repugnant-conclusion",
        "priority-equality-and-levelling-down",
        "the-trolley-problem-as-a-decision-matrix",
        "kant-and-the-universalisability-test",
        "double-effect-means-and-side-effects",
        "doing-allowing-and-omissions-as-causes",
        "moral-dilemmas-and-deontic-consistency",
        "virtue-ethics-and-the-function-argument",
        "slippery-slopes-and-small-differences",
    )),
    ("justice-and-collective-choice", "Justice and Collective Choice", (
        "the-original-position-and-maximin",
        "the-difference-principle-and-leximin",
        "entitlement-patterns-and-the-gini-coefficient",
        "fairness-statistics-and-disparate-rates",
        "majority-rule-and-the-condorcet-paradox",
        "plurality-runoff-and-borda",
        "independence-and-arrows-theorem",
        "strategic-voting-and-manipulation",
        "the-discursive-dilemma",
        "the-condorcet-jury-theorem",
    )),
    ("identity-modality-and-freedom", "Identity, Modality and Freedom", (
        "necessity-possibility-and-possible-worlds",
        "frames-axioms-and-what-necessity-obeys",
        "modal-fallacies-and-the-sea-battle",
        "the-ontological-argument-in-s5",
        "leibnizs-law-and-the-masked-man",
        "the-ship-of-theseus",
        "personal-identity-and-psychological-continuity",
        "fission-and-what-matters",
        "free-will-determinism-and-compatibility",
        "the-consequence-argument",
        "frankfurt-cases-and-the-ability-to-do-otherwise",
        "the-problem-of-evil-as-an-inconsistent-set",
    )),
    ("mind-language-and-meaning", "Mind, Language and Meaning", (
        "dualism-and-the-conceivability-argument",
        "behaviourism-and-the-turing-test",
        "functionalism-and-multiple-realisability",
        "the-chinese-room-and-the-lookup-table",
        "the-knowledge-argument",
        "compositional-truth-conditions",
        "names-reference-and-identity-statements",
        "definite-descriptions-and-the-king-of-france",
        "scope-ambiguity-and-negation",
        "vagueness-and-the-sorites",
    )),
    ("paradoxes-and-their-exits", "Paradoxes and Their Exits", (
        "the-barber-and-the-anatomy-of-a-paradox",
        "the-liar",
        "zenos-dichotomy",
        "achilles-and-the-tortoise",
        "thomsons-lamp-and-supertasks",
        "the-two-envelopes",
        "sleeping-beauty",
        "monty-hall",
        "moores-paradox-and-what-cannot-be-believed",
    )),
)

PHIL_PATH_PAGE_MARKERS = (
    canonical_marker(PHIL_PATH_PAGE_PATH),
    PHIL_COURSES[0][1],
    PHIL_COURSES[-1][1],
    'href="../../%s/"' % PHIL_COURSES[-1][0],
)

PHIL_COURSE_HOMES = tuple(
    (
        "phil-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, PHIL_MATERIAL_MARKER, title),
    )
    for number, (slug, title, _lessons) in enumerate(PHIL_COURSES, start=1)
)

PHIL_COURSE_LESSONS = tuple(
    (
        "phil-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), PHIL_MATERIAL_MARKER, title),
    )
    for number, (slug, title, lessons) in enumerate(PHIL_COURSES, start=1)
    for lesson in lessons
)


# English, same shape: one row per course, and the check ids built from it so
# smoke and the invariant suite cannot probe different URL sets.
ENG_PATH_PAGE_PATH = "/paths/english/"
ENG_MATERIAL_MARKER = "run over the words printed on the page"
ENG_COURSES = (
    ("tense-tables", "Tense Tables", (
        "five-forms-and-the-whole-table",
        "scoring-a-rule-on-real-verbs",
        "when-the-last-letter-doubles",
        "how-ed-and-s-are-said",
    )),
    ("irregular-verbs", "Irregular Verbs", (
        "the-verbs-that-break-the-rules",
        "six-patterns-not-one-hundred-and-eighty",
        "how-much-of-english-is-irregular",
    )),
    ("helping-verbs", "Helping Verbs", (
        "the-s-belongs-to-he-she-and-it",
        "after-a-modal-the-verb-is-bare",
        "have-is-two-words",
        "be-is-mostly-a-main-verb",
        "where-not-goes",
        "which-of-the-twelve-boxes-get-used",
    )),
    ("nouns-and-articles", "Nouns and Articles", (
        "one-noun-two-nouns",
        "nouns-with-no-plural",
        "a-or-an-by-sound-not-by-letter",
        "the-before-the-only-one",
    )),
    ("word-order", "Word Order", (
        "who-does-what-to-whom",
        "where-the-adverb-goes",
        "asking-a-question",
        "how-people-really-ask",
    )),
    ("small-words-and-comparisons", "Small Words and Comparisons", (
        "in-on-at-for-time",
        "bigger-or-more-big",
        "happily-simply-truly",
        "give-it-up-not-give-up-it",
    )),
    ("spelling-to-sound", "Spelling to Sound", (
        "c-and-g-before-e-i-and-y",
        "the-silent-e-and-the-vowels-name",
        "i-before-e-and-its-failure-rate",
        "letters-you-do-not-say",
        "tion-sion-and-ture",
    )),
    ("word-stress", "Word Stress", (
        "nouns-at-the-front-verbs-at-the-back",
        "endings-that-pull-the-stress",
        "endings-that-leave-it-alone",
        "the-flat-vowel",
    )),
    ("listening", "Listening", (
        "why-it-sounds-too-fast",
        "where-a-word-begins",
        "where-the-small-words-went",
        "why-words-run-together",
    )),
    ("vocabulary-and-reading", "Vocabulary and Reading", (
        "how-much-of-a-page-you-know",
        "ten-words-are-a-quarter-of-the-page",
        "word-or-word-family",
    )),
)

ENG_PATH_PAGE_MARKERS = (
    canonical_marker(ENG_PATH_PAGE_PATH),
    ENG_COURSES[0][1],
    ENG_COURSES[-1][1],
    'href="../../%s/"' % ENG_COURSES[-1][0],
)

ENG_COURSE_HOMES = tuple(
    (
        "eng-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, ENG_MATERIAL_MARKER, title),
    )
    for number, (slug, title, _lessons) in enumerate(ENG_COURSES, start=1)
)

ENG_COURSE_LESSONS = tuple(
    (
        "eng-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), ENG_MATERIAL_MARKER, title),
    )
    for number, (slug, title, lessons) in enumerate(ENG_COURSES, start=1)
    for lesson in lessons
)

# Differential Equations, same shape. One course title carries an apostrophe,
# which the renderer writes as &#x27;, so the markers carry the title as the
# page escapes it rather than as it is spelt here.
DE_PATH_PAGE_PATH = "/paths/differential-equations/"
DE_MATERIAL_MARKER = "exact arithmetic applied to an approximate method"
DE_COURSES = (
    ("rates-of-change-and-the-derivative", "Rates of Change and the Derivative", (
        "average-rate-of-change",
        "the-quotient-as-a-polynomial-in-h",
        "what-the-quotients-approach",
        "the-derivative-at-a-point",
        "the-derivative-of-one-over-t",
        "the-derivative-as-a-function",
        "where-the-rate-is-zero",
        "the-product-rule",
        "the-chain-rule",
        "the-second-derivative",
        "the-exponential-and-its-rate",
    )),
    ("accumulation-and-the-integral", "Accumulation and the Integral", (
        "total-change-from-a-rate",
        "left-and-right-sums",
        "refining-the-partition",
        "trapezoid-and-midpoint-rules",
        "the-antiderivative-and-the-fundamental-theorem",
        "the-constant-of-integration",
        "the-integral-sign-and-its-rules",
        "the-integral-of-one-over-t",
    )),
    ("differential-equations-and-eulers-method", "Differential Equations and Euler's Method", (
        "what-a-differential-equation-is",
        "checking-a-proposed-solution",
        "initial-value-problems",
        "slope-fields",
        "reading-a-slope-field",
        "eulers-method",
        "eulers-error-and-the-step-size",
        "the-improved-euler-method",
        "runge-kutta-four-slopes-per-step",
        "blow-up-and-the-interval-of-existence",
    )),
    ("separable-equations-growth-and-decay", "Separable Equations, Growth and Decay", (
        "separable-equations",
        "why-separation-works",
        "implicit-and-explicit-solutions",
        "exponential-growth",
        "doubling-time-and-half-life",
        "radioactive-decay-and-dating",
        "newtons-law-of-cooling",
        "mixing-problems",
        "logistic-growth",
        "harvesting-and-the-threshold",
    )),
    ("equilibria-stability-and-phase-lines", "Equilibria, Stability and Phase Lines", (
        "autonomous-equations",
        "the-phase-line",
        "stable-unstable-and-semistable",
        "linearisation-and-the-sign-of-f-prime",
        "long-run-behaviour-without-solving",
        "one-parameter-families",
        "bifurcation-diagrams",
        "sketching-solutions-from-the-phase-line",
    )),
    ("first-order-linear-equations", "First-Order Linear Equations", (
        "the-standard-form",
        "constant-coefficients-and-the-steady-state",
        "the-integrating-factor",
        "homogeneous-plus-particular",
        "polynomial-forcing",
        "exponential-and-sinusoidal-forcing",
        "circuits-tanks-and-loans",
        "stiffness-when-the-step-is-too-big",
    )),
    ("second-order-linear-equations", "Second-Order Linear Equations", (
        "sine-cosine-and-their-rates",
        "the-second-order-equation",
        "the-characteristic-equation",
        "real-distinct-roots",
        "repeated-roots",
        "complex-roots-and-oscillation",
        "fitting-the-initial-conditions",
        "superposition-and-the-wronskian",
        "from-second-order-to-a-system",
        "euler-on-an-oscillator",
    )),
    ("oscillators-damping-and-resonance", "Oscillators, Damping and Resonance", (
        "the-mass-spring-model",
        "amplitude-phase-and-period",
        "energy-and-the-phase-ellipse",
        "overdamped-critical-and-underdamped",
        "underdamped-motion-and-the-envelope",
        "critical-damping-and-design",
        "forced-oscillation",
        "resonance-and-beats",
        "damped-forcing-and-the-amplitude-curve",
    )),
    ("systems-and-the-phase-plane", "Systems and the Phase Plane", (
        "systems-of-two-equations",
        "straight-line-solutions-and-eigenvectors",
        "the-general-solution-of-a-linear-system",
        "saddles-nodes-spirals-and-centres",
        "stability-of-the-origin",
        "nonlinear-systems-and-equilibria",
        "linearisation-and-the-jacobian",
        "predator-and-prey",
        "competing-species",
        "an-epidemic-model",
    )),
    ("laplace-transforms", "Laplace Transforms", (
        "the-laplace-transform",
        "linearity-and-the-table",
        "the-transform-of-a-derivative",
        "solving-an-initial-value-problem",
        "partial-fractions-exactly",
        "the-transfer-function-and-its-poles",
        "the-unit-step-and-switched-forcing",
        "three-methods-one-equation",
    )),
)

DE_PATH_PAGE_MARKERS = (
    canonical_marker(DE_PATH_PAGE_PATH),
    html.escape(DE_COURSES[0][1]),
    html.escape(DE_COURSES[-1][1]),
    'href="../../%s/"' % DE_COURSES[-1][0],
)

DE_COURSE_HOMES = tuple(
    (
        "de-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, DE_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(DE_COURSES, start=1)
)

DE_COURSE_LESSONS = tuple(
    (
        "de-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), DE_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(DE_COURSES, start=1)
    for lesson in lessons
)

# Capital, same shape. One course title carries an apostrophe (Merchant's
# Capital and Interest), which the renderer writes as &#x27;, so the markers
# carry the title as the page escapes it rather than as it is spelt here.
CAP_PATH_PAGE_PATH = "/paths/capital/"
CAP_MATERIAL_MARKER = "only as good as the definitions"
CAP_COURSES = (
    ("capital-commodities-and-money", "Commodities and Money", (
        "the-two-factors-of-a-commodity",
        "the-twofold-character-of-labour",
        "the-form-of-value",
        "the-fetishism-of-commodities",
        "exchange",
        "money-as-measure-and-means-of-circulation",
        "hoards-and-means-of-payment",
        "world-money",
    )),
    ("capital-money-into-surplus-value", "From Money to Surplus Value", (
        "the-general-formula-for-capital",
        "contradictions-in-the-general-formula",
        "buying-and-selling-labour-power",
        "the-labour-process-and-surplus-value",
        "constant-capital-and-variable-capital",
        "the-rate-of-surplus-value",
        "seniors-last-hour",
        "the-working-day-and-surplus-labour",
        "the-struggle-for-a-normal-working-day",
        "rate-and-mass-of-surplus-value",
    )),
    ("capital-relative-surplus-value", "Relative Surplus Value", (
        "the-concept-of-relative-surplus-value",
        "co-operation",
        "division-of-labour-and-manufacture",
        "machinery-and-the-value-it-transfers",
        "machinery-and-the-worker",
        "machinery-and-the-displaced-worker",
        "absolute-and-relative-surplus-value",
        "price-of-labour-power-and-surplus-value",
        "formulae-for-the-rate-of-surplus-value",
    )),
    ("capital-wages-and-accumulation", "Wages and Accumulation", (
        "value-of-labour-power-into-wages",
        "time-wages",
        "piece-wages",
        "national-differences-of-wages",
        "simple-reproduction",
        "surplus-value-into-capital",
        "accumulation-with-constant-composition",
        "the-reserve-army",
        "the-general-law-of-accumulation",
    )),
    ("capital-primitive-accumulation", "So-Called Primitive Accumulation", (
        "the-secret-of-primitive-accumulation",
        "expropriation-from-the-land",
        "bloody-legislation",
        "the-capitalist-farmer",
        "the-home-market",
        "the-industrial-capitalist",
        "the-historical-tendency",
        "the-modern-theory-of-colonisation",
    )),
    ("capital-circuits-of-capital", "The Circuits of Capital", (
        "the-circuit-of-money-capital",
        "the-circuit-of-productive-capital",
        "the-circuit-of-commodity-capital",
        "the-three-formulas-of-the-circuit",
        "the-time-of-circulation",
        "the-costs-of-circulation",
    )),
    ("capital-turnover-of-capital", "The Turnover of Capital", (
        "turnover-time-and-number-of-turnovers",
        "fixed-and-circulating-capital",
        "aggregate-turnover",
        "physiocrats-and-adam-smith",
        "ricardo-on-fixed-and-circulating-capital",
        "the-working-period",
        "the-time-of-production",
        "the-time-of-circulation-in-turnover",
        "turnover-time-and-capital-advanced",
        "the-turnover-of-variable-capital",
        "the-circulation-of-surplus-value",
    )),
    ("capital-social-reproduction", "Reproduction of the Social Capital", (
        "the-object-of-the-inquiry",
        "former-presentations",
        "simple-reproduction-the-three-exchanges",
        "simple-reproduction-fixed-capital-and-money",
        "accumulation-and-money",
        "extended-reproduction",
    )),
    ("capital-cost-price-and-profit", "Cost Price and the Rate of Profit", (
        "cost-price-and-profit",
        "the-rate-of-profit",
        "rate-of-profit-and-rate-of-surplus-value",
        "turnover-and-the-rate-of-profit",
        "economy-in-constant-capital",
        "price-fluctuations-of-raw-materials",
        "supplementary-remarks-on-profit",
    )),
    ("capital-prices-of-production", "Average Profit and Its Fall", (
        "different-compositions-different-rates",
        "the-general-rate-of-profit",
        "market-value-and-surplus-profit",
        "wages-and-prices-of-production",
        "supplementary-remarks-on-prices",
        "the-law-as-such",
        "counteracting-influences",
        "internal-contradictions-of-the-law",
    )),
    ("capital-merchants-and-interest", "Merchant's Capital and Interest", (
        "commercial-capital",
        "commercial-profit",
        "the-turnover-of-merchants-capital",
        "money-dealing-capital",
        "history-of-merchants-capital",
        "interest-bearing-capital",
        "the-rate-of-interest",
        "interest-and-profit-of-enterprise",
        "interest-bearing-capital-as-a-thing",
    )),
    ("capital-credit-and-fictitious-capital", "Credit and Fictitious Capital", (
        "credit-and-fictitious-capital",
        "accumulation-of-money-capital",
        "the-role-of-credit",
        "medium-of-circulation-and-capital",
        "component-parts-of-bank-capital",
        "money-capital-and-real-capital-i",
        "money-capital-and-real-capital-ii",
        "money-capital-and-real-capital-iii",
        "the-medium-of-circulation-in-the-credit-system",
        "the-currency-principle-and-the-bank-act",
        "precious-metal-and-the-rate-of-exchange",
        "pre-capitalist-relationships",
    )),
    ("capital-ground-rent", "Ground Rent", (
        "introductory-remarks-on-rent",
        "differential-rent-general",
        "differential-rent-i",
        "differential-rent-ii",
        "dr-ii-constant-price",
        "dr-ii-falling-price",
        "dr-ii-rising-price",
        "rent-on-the-worst-soil",
        "absolute-ground-rent",
        "building-rent-mining-rent-land-price",
        "genesis-of-capitalist-ground-rent",
    )),
    ("capital-revenues-and-their-sources", "Revenues and Their Sources", (
        "the-trinity-formula",
        "analysis-of-the-process-of-production",
        "illusions-created-by-competition",
        "distribution-and-production-relations",
        "classes",
    )),
)

CAP_PATH_PAGE_MARKERS = (
    canonical_marker(CAP_PATH_PAGE_PATH),
    html.escape(CAP_COURSES[0][1]),
    html.escape(CAP_COURSES[-1][1]),
    'href="../../%s/"' % CAP_COURSES[-1][0],
)

CAP_COURSE_HOMES = tuple(
    (
        "cap-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, CAP_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(CAP_COURSES, start=1)
)

CAP_COURSE_LESSONS = tuple(
    (
        "cap-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), CAP_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(CAP_COURSES, start=1)
    for lesson in lessons
)

# Phenomenology, same shape.
PHEN_PATH_PAGE_PATH = "/paths/phenomenology/"
PHEN_MATERIAL_MARKER = "what perception gives is not a figure"
PHEN_COURSES = (
    ("perception-what-phenomenology-is", "What Phenomenology Is", (
        "description-not-explanation",
        "the-reduction-and-its-limit",
        "essences-and-existence",
        "intentionality-and-rationality",
    )),
    ("perception-classical-prejudices", "Classical Prejudices", (
        "the-idea-of-pure-sensation",
        "the-constancy-hypothesis",
        "association-and-the-projection-of-memories",
        "attention-and-judgment",
        "the-phenomenal-field",
    )),
    ("perception-the-lived-body", "The Lived Body", (
        "experience-and-objective-thought",
        "the-phantom-limb",
        "the-habitual-body",
        "the-permanence-of-ones-own-body",
        "the-body-schema",
        "schneider-concrete-and-abstract-movement",
        "the-intentional-arc",
        "habit-and-the-blind-mans-cane",
    )),
    ("perception-the-expressive-body", "The Expressive Body", (
        "the-body-as-a-work-of-art",
        "the-body-as-a-sexed-being",
        "speech-as-gesture",
        "the-spoken-word-and-thought",
    )),
    ("perception-sensing-and-space", "Sensing and Space", (
        "the-body-and-perception",
        "the-motor-physiognomy-of-colours",
        "the-anonymous-subject-of-sensing",
        "the-unity-of-the-senses",
        "up-and-down",
        "depth",
        "movement",
        "lived-space",
    )),
    ("perception-things-world-and-others", "Things, the World and Others", (
        "size-and-shape-constancy",
        "colour-and-lighting",
        "the-thing-and-the-real",
        "the-natural-world",
        "hallucination",
        "the-cultural-world-and-others",
        "the-truth-of-solipsism",
    )),
    ("perception-cogito-time-and-freedom", "The Cogito, Time and Freedom", (
        "the-cogito-and-the-certainty-of-seeing",
        "the-triangle",
        "the-tacit-cogito",
        "time-is-not-in-things",
        "the-field-of-presence",
        "time-as-subject",
        "the-rock-and-the-project",
        "freedom-in-situation",
    )),
)

PHEN_PATH_PAGE_MARKERS = (
    canonical_marker(PHEN_PATH_PAGE_PATH),
    html.escape(PHEN_COURSES[0][1]),
    html.escape(PHEN_COURSES[-1][1]),
    'href="../../%s/"' % PHEN_COURSES[-1][0],
)

PHEN_COURSE_HOMES = tuple(
    (
        "phen-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, PHEN_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(PHEN_COURSES, start=1)
)

PHEN_COURSE_LESSONS = tuple(
    (
        "phen-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), PHEN_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(PHEN_COURSES, start=1)
    for lesson in lessons
)

# Reading Faster, same shape.
READ_PATH_PAGE_PATH = "/paths/reading-faster/"
READ_MATERIAL_MARKER = "one measurement, not your reading speed"
READ_COURSES = (
    ("reading-measure-your-reading", "Measure Your Reading", (
        "words-per-minute",
        "comprehension-and-effective-rate",
        "one-reading-is-one-measurement",
        "typical-rates-and-reading-gears",
        "keeping-a-practice-log",
    )),
    ("reading-guided-practice", "Guided Practice", (
        "reading-with-a-pacer",
        "choosing-a-target-pace",
        "the-daily-drill",
        "sprints-above-comfort",
        "repeated-reading-and-transfer",
    )),
    ("reading-how-the-eyes-read", "How the Eyes Read", (
        "fixations-and-saccades",
        "the-perceptual-span",
        "looking-back",
        "fewer-needless-regressions",
        "the-speed-ceiling",
        "training-the-periphery",
    )),
    ("reading-inner-voice-and-flashing-words", "The Inner Voice and Flashing Words", (
        "the-inner-voice",
        "silencing-the-inner-voice",
        "one-word-at-a-time",
        "reading-in-phrases",
        "rsvp-without-looking-back",
        "testing-a-speed-claim",
    )),
    ("reading-skim-scan-and-preview", "Skimming, Scanning and Previewing", (
        "scanning-for-a-target",
        "skimming-for-gist",
        "what-skimming-costs",
        "previewing-before-reading",
        "inspectional-reading",
        "triaging-a-reading-list",
        "shifting-gears",
    )),
    ("reading-words-knowledge-and-difficulty", "Words, Knowledge and Difficulty", (
        "your-rate-on-hard-text",
        "measuring-difficulty",
        "unknown-words-and-coverage",
        "what-you-already-know",
        "how-much-you-read",
    )),
    ("reading-remembering-what-you-read", "Remembering What You Read", (
        "free-recall",
        "retrieval-beats-rereading",
        "spacing-your-reviews",
        "notes-in-your-own-words",
    )),
    ("reading-your-training-plan", "Your Training Plan", (
        "a-practice-week",
        "reading-your-curve",
        "plateaus-and-transfer",
        "the-full-battery",
    )),
)

READ_PATH_PAGE_MARKERS = (
    canonical_marker(READ_PATH_PAGE_PATH),
    html.escape(READ_COURSES[0][1]),
    html.escape(READ_COURSES[-1][1]),
    'href="../../%s/"' % READ_COURSES[-1][0],
)

READ_COURSE_HOMES = tuple(
    (
        "read-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, READ_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(READ_COURSES, start=1)
)

READ_COURSE_LESSONS = tuple(
    (
        "read-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), READ_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(READ_COURSES, start=1)
    for lesson in lessons
)

# Code Complete, same shape.
CC_PATH_PAGE_PATH = "/paths/code-complete/"
CC_MATERIAL_MARKER = "a reason to look at it, not a verdict"
CC_COURSES = (
    ("code-complete-laying-the-foundation", "Laying the Foundation", (
        "construction-and-its-metaphors",
        "upstream-prerequisites",
        "key-construction-decisions",
    )),
    ("code-complete-high-quality-code", "Creating High-Quality Code", (
        "design-challenges-and-complexity",
        "design-heuristics-and-information-hiding",
        "abstract-data-types-and-interfaces",
        "inheritance-containment-and-members",
        "reasons-to-create-a-routine",
        "routine-length-and-parameters",
        "assertions-and-error-handling",
        "exceptions-and-barricades",
        "the-pseudocode-programming-process",
    )),
    ("code-complete-variables", "Variables", (
        "declaring-and-initializing-variables",
        "scope-span-and-live-time",
        "the-power-of-variable-names",
        "integers-and-floating-point",
        "named-constants-and-other-types",
        "structures-pointers-and-global-data",
    )),
    ("code-complete-statements", "Statements", (
        "organizing-straight-line-code",
        "using-conditionals",
        "controlling-loops",
        "unusual-control-structures",
        "table-driven-methods",
        "boolean-expressions",
        "nesting-and-complexity",
    )),
    ("code-complete-code-improvements", "Code Improvements", (
        "the-software-quality-landscape",
        "collaborative-construction",
        "structured-basis-testing",
        "boundaries-and-bad-data",
        "debugging-as-science",
        "refactoring-safely",
        "code-tuning-strategies",
        "code-tuning-techniques",
    )),
    ("code-complete-system-considerations", "System Considerations", (
        "how-program-size-affects-construction",
        "managing-construction",
        "integration-order",
        "programming-tools",
    )),
    ("code-complete-software-craftsmanship", "Software Craftsmanship", (
        "layout-and-style",
        "self-documenting-code",
        "personal-character",
        "themes-of-craftsmanship",
    )),
)

CC_PATH_PAGE_MARKERS = (
    canonical_marker(CC_PATH_PAGE_PATH),
    html.escape(CC_COURSES[0][1]),
    html.escape(CC_COURSES[-1][1]),
    'href="../../%s/"' % CC_COURSES[-1][0],
)

CC_COURSE_HOMES = tuple(
    (
        "cc-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, CC_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(CC_COURSES, start=1)
)

CC_COURSE_LESSONS = tuple(
    (
        "cc-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), CC_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(CC_COURSES, start=1)
    for lesson in lessons
)

# Enterprise Application Patterns, same shape.
EAA_PATH_PAGE_PATH = "/paths/enterprise-patterns/"
EAA_MATERIAL_MARKER = "not a measurement of your system"
EAA_COURSES = (
    ("enterprise-patterns-layers-and-performance", "Layers and Performance", (
        "enterprise-applications",
        "performance-terms",
        "capacity-and-scalability",
        "layering",
        "layer-supertype-and-separated-interface",
    )),
    ("enterprise-patterns-domain-logic", "Organizing Domain Logic", (
        "transaction-script",
        "domain-model",
        "table-module-and-making-a-choice",
        "service-layer",
        "value-object",
        "money",
        "special-case",
    )),
    ("enterprise-patterns-data-source", "Talking to the Database", (
        "gateways",
        "row-data-gateway-and-finders",
        "active-record",
        "data-mapper",
        "building-the-mapping",
        "database-connections",
    )),
    ("enterprise-patterns-objects-and-tables", "Objects and Tables", (
        "unit-of-work",
        "identity-map",
        "lazy-load",
        "identity-field-and-foreign-keys",
        "embedded-value-and-serialized-lob",
        "single-table-inheritance",
        "class-and-concrete-table-inheritance",
        "metadata-query-object-repository",
    )),
    ("enterprise-patterns-web-presentation", "Web Presentation", (
        "model-view-controller",
        "page-controller",
        "front-controller",
        "template-and-transform-view",
        "two-step-view",
        "application-controller",
    )),
    ("enterprise-patterns-concurrency-and-session-state", "Concurrency and Session State", (
        "concurrency-problems",
        "optimistic-and-pessimistic-control",
        "transactions-and-isolation",
        "optimistic-offline-lock",
        "pessimistic-and-coarse-grained-locks",
        "the-value-of-statelessness",
        "session-state",
    )),
    ("enterprise-patterns-distribution", "Distribution and Putting It Together", (
        "distribution-strategies",
        "remote-facade",
        "data-transfer-object",
        "putting-it-all-together",
        "plugin-and-service-stub",
    )),
)

EAA_PATH_PAGE_MARKERS = (
    canonical_marker(EAA_PATH_PAGE_PATH),
    html.escape(EAA_COURSES[0][1]),
    html.escape(EAA_COURSES[-1][1]),
    'href="../../%s/"' % EAA_COURSES[-1][0],
)

EAA_COURSE_HOMES = tuple(
    (
        "eaa-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, EAA_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(EAA_COURSES, start=1)
)

EAA_COURSE_LESSONS = tuple(
    (
        "eaa-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), EAA_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(EAA_COURSES, start=1)
    for lesson in lessons
)

# Introduction to Algorithms, same shape.
ITA_PATH_PAGE_PATH = "/paths/intro-algorithms/"
ITA_MATERIAL_MARKER = "only its proof establishes that"
ITA_COURSES = (
    ("intro-algorithms-foundations", "Foundations", (
        "algorithms-as-a-technology",
        "insertion-sort-and-loop-invariants",
        "analyzing-insertion-sort",
        "merge-sort-and-divide-and-conquer",
        "asymptotic-notation",
        "the-maximum-subarray-problem-and-strassen",
        "solving-recurrences",
        "the-hiring-problem-and-randomized-algorithms",
    )),
    ("intro-algorithms-sorting", "Sorting and Order Statistics", (
        "heaps",
        "heapsort-and-priority-queues",
        "quicksort",
        "analysis-of-randomized-quicksort",
        "lower-bounds-and-counting-sort",
        "radix-sort-and-bucket-sort",
        "medians-and-order-statistics",
    )),
    ("intro-algorithms-data-structures", "Data Structures", (
        "stacks-queues-and-linked-lists",
        "hash-tables",
        "hash-functions",
        "open-addressing",
        "binary-search-trees",
        "red-black-trees",
        "red-black-insertion-and-deletion",
        "augmenting-data-structures",
    )),
    ("intro-algorithms-design-techniques", "Advanced Design and Analysis Techniques", (
        "rod-cutting",
        "matrix-chain-multiplication",
        "elements-of-dynamic-programming",
        "longest-common-subsequence",
        "optimal-binary-search-trees",
        "activity-selection-and-the-greedy-strategy",
        "huffman-codes",
        "matroids-and-greedy-methods",
        "amortized-analysis",
    )),
    ("intro-algorithms-advanced-structures", "Advanced Data Structures", (
        "b-trees",
        "fibonacci-heaps",
        "decrease-key-and-the-degree-bound",
        "van-emde-boas-trees",
        "disjoint-sets",
    )),
    ("intro-algorithms-graphs", "Graph Algorithms", (
        "breadth-first-search",
        "depth-first-search",
        "topological-sort-and-strong-components",
        "minimum-spanning-trees",
        "bellman-ford-and-dag-shortest-paths",
        "dijkstra-and-difference-constraints",
        "all-pairs-shortest-paths",
        "maximum-flow",
        "maximum-bipartite-matching",
    )),
    ("intro-algorithms-algebraic-topics", "Parallel, Matrix, Linear and Number Algorithms", (
        "multithreaded-algorithms",
        "solving-linear-systems",
        "linear-programming-and-the-simplex-algorithm",
        "duality-and-the-initial-solution",
        "polynomials-and-the-fft",
        "number-theoretic-algorithms",
        "rsa-and-primality-testing",
    )),
    ("intro-algorithms-strings-geometry-hardness", "Strings, Geometry and Hardness", (
        "naive-and-rabin-karp-matching",
        "automata-and-knuth-morris-pratt",
        "line-segment-properties",
        "convex-hull-and-closest-pair",
        "polynomial-time-and-verification",
        "np-completeness-and-reductions",
        "vertex-cover-and-tsp-approximation",
        "set-cover-randomization-and-subset-sum",
    )),
)

ITA_PATH_PAGE_MARKERS = (
    canonical_marker(ITA_PATH_PAGE_PATH),
    html.escape(ITA_COURSES[0][1]),
    html.escape(ITA_COURSES[-1][1]),
    'href="../../%s/"' % ITA_COURSES[-1][0],
)

ITA_COURSE_HOMES = tuple(
    (
        "ita-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, ITA_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(ITA_COURSES, start=1)
)

ITA_COURSE_LESSONS = tuple(
    (
        "ita-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), ITA_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(ITA_COURSES, start=1)
    for lesson in lessons
)

# Domain-Driven Design, same shape.
DDD_PATH_PAGE_PATH = "/paths/domain-driven-design/"
DDD_MATERIAL_MARKER = "one consequence of one modelling choice"
DDD_COURSES = (
    ("ddd-putting-the-model-to-work", "Putting the Domain Model to Work", (
        "crunching-knowledge",
        "knowledge-rich-design-and-deep-models",
        "ubiquitous-language",
        "documents-and-explanatory-models",
        "model-driven-design-and-hands-on-modelers",
    )),
    ("ddd-building-blocks", "The Building Blocks of a Model-Driven Design", (
        "layered-architecture",
        "the-smart-ui-anti-pattern",
        "associations",
        "entities",
        "value-objects",
        "services",
        "modules-and-modeling-paradigms",
    )),
    ("ddd-life-cycle", "The Life Cycle of a Domain Object", (
        "aggregates",
        "aggregate-invariants-and-locking",
        "factories",
        "repositories",
        "an-extended-example",
        "refactoring-the-example-and-modules",
    )),
    ("ddd-implicit-concepts", "Breakthroughs and Implicit Concepts", (
        "breakthrough",
        "digging-out-concepts",
        "constraints-and-processes",
        "specification",
        "applying-specification",
    )),
    ("ddd-supple-design", "Supple Design", (
        "intention-revealing-interfaces",
        "side-effect-free-functions",
        "assertions",
        "conceptual-contours",
        "standalone-classes-and-closure",
        "declarative-design",
        "angles-of-attack",
    )),
    ("ddd-patterns-and-refactoring", "Analysis Patterns, Design Patterns and Refactoring", (
        "analysis-patterns",
        "posting-rules",
        "strategy-and-composite",
        "refactoring-toward-deeper-insight",
    )),
    ("ddd-model-integrity", "Maintaining Model Integrity", (
        "bounded-context",
        "continuous-integration",
        "context-map",
        "shared-kernel-and-customer-supplier",
        "conformist-and-anticorruption-layer",
        "separate-ways-open-host-and-published-language",
        "unifying-an-elephant",
        "transformations",
    )),
    ("ddd-distillation", "Distillation", (
        "core-domain",
        "generic-subdomains",
        "domain-vision-statement-and-highlighted-core",
        "cohesive-mechanisms",
        "segregated-and-abstract-core",
    )),
    ("ddd-large-scale-structure", "Large-Scale Structure and Strategy", (
        "evolving-order-and-system-metaphor",
        "responsibility-layers",
        "knowledge-level",
        "pluggable-component-framework",
        "bringing-the-strategy-together",
        "who-sets-the-strategy",
    )),
)

DDD_PATH_PAGE_MARKERS = (
    canonical_marker(DDD_PATH_PAGE_PATH),
    html.escape(DDD_COURSES[0][1]),
    html.escape(DDD_COURSES[-1][1]),
    'href="../../%s/"' % DDD_COURSES[-1][0],
)

DDD_COURSE_HOMES = tuple(
    (
        "ddd-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, DDD_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(DDD_COURSES, start=1)
)

DDD_COURSE_LESSONS = tuple(
    (
        "ddd-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), DDD_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(DDD_COURSES, start=1)
    for lesson in lessons
)

# Design Patterns, same shape.
GOF_PATH_PAGE_PATH = "/paths/design-patterns/"
GOF_MATERIAL_MARKER = "one consequence of applying a pattern or not"
GOF_COURSES = (
    ("gof-introduction", "What Design Patterns Are", (
        "what-is-a-design-pattern",
        "describing-and-organizing-the-catalog",
        "objects-interfaces-and-implementations",
        "inheritance-versus-composition",
        "designing-for-change",
        "selecting-and-using-a-pattern",
    )),
    ("gof-document-editor", "A Case Study: Designing a Document Editor", (
        "document-structure",
        "formatting",
        "embellishing-the-interface",
        "look-and-feel",
        "window-systems",
        "user-operations",
        "spelling-and-hyphenation",
    )),
    ("gof-creational", "Creational Patterns", (
        "abstract-factory",
        "builder",
        "factory-method",
        "prototype",
        "singleton",
        "creational-discussion",
    )),
    ("gof-structural", "Structural Patterns", (
        "adapter",
        "bridge",
        "composite",
        "decorator",
        "facade",
        "flyweight",
        "proxy",
        "structural-discussion",
    )),
    ("gof-behavioral-requests", "Behavioral Patterns I: Requests, Languages and Traversal", (
        "chain-of-responsibility",
        "command",
        "interpreter",
        "iterator",
        "mediator",
        "memento",
    )),
    ("gof-behavioral-objects", "Behavioral Patterns II: Notification, State and Algorithms, and the Conclusion", (
        "observer",
        "state",
        "strategy",
        "template-method",
        "visitor",
        "behavioral-discussion",
        "conclusion",
    )),
)

GOF_PATH_PAGE_MARKERS = (
    canonical_marker(GOF_PATH_PAGE_PATH),
    html.escape(GOF_COURSES[0][1]),
    html.escape(GOF_COURSES[-1][1]),
    'href="../../%s/"' % GOF_COURSES[-1][0],
)

GOF_COURSE_HOMES = tuple(
    (
        "gof-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, GOF_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(GOF_COURSES, start=1)
)

GOF_COURSE_LESSONS = tuple(
    (
        "gof-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), GOF_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(GOF_COURSES, start=1)
    for lesson in lessons
)

# Accelerate, same shape.
ACC_PATH_PAGE_PATH = "/paths/accelerate/"
ACC_MATERIAL_MARKER = "shows what one measure says about that sample"
ACC_COURSES = (
    ("accelerate-measuring-performance", "Accelerate and Measuring Performance", (
        "capabilities-not-maturity",
        "the-flaws-in-previous-measures",
        "the-four-measures",
        "high-medium-and-low-performers",
        "delivery-and-organizational-performance",
    )),
    ("accelerate-culture", "Measuring and Changing Culture", (
        "modeling-culture",
        "likert-type-questions",
        "what-westrum-culture-predicts",
        "how-do-we-change-culture",
    )),
    ("accelerate-technical-practices", "Technical Practices and Architecture", (
        "what-is-continuous-delivery",
        "the-impact-of-continuous-delivery",
        "version-control-and-test-automation",
        "trunk-based-development",
        "deployability-and-testability",
        "loosely-coupled-architecture-enables-scaling",
        "tools-and-architects",
    )),
    ("accelerate-lean-management", "Security, Lean Management and Product Development", (
        "shifting-left-on-security",
        "lean-management-practices",
        "lightweight-change-management",
        "lean-product-development",
        "team-experimentation-and-product-management",
    )),
    ("accelerate-people", "Sustainable Work, Satisfaction and Leadership", (
        "deployment-pain",
        "burnout",
        "employee-loyalty-and-nps",
        "identity-and-job-satisfaction",
        "diversity-in-tech",
        "transformational-leadership",
        "the-role-of-managers",
    )),
    ("accelerate-the-science", "The Science Behind the Book", (
        "primary-secondary-qualitative-quantitative",
        "descriptive-and-exploratory-analysis",
        "inferential-predictive-analysis",
        "classification-analysis",
        "latent-constructs",
        "several-views-and-rogue-data",
        "latent-constructs-and-system-data",
    )),
    ("accelerate-surveys-and-data", "Surveys, Data and Statistical Methods", (
        "surveys-collect-data-quickly",
        "you-can-trust-survey-data",
        "the-data-for-the-project",
        "tests-for-bias",
        "tests-of-the-measurement-model",
        "tests-for-relationships-and-classification",
    )),
    ("accelerate-transformation", "Transformation", (
        "a-high-performing-management-framework",
        "stand-ups-catchball-and-kata",
        "transforming-leadership-and-team-practices",
        "conclusion",
        "capabilities-and-the-stats",
    )),
)

ACC_PATH_PAGE_MARKERS = (
    canonical_marker(ACC_PATH_PAGE_PATH),
    html.escape(ACC_COURSES[0][1]),
    html.escape(ACC_COURSES[-1][1]),
    'href="../../%s/"' % ACC_COURSES[-1][0],
)

ACC_COURSE_HOMES = tuple(
    (
        "acc-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, ACC_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(ACC_COURSES, start=1)
)

ACC_COURSE_LESSONS = tuple(
    (
        "acc-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), ACC_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(ACC_COURSES, start=1)
    for lesson in lessons
)

# The Wealth of Nations, same shape.
WON_PATH_PAGE_PATH = "/paths/wealth-of-nations/"
WON_MATERIAL_MARKER = "what the reasoning of the chapter implies for those quantities"
WON_COURSES = (
    ("wealth-division-of-labour", "The Division of Labour", (
        "the-annual-labour-of-every-nation",
        "the-pin-factory",
        "the-propensity-to-truck-and-barter",
        "the-extent-of-the-market",
    )),
    ("wealth-money-and-measure", "Money and the Measure of Value", (
        "the-origin-and-use-of-money",
        "labour-the-real-measure",
        "corn-rents-and-money-rents",
        "gold-silver-and-copper-coin",
    )),
    ("wealth-component-parts-of-price", "The Component Parts of Price", (
        "wages-profit-and-rent",
        "natural-and-market-price",
        "monopoly-and-the-natural-price",
    )),
    ("wealth-wages-and-profits", "Wages and Profits", (
        "the-masters-and-the-workmen",
        "the-funds-destined-for-maintaining-labour",
        "the-liberal-reward-of-labour",
        "the-profits-of-stock",
        "high-profits-raise-prices",
    )),
    ("wealth-different-employments", "Wages and Profit in Different Employments", (
        "the-five-circumstances",
        "the-lottery-of-the-professions",
        "the-apothecary-and-the-grocer",
        "apprenticeship-and-corporations",
        "the-law-of-settlements",
    )),
    ("wealth-rent-of-land", "The Rent of Land", (
        "rent-as-a-monopoly-price",
        "produce-which-always-affords-rent",
        "produce-which-sometimes-affords-rent",
        "the-value-of-silver-over-four-centuries",
        "silver-from-america",
        "improvement-and-the-three-orders",
    )),
    ("wealth-stock-and-money", "Stock, Money and Banks", (
        "stock-must-be-accumulated-first",
        "fixed-and-circulating-capital",
        "gross-and-net-revenue",
        "paper-money-and-the-scottish-banks",
        "drawing-and-redrawing",
    )),
    ("wealth-accumulation", "Accumulation and the Employments of Capital", (
        "productive-and-unproductive-labour",
        "parsimony-and-the-prodigal",
        "stock-lent-at-interest",
        "the-four-ways-of-employing-capital",
        "home-foreign-and-carrying-trade",
    )),
    ("wealth-progress-of-opulence", "The Progress of Opulence", (
        "the-natural-progress-of-opulence",
        "primogeniture-entails-and-tenants",
        "the-rise-of-towns",
        "how-commerce-improved-the-country",
    )),
    ("wealth-mercantile-system", "The Mercantile System", (
        "wealth-does-not-consist-in-money",
        "the-invisible-hand",
        "the-balance-of-trade-and-banks-of-deposit",
        "drawbacks",
        "bounties-and-the-corn-trade",
        "treaties-of-commerce",
    )),
    ("wealth-colonies-and-agricultural-systems", "Colonies and the Agricultural Systems", (
        "motives-for-new-colonies",
        "the-prosperity-of-new-colonies",
        "the-monopoly-of-the-colony-trade",
        "the-conclusion-of-the-mercantile-system",
        "the-agricultural-systems",
    )),
    ("wealth-expenses-of-the-sovereign", "The Expenses of the Sovereign", (
        "the-expense-of-defence",
        "the-expense-of-justice",
        "public-works-and-tolls",
        "trading-companies",
        "the-education-of-youth",
        "the-instruction-of-people-of-all-ages",
    )),
    ("wealth-taxes-and-public-debts", "Taxes and Public Debts", (
        "the-funds-of-the-sovereign",
        "the-four-maxims-of-taxation",
        "taxes-upon-rent-and-profit",
        "taxes-upon-wages",
        "taxes-upon-consumable-commodities",
        "public-debts",
        "the-debasement-of-the-coin",
    )),
)

WON_PATH_PAGE_MARKERS = (
    canonical_marker(WON_PATH_PAGE_PATH),
    html.escape(WON_COURSES[0][1]),
    html.escape(WON_COURSES[-1][1]),
    'href="../../%s/"' % WON_COURSES[-1][0],
)

WON_COURSE_HOMES = tuple(
    (
        "won-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, WON_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(WON_COURSES, start=1)
)

WON_COURSE_LESSONS = tuple(
    (
        "won-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), WON_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(WON_COURSES, start=1)
    for lesson in lessons
)

# Leviathan, same shape.
LEV_PATH_PAGE_PATH = "/paths/leviathan/"
LEV_MATERIAL_MARKER = "what follows from them on Hobbes"
LEV_COURSES = (
    ("leviathan-sense-and-speech", "Sense, Imagination and Speech", (
        "the-artificial-man",
        "sense-and-imagination",
        "the-train-of-imaginations",
        "speech-and-names",
        "truth-and-definitions",
    )),
    ("leviathan-reason-and-passions", "Reason, Science and the Passions", (
        "reason-is-reckoning",
        "absurdity-and-science",
        "the-passions",
        "deliberation-and-will",
        "discourse-belief-and-faith",
        "wit-and-madness",
        "the-subjects-of-knowledge",
    )),
    ("leviathan-power-manners-religion", "Power, Manners and Religion", (
        "power-and-worth",
        "honour-and-dignity",
        "a-restless-desire-of-power",
        "the-seeds-of-religion",
        "religion-and-policy",
    )),
    ("leviathan-natural-condition", "The Natural Condition and the Laws of Nature", (
        "equality-of-ability",
        "the-war-of-every-man",
        "right-and-law-of-nature",
        "contracts-and-covenants",
        "covenants-and-the-sword",
        "justice-and-the-fool",
        "the-other-laws-of-nature",
    )),
    ("leviathan-generation-of-commonwealth", "Persons and the Generation of a Commonwealth", (
        "persons-authors-and-actors",
        "one-person-by-consent",
        "the-generation-of-a-commonwealth",
        "the-rights-of-sovereigns",
        "kinds-of-commonwealth",
        "the-right-of-succession",
    )),
    ("leviathan-dominion-and-liberty", "Dominion, Liberty and the Parts of a Commonwealth", (
        "dominion-paternal-and-despotical",
        "liberty-and-necessity",
        "the-true-liberties-of-subjects",
        "systems-and-public-ministers",
    )),
    ("leviathan-office-of-sovereign", "Wealth, Counsel, Law and the Office of the Sovereign", (
        "nutrition-and-procreation",
        "counsel",
        "civil-laws",
        "crimes-excuses-and-extenuations",
        "punishments-and-rewards",
        "the-diseases-of-a-commonwealth",
        "the-office-of-the-sovereign",
        "the-kingdom-of-god-by-nature",
    )),
    ("leviathan-christian-commonwealth", "Of a Christian Commonwealth", (
        "the-principles-of-christian-politics",
        "the-books-of-scripture",
        "spirit-angel-and-inspiration",
        "the-kingdom-of-god-and-the-word",
        "miracles-and-their-use",
        "eternal-life-and-the-church",
        "the-sovereigns-of-israel-and-christ",
        "power-ecclesiastical-and-salvation",
    )),
    ("leviathan-kingdom-of-darkness", "The Kingdom of Darkness, and the Review and Conclusion", (
        "spiritual-darkness",
        "demonology-and-images",
        "vain-philosophy",
        "who-benefits-from-darkness",
        "review-and-conclusion",
    )),
)

LEV_PATH_PAGE_MARKERS = (
    canonical_marker(LEV_PATH_PAGE_PATH),
    html.escape(LEV_COURSES[0][1]),
    html.escape(LEV_COURSES[-1][1]),
    'href="../../%s/"' % LEV_COURSES[-1][0],
)

LEV_COURSE_HOMES = tuple(
    (
        "lev-course%d-home" % number,
        "/%s/" % slug,
        generated_page_markers("/%s/" % slug, LEV_MATERIAL_MARKER, html.escape(title)),
    )
    for number, (slug, title, _lessons) in enumerate(LEV_COURSES, start=1)
)

LEV_COURSE_LESSONS = tuple(
    (
        "lev-course%d-lesson-%s" % (number, lesson),
        "/%s/%s/" % (slug, lesson),
        generated_page_markers("/%s/%s/" % (slug, lesson), LEV_MATERIAL_MARKER,
                               html.escape(title)),
    )
    for number, (slug, title, lessons) in enumerate(LEV_COURSES, start=1)
    for lesson in lessons
)

PUBLISHED_ASSETS = (
    (
        "journal-schema",
        JOURNAL_SCHEMA_PATH,
        ('"const": "trade-journal-v1"',),
    ),
    (
        "trade-plan-schema",
        TRADE_PLAN_SCHEMA_PATH,
        ('"const": "options-trade-plan-v1"',),
    ),
    (
        "indicator-rule-schema",
        INDICATOR_SCHEMA_PATH,
        ('"const": "technical-indicator-rule-v1"',),
    ),
    (
        "volume-order-flow-rule-schema",
        VOLUME_RULE_SCHEMA_PATH,
        ('"const": "volume-order-flow-rule-v1"',),
    ),
    (
        "trading-risk-plan-schema",
        RISK_PLAN_SCHEMA_PATH,
        ('"const": "trading-risk-plan-v1"',),
    ),
    (
        "trading-system-specification-schema",
        SYSTEM_SPEC_SCHEMA_PATH,
        ('"const": "trading-system-specification-v1"',),
    ),
    (
        "automated-trading-system-schema",
        AUTOMATED_SYSTEM_SCHEMA_PATH,
        ('"const": "automated-trading-system-v1"',),
    ),
    # Not a schema: the capstone's DATASET, published so the analysis is
    # inspectable. The markers discriminate -- the two capstone pages embed
    # their copy of this data MINIFIED, so the indented `"key": "value"` form
    # below cannot be satisfied by either document being served here by
    # mistake, and the ticker plus the analysis date name this dataset and no
    # other.
    (
        "capstone-iren-dataset",
        CAPSTONE_DATASET_PATH,
        ('"ticker": "IREN"', '"analysis_date": "2026-08-16"'),
    ),
    # Not data: the first-party Google Analytics loader every page but the two
    # sign-in pages references (AGENTS.md section 2). Served as JavaScript, and
    # checked as JavaScript -- the markers are its configured measurement ID and
    # consent key, which no page body carries.
    (
        "analytics-loader",
        ANALYTICS_LOADER_PATH,
        ("var GA_ID = 'G-3R2W18LWFZ';", "var STORAGE_KEY = 'learn-analytics-consent';"),
    ),
)


# The two pages that may talk to Microsoft. They are published like any other
# page and must answer 200; what makes them different is only that their own
# JavaScript reaches an identity provider, which is a property of the page, not
# of the response this client checks. They carry no material disclaimer because
# they teach nothing.
# Signing in is a conversation with an identity provider and cannot be had
# silently, so these two pages -- and only these two -- may reach these two
# origins. Everything else served from this host must still reach nothing. The
# allowance is per PAGE and per ORIGIN: a lesson that started calling an
# identity provider still fails the sweep below, and so would a sign-in page
# reaching anywhere else.
AUTH_SELF_CONTAINMENT_EXEMPT = ("/oauth2/spa/callback/", "/progress/")
AUTH_ALLOWED_ORIGINS = ("login.microsoftonline.com", "graph.microsoft.com")

AUTH_PAGE_TARGETS = (
    ("signin-callback", "/oauth2/spa/callback/",
     (canonical_marker("/oauth2/spa/callback/"), "Signing you in", DISCLAIMER_MARKER)),
    # The last two markers are the embedded lesson inventory and the meter it
    # feeds. /progress/ measures a reader against the whole tickable library,
    # and it cannot fetch that -- it is built in. If the build ever ships the
    # page without it, every figure silently becomes "0 of 0": a page that
    # looks fine, serves 200, and tells a reader who has finished six courses
    # that they have finished nothing.
    ("progress-page", "/progress/",
     (canonical_marker("/progress/"), "Your progress", DISCLAIMER_MARKER,
      "var LIBRARY = [{", 'id="ringFill"')),
)

# /reels/: every published lesson's short video in one vertical feed
# (scripts/mathpath/reels.py). An ordinary self-contained page: it reaches
# nothing until the reader taps, and then only same-origin /video/ files.
REELS_PAGE_PATH = "/reels/"
REELS_PAGE_TARGETS = (
    ("reels-page", REELS_PAGE_PATH,
     (canonical_marker(REELS_PAGE_PATH), "Reels | Learn", DISCLAIMER_MARKER)),
)

# /privacy/: what the site's analytics collects and the reader's choice
# (scripts/mathpath/privacy.py). Every footer links to it, and the analytics
# consent banner links to it by its root URL.
PRIVACY_PAGE_PATH = "/privacy/"
PRIVACY_PAGE_TARGETS = (
    ("privacy-page", PRIVACY_PAGE_PATH,
     (canonical_marker(PRIVACY_PAGE_PATH), "Privacy and analytics", DISCLAIMER_MARKER)),
)


def path_page_targets(args):
    """(check id, path, markers) for every PATH page the library publishes.

    A path page is neither a course home nor a lesson, so it is not folded into
    either list: those lists carry course-shaped markers (a course title, the
    educational-use disclaimer) that a path page has no reason to satisfy.
    """
    return [
        ("trading-path", PATH_PAGE_PATH, tuple(args.path_marker)),
        ("discrete-math-path", MATH_PATH_PAGE_PATH, MATH_PATH_PAGE_MARKERS),
        ("algebra-path", ALGEBRA_PATH_PAGE_PATH, ALGEBRA_PATH_PAGE_MARKERS),
        ("sysdesign-path", SYSDESIGN_PATH_PAGE_PATH, SYSDESIGN_PATH_PAGE_MARKERS),
        ("algo-path", ALGO_PATH_PAGE_PATH, ALGO_PATH_PAGE_MARKERS),
        ("or-path", OR_PATH_PAGE_PATH, OR_PATH_PAGE_MARKERS),
        ("phil-path", PHIL_PATH_PAGE_PATH, PHIL_PATH_PAGE_MARKERS),
        ("eng-path", ENG_PATH_PAGE_PATH, ENG_PATH_PAGE_MARKERS),
        ("de-path", DE_PATH_PAGE_PATH, DE_PATH_PAGE_MARKERS),
        ("cap-path", CAP_PATH_PAGE_PATH, CAP_PATH_PAGE_MARKERS),
        ("phen-path", PHEN_PATH_PAGE_PATH, PHEN_PATH_PAGE_MARKERS),
        ("read-path", READ_PATH_PAGE_PATH, READ_PATH_PAGE_MARKERS),
        ("cc-path", CC_PATH_PAGE_PATH, CC_PATH_PAGE_MARKERS),
        ("eaa-path", EAA_PATH_PAGE_PATH, EAA_PATH_PAGE_MARKERS),
        ("ita-path", ITA_PATH_PAGE_PATH, ITA_PATH_PAGE_MARKERS),
        ("ddd-path", DDD_PATH_PAGE_PATH, DDD_PATH_PAGE_MARKERS),
        ("gof-path", GOF_PATH_PAGE_PATH, GOF_PATH_PAGE_MARKERS),
        ("acc-path", ACC_PATH_PAGE_PATH, ACC_PATH_PAGE_MARKERS),
        ("won-path", WON_PATH_PAGE_PATH, WON_PATH_PAGE_MARKERS),
        ("lev-path", LEV_PATH_PAGE_PATH, LEV_PATH_PAGE_MARKERS),
    ]


def capstone_page_targets(args):
    """(check id, path, markers) for the dated real-data capstone's pages.

    Its own list for the same reason the path page has one: these are neither
    course homes nor lessons, and the course lists carry markers (a course
    title, the synthetic-examples disclaimer) that a real-data page has no
    reason -- and no right -- to satisfy.
    """
    return [(check_id, path, markers) for check_id, path, markers in CAPSTONE_PAGES]


def course_home_targets(args):
    """(check id, path, markers) for every course home, course 1 first."""
    targets = [("course-home", args.course_path, tuple(args.course_marker))]
    seen = {args.course_path}
    for check_id, path, markers in (COURSE_HOMES + MATH_COURSE_HOMES
                                    + ALGEBRA_COURSE_HOMES + SYSDESIGN_COURSE_HOMES
                                    + ALGO_COURSE_HOMES + OR_COURSE_HOMES
                                    + PHIL_COURSE_HOMES
                                    + ENG_COURSE_HOMES
                                    + DE_COURSE_HOMES
                                    + CAP_COURSE_HOMES
                                    + PHEN_COURSE_HOMES
                                    + READ_COURSE_HOMES
                                    + CC_COURSE_HOMES
                                    + EAA_COURSE_HOMES
                                    + ITA_COURSE_HOMES
                                    + DDD_COURSE_HOMES
                                    + GOF_COURSE_HOMES
                                    + ACC_COURSE_HOMES
                                    + WON_COURSE_HOMES
                                    + LEV_COURSE_HOMES):
        if path in seen:
            continue
        seen.add(path)
        targets.append((check_id, path, markers))
    return targets


def asset_targets(args):
    """(check id, path, markers) for every published non-HTML asset."""
    return [(check_id, path, markers) for check_id, path, markers in PUBLISHED_ASSETS]


def lesson_targets(args):
    """(check id, path, markers) for every lesson of every course, in course order.

    Course 1's lab 01 comes from --lesson-path/--lesson-marker so the flags still
    steer it; every other lesson of all eight courses comes from the published
    URL map.
    """
    targets = [("lesson-page", args.lesson_path, tuple(args.lesson_marker))]
    seen = {args.lesson_path}
    for check_id, path, markers in (
        COURSE_LESSONS
        + COURSE_2_LESSONS
        + COURSE_3_LESSONS
        + COURSE_4_LESSONS
        + COURSE_5_LESSONS
        + COURSE_6_LESSONS
        + COURSE_7_LESSONS
        + COURSE_8_LESSONS
        + MATH_COURSE_LESSONS
        + ALGEBRA_COURSE_LESSONS
        + SYSDESIGN_COURSE_LESSONS
        + ALGO_COURSE_LESSONS
        + OR_COURSE_LESSONS
        + PHIL_COURSE_LESSONS
        + ENG_COURSE_LESSONS
        + DE_COURSE_LESSONS
        + CAP_COURSE_LESSONS
        + PHEN_COURSE_LESSONS
        + READ_COURSE_LESSONS
        + CC_COURSE_LESSONS
        + EAA_COURSE_LESSONS
        + ITA_COURSE_LESSONS
        + DDD_COURSE_LESSONS
        + GOF_COURSE_LESSONS
        + ACC_COURSE_LESSONS
        + WON_COURSE_LESSONS
        + LEV_COURSE_LESSONS
        + AUTH_PAGE_TARGETS
        + REELS_PAGE_TARGETS
        + PRIVACY_PAGE_TARGETS
    ):
        if path in seen:
            # --lesson-path was pointed at a lesson that is already in the map;
            # check it once rather than reporting two lines for one URL.
            continue
        seen.add(path)
        targets.append((check_id, path, markers))
    return targets


def published_paths(args):
    """Every published PAGE, site index first: what a whole-site probe covers.

    tests/test_site_invariants.py compares this against REQUIRED_PAGES, so a page
    that exists on disk but is missing here fails the suite rather than shipping
    unprobed. Assets are deliberately not in this list: it feeds the HTML
    self-containment sweep, and parsing JSON as HTML would be a check that cannot
    fail rather than a check that passes.
    """
    paths = [SITE_INDEX_PATH]
    for _, path, _ in path_page_targets(args):
        if path not in paths:
            paths.append(path)
    for _, path, _ in capstone_page_targets(args):
        if path not in paths:
            paths.append(path)
    for _, path, _ in course_home_targets(args):
        if path not in paths:
            paths.append(path)
    for _, path, _ in lesson_targets(args):
        if path not in paths:
            paths.append(path)
    return paths

# Origins that may appear in a served document without being an external
# dependency. These are identifiers, not fetches:
#   - w3.org: XML/SVG/xlink namespace URIs, required by inline and data: SVG.
#   - schema.org: JSON-LD @context identifier; browsers never dereference it.
NAMESPACE_HOSTS = frozenset({"www.w3.org", "w3.org", "schema.org", "www.schema.org"})

# Attribute positions the browser actually loads a subresource from. An external
# origin in any of these breaks self-containment.
LOADING_ATTRS = frozenset(
    {
        ("script", "src"), ("img", "src"), ("img", "srcset"), ("img", "lowsrc"),
        ("source", "src"), ("source", "srcset"), ("iframe", "src"), ("frame", "src"),
        ("embed", "src"), ("track", "src"), ("audio", "src"), ("video", "src"),
        ("video", "poster"), ("object", "data"), ("input", "src"), ("a", "ping"),
        ("use", "href"), ("use", "xlink:href"), ("image", "href"),
        ("image", "xlink:href"), ("body", "background"), ("table", "background"),
        ("td", "background"), ("feimage", "href"), ("feimage", "xlink:href"),
    }
)

# Attribute positions that only ever navigate or identify. An external origin here
# loads nothing: it is an ordinary outbound hyperlink, not a third-party dependency.
NAVIGATION_ATTRS = frozenset({("a", "href"), ("area", "href"), ("form", "action")})

# <link rel=...> values that identify rather than load. Everything else that a
# <link> can carry (stylesheet, icon, preload, prefetch, preconnect, dns-prefetch,
# manifest, modulepreload, mask-icon, apple-touch-icon) fetches.
NON_LOADING_LINK_RELS = frozenset(
    {"canonical", "alternate", "author", "license", "me", "help", "bookmark",
     "next", "prev", "prefetch-disabled", "search", "tag", "index", "up"}
)

# Runtime network APIs. On a self-contained static page there is nothing legitimate
# for these to talk to, so any occurrence is a violation.
NETWORK_API_RE = re.compile(
    r"""(?i)\b(?:fetch\s*\(|XMLHttpRequest|navigator\s*\.\s*sendBeacon|importScripts\s*\("""
    r"""|new\s+WebSocket|new\s+EventSource|new\s+SharedWorker|navigator\s*\.\s*serviceWorker)"""
)
CSS_URL_RE = re.compile(r"""(?i)url\(\s*(['\"]?)([^)'\"]+)\1\s*\)""")
CSS_IMPORT_RE = re.compile(r"""(?i)@import\s+(?:url\(\s*)?['\"]([^'\"]+)['\"]""")
SCHEME_URL_RE = re.compile(r"""(?i)\bhttps?://[A-Za-z0-9._~%-]+(?::[0-9]+)?""")
# Schemes that are inert for self-containment purposes.
INERT_SCHEMES = ("data:", "mailto:", "tel:", "sms:", "blob:", "about:", "javascript:")


class Violation:
    """One self-containment defect, with enough detail to fix it without guessing."""

    def __init__(self, line, kind, detail):
        self.line = line
        self.kind = kind
        self.detail = detail

    def __str__(self):
        return "line %d: %s: %s" % (self.line, self.kind, self.detail)

    def __eq__(self, other):
        return isinstance(other, Violation) and str(self) == str(other)

    def __hash__(self):
        return hash(str(self))


def _host_of(value):
    """Return the lowercase host of an absolute or protocol-relative URL, else None."""
    value = value.strip()
    if value.startswith("//"):
        value = "https:" + value
    parts = urllib.parse.urlsplit(value)
    if parts.scheme in ("http", "https") and parts.hostname:
        return parts.hostname.lower()
    return None


class SelfContainmentParser(HTMLParser):
    """Find every place a document would reach outside its own origin."""

    def __init__(self, allowed_hosts, strict_links=False):
        super().__init__(convert_charrefs=True)
        self.allowed_hosts = {h.lower() for h in allowed_hosts}
        self.strict_links = strict_links
        self.violations = []
        self._stack = []

    # -- helpers

    def _add(self, kind, detail, line=None):
        self.violations.append(Violation(line or self.getpos()[0], kind, detail))

    def _external(self, value):
        host = _host_of(value)
        if host is None or host in self.allowed_hosts or host in NAMESPACE_HOSTS:
            return None
        return host

    def _check_url(self, value, kind, context):
        """Check one URL-valued attribute for an external origin."""
        value = (value or "").strip()
        if not value or value.startswith("#"):
            return
        low = value.lower()
        if low.startswith("data:"):
            self._scan_embedded(value, context)
            return
        if low.startswith(INERT_SCHEMES):
            return
        scheme = urllib.parse.urlsplit(value).scheme.lower()
        if scheme and scheme not in ("http", "https"):
            self._add(kind, "%s uses non-http scheme %r" % (context, value))
            return
        host = self._external(value)
        if host is not None:
            self._add(kind, "%s -> %s" % (context, value))

    def _check_srcset(self, value, context):
        for candidate in (value or "").split(","):
            url = candidate.strip().split(" ", 1)[0]
            if url:
                self._check_url(url, "external subresource", context)

    def _scan_embedded(self, value, context):
        """Scan inside a data: URI (inline SVG can still reference remote images)."""
        for match in SCHEME_URL_RE.finditer(urllib.parse.unquote(value)):
            if self._external(match.group(0)) is not None:
                self._add("external subresource", "%s embeds %s" % (context, match.group(0)))

    def _scan_css(self, text, context):
        for match in CSS_IMPORT_RE.finditer(text):
            self._check_url(match.group(1), "remote @import", "%s @import" % context)
        for match in CSS_URL_RE.finditer(text):
            self._check_url(match.group(2), "external subresource", "%s url()" % context)

    # -- HTMLParser hooks

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        attrd = {}
        for name, value in attrs:
            attrd.setdefault(name.lower(), value)
        self._stack.append(tag)

        if tag == "base":
            self._add("base tag", "<base> rewrites every relative URL and breaks subpath serving", line)

        if tag == "meta":
            equiv = (attrd.get("http-equiv") or "").lower()
            if equiv == "refresh":
                content = attrd.get("content") or ""
                if "url=" in content.lower():
                    url = content.lower().split("url=", 1)[1].strip().strip("'\"")
                    self._check_url(url, "external redirect", "<meta http-equiv=refresh>")
            elif attrd.get("content") and (attrd.get("property") or attrd.get("name")):
                key = (attrd.get("property") or attrd.get("name") or "").lower()
                if key.endswith(("image", "url", "audio", "video", "src")):
                    self._check_url(attrd["content"], "external metadata origin", "<meta %s>" % key)

        if tag == "link":
            rel = (attrd.get("rel") or "").lower().split()
            href = attrd.get("href")
            if any(r in ("preconnect", "dns-prefetch") for r in rel):
                if self._external(href or "") is not None:
                    self._add("external origin hint", "<link rel=%s href=%s>" % (" ".join(rel), href), line)
            elif href and not any(r in NON_LOADING_LINK_RELS for r in rel):
                self._check_url(href, "external subresource", "<link rel=%s>" % (" ".join(rel) or "?"))

        for name, value in attrd.items():
            if value is None:
                continue
            if name in ("srcset", "imagesrcset"):
                self._check_srcset(value, "<%s %s>" % (tag, name))
            elif (tag, name) in LOADING_ATTRS:
                self._check_url(value, "external subresource", "<%s %s>" % (tag, name))
            elif (tag, name) in NAVIGATION_ATTRS:
                if self.strict_links and self._external(value) is not None:
                    self._add("external link", "<%s %s> -> %s" % (tag, name, value), line)
            elif name == "style":
                self._scan_css(value, "<%s style>" % tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self._stack and self._stack[-1] == tag:
            self._stack.pop()

    def handle_endtag(self, tag):
        if tag in self._stack:
            while self._stack and self._stack.pop() != tag:
                pass

    def handle_data(self, data):
        current = self._stack[-1] if self._stack else None
        if current == "style":
            self._scan_css(data, "<style>")
        elif current == "script":
            for match in NETWORK_API_RE.finditer(data):
                self._add("runtime network call", match.group(0).strip())
            for match in SCHEME_URL_RE.finditer(data):
                if self._external(match.group(0)) is not None:
                    self._add("external origin in script", match.group(0))


def scan_self_containment(body, allowed_hosts, strict_links=False):
    """Return the ordered, de-duplicated self-containment violations in a document.

    An external origin is a violation when the browser would LOAD from it
    (script, stylesheet, icon, font, image, iframe, preconnect, @import, url(),
    fetch/XHR/WebSocket). A plain outbound <a href> navigates and loads nothing,
    so it is reported only under strict_links.
    """
    parser = SelfContainmentParser(allowed_hosts, strict_links=strict_links)
    parser.feed(body)
    parser.close()
    seen = set()
    unique = []
    for violation in parser.violations:
        if violation not in seen:
            seen.add(violation)
            unique.append(violation)
    return [str(v) for v in unique]


class Response:
    """A normalized HTTP response, redirect chain included."""

    def __init__(self, status, headers, body, final_url, chain, elapsed_ms, blocked_redirect=None):
        self.status = status
        self.headers = headers
        self.body = body
        self.final_url = final_url
        self.chain = chain
        self.elapsed_ms = elapsed_ms
        # Set when a redirect pointed off the tested origin and was refused.
        self.blocked_redirect = blocked_redirect

    def header(self, name):
        return self.headers.get(name)

    def text(self):
        return self.body.decode("utf-8", errors="replace")


class FetchError(Exception):
    pass


class _NoAutoRedirect(urllib.request.HTTPRedirectHandler):
    """Surface 3xx as a response instead of following it.

    urllib.request.build_opener ADDS to the default handler set rather than
    replacing it, so the stock HTTPRedirectHandler must be explicitly overridden
    or every redirect is followed invisibly and the hop chain becomes unobservable.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def build_opener(ca_file=None):
    context = ssl.create_default_context(cafile=ca_file)
    # Redirects are followed explicitly in fetch() so that the chain, the hop
    # count, and the origin of every hop are observable evidence. Proxy
    # environment variables are ignored: acceptance evidence must describe the
    # upstream under test, not whatever a proxy returned.
    return urllib.request.build_opener(
        _NoAutoRedirect(),
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=context),
    )


def fetch(opener, url, method="GET", timeout=10.0, max_redirects=0, same_origin_only=True):
    """Fetch url, following at most max_redirects same-origin hops.

    A redirect that leaves the tested origin is REFUSED, not followed: an
    acceptance probe must never issue a request to a host it was not pointed at,
    and "redirected to an unexpected origin" is itself the finding.

    Never raises for an HTTP status; raises FetchError for transport failures.
    """
    origin = origin_of(url)
    chain = [url]
    started = time.monotonic()
    current = url
    for _ in range(max_redirects + 1):
        request = urllib.request.Request(current, method=method)
        request.add_header("User-Agent", USER_AGENT)
        request.add_header("Accept", "*/*")
        # Caches must not mask a broken release.
        request.add_header("Cache-Control", "no-cache")
        try:
            with opener.open(request, timeout=timeout) as raw:
                status, headers, body = raw.status, raw.headers, raw.read(MAX_BODY_BYTES)
        except urllib.error.HTTPError as exc:
            status, headers = exc.code, exc.headers
            try:
                body = exc.read(MAX_BODY_BYTES)
            except Exception:  # noqa: BLE001 - a body-less error response is still evidence
                body = b""
            finally:
                exc.close()
        except urllib.error.URLError as exc:
            raise FetchError("%s %s: %s" % (method, current, exc.reason)) from exc
        except (http.client.HTTPException, socket.timeout, ssl.SSLError, OSError) as exc:
            raise FetchError("%s %s: %s" % (method, current, exc)) from exc

        elapsed = (time.monotonic() - started) * 1000.0
        location = headers.get("Location")
        if status in (301, 302, 303, 307, 308) and location:
            nxt = urllib.parse.urljoin(current, location)
            if same_origin_only and origin_of(nxt) != origin:
                chain.append(nxt)
                return Response(status, headers, body, current, chain, elapsed, blocked_redirect=nxt)
            chain.append(nxt)
            current = nxt
            if method == "HEAD" and status == 303:
                method = "GET"
            continue
        return Response(status, headers, body, current, chain, elapsed)

    raise FetchError("exceeded %d redirect(s): %s" % (max_redirects, " -> ".join(chain)))


def origin_of(url):
    """(scheme, host, port) with the default port normalized, so https://h and
    https://h:443 are one origin while a different port is a different origin."""
    parts = urllib.parse.urlsplit(url)
    scheme = parts.scheme.lower()
    port = parts.port or {"http": 80, "https": 443}.get(scheme)
    return (scheme, (parts.hostname or "").lower(), port)


class Check:
    def __init__(self, check_id, description, target):
        self.id = check_id
        self.description = description
        self.target = target
        self.failures = []
        self.status = None
        self.elapsed_ms = None

    def fail(self, message):
        self.failures.append(message)

    @property
    def passed(self):
        return not self.failures


class Smoke:
    def __init__(self, args):
        self.args = args
        self.base = args.base_url.rstrip("/")
        self.opener = build_opener(args.ca_file)
        self.checks = []
        self._cache = {}

    def url(self, path):
        return self.base + path

    def get(self, path, max_redirects, method="GET"):
        key = (method, path, max_redirects)
        if key not in self._cache:
            self._cache[key] = fetch(
                self.opener,
                self.url(path),
                method=method,
                timeout=self.args.timeout,
                max_redirects=max_redirects,
            )
        return self._cache[key]

    def new_check(self, check_id, description, target):
        check = Check(check_id, description, target)
        self.checks.append(check)
        return check

    # -- shared assertions -------------------------------------------------

    def assert_status(self, check, response, expected):
        check.status = response.status
        check.elapsed_ms = round(response.elapsed_ms, 1)
        if response.status != expected:
            check.fail("expected HTTP %d, got HTTP %d" % (expected, response.status))
            return False
        return True

    def assert_same_origin_chain(self, check, response):
        base_origin = origin_of(self.base)
        if response.blocked_redirect:
            check.status = response.status
            check.fail(
                "refused to follow a redirect to an unexpected origin: %s (chain: %s)"
                % (response.blocked_redirect, " -> ".join(response.chain))
            )
            return False
        for hop in response.chain[1:]:
            if origin_of(hop) != base_origin:
                check.fail(
                    "redirected to an unexpected origin: %s (chain: %s)"
                    % (hop, " -> ".join(response.chain))
                )
                return False
        return True

    def assert_header(self, check, response, name, expected=None, mode="present"):
        value = response.header(name)
        if mode == "absent":
            if value is not None:
                check.fail("header %s must not be sent, got %r" % (name, value))
            return
        if value is None:
            check.fail("missing header: %s" % name)
            return
        if mode == "equals" and value.strip().lower() != expected.lower():
            check.fail("header %s expected %r, got %r" % (name, expected, value))
        elif mode == "contains" and expected.lower() not in value.lower():
            check.fail("header %s expected to contain %r, got %r" % (name, expected, value))

    def assert_contains(self, check, response, marker, label):
        if marker not in response.text():
            check.fail("%s not found in served body: %r" % (label, marker))

    # -- checks ------------------------------------------------------------

    def check_internal_health(self):
        check = self.new_check(
            "internal-health", "health endpoint is 200 and never cached", self.args.health_path
        )
        try:
            response = self.get(self.args.health_path, max_redirects=0)
        except FetchError as exc:
            check.fail(str(exc))
            return
        if not self.assert_status(check, response, 200):
            return
        self.assert_header(check, response, "Cache-Control", "no-store", "contains")

    def check_learn_index(self):
        check = self.new_check(
            "learn-index", "site index is served at /", SITE_INDEX_PATH
        )
        try:
            response = self.get(SITE_INDEX_PATH, max_redirects=self.args.max_redirects)
        except FetchError as exc:
            check.fail(str(exc))
            return
        if not self.assert_same_origin_chain(check, response):
            return
        if not self.assert_status(check, response, 200):
            return
        self.assert_header(check, response, "Content-Type", "text/html", "contains")
        for marker in self.args.index_marker:
            self.assert_contains(check, response, marker, "site index marker")

    def check_path_pages(self):
        """The path page: the ordered spine of one subject.

        It is the only page in the URL space that shows the WHOLE path in one
        place. If it 404s, or if it renders with an entry missing, every other
        page still looks correct -- each one only ever proves its own course
        exists -- which is exactly why it gets its own check id rather than
        riding along on the index's.
        """
        for check_id, path, markers in path_page_targets(self.args):
            check = self.new_check(check_id, "path page is served at its subpath", path)
            try:
                response = self.get(path, max_redirects=self.args.max_redirects)
            except FetchError as exc:
                check.fail(str(exc))
                continue
            if not self.assert_same_origin_chain(check, response):
                continue
            if not self.assert_status(check, response, 200):
                continue
            self.assert_header(check, response, "Content-Type", "text/html", "contains")
            for marker in markers:
                self.assert_contains(check, response, marker, "path page marker")

    def check_capstone_pages(self):
        """The dated, real-data capstone.

        Checked with its own markers because it is the one place on this site
        where the course disclaimer would be a FALSE statement: the data is
        real. What is asserted instead is the notice that is true -- real market
        data, not a trade signal -- and the AS-OF DATE, because a real-data page
        that renders without its date reads as a present-tense claim about a
        security the moment the week turns.
        """
        for check_id, path, markers in capstone_page_targets(self.args):
            check = self.new_check(
                check_id, "dated real-data capstone page is served at its subpath", path
            )
            try:
                response = self.get(path, max_redirects=self.args.max_redirects)
            except FetchError as exc:
                check.fail(str(exc))
                continue
            if not self.assert_same_origin_chain(check, response):
                continue
            if not self.assert_status(check, response, 200):
                continue
            self.assert_header(check, response, "Content-Type", "text/html", "contains")
            for marker in markers:
                self.assert_contains(check, response, marker, "capstone marker")

    def check_course_homes(self):
        """Each course's own page. They are published URLs, so they are probed
        like any other: the path page links to them and every lesson links
        back up to its own, so a 404 here breaks navigation across a whole
        course."""
        for check_id, path, markers in course_home_targets(self.args):
            check = self.new_check(check_id, "course home is served at its subpath", path)
            try:
                response = self.get(path, max_redirects=self.args.max_redirects)
            except FetchError as exc:
                check.fail(str(exc))
                continue
            if not self.assert_same_origin_chain(check, response):
                continue
            if not self.assert_status(check, response, 200):
                continue
            self.assert_header(check, response, "Content-Type", "text/html", "contains")
            for marker in markers:
                self.assert_contains(check, response, marker, "course home marker")

    def check_lesson_pages(self):
        for check_id, path, markers in lesson_targets(self.args):
            check = self.new_check(check_id, "lesson is served at its subpath", path)
            try:
                response = self.get(path, max_redirects=self.args.max_redirects)
            except FetchError as exc:
                check.fail(str(exc))
                continue
            if not self.assert_same_origin_chain(check, response):
                continue
            if not self.assert_status(check, response, 200):
                continue
            self.assert_header(check, response, "Content-Type", "text/html", "contains")
            for marker in markers:
                self.assert_contains(check, response, marker, "lesson marker")

    def check_published_assets(self):
        """The published non-HTML assets, checked as what they are.

        A JSON file that answers 200 with an HTML error page, or with truncated
        bytes, is still "up" by every page-shaped assertion; parsing it is the
        only check that can tell. Course 2's lesson 14 exports the journal shape
        and its lesson 15 imports it; course 3's lesson 16 exports the trade plan
        shape. A broken asset breaks a documented handoff between lessons.
        """
        for check_id, path, markers in asset_targets(self.args):
            check = self.new_check(check_id, "published asset is served and parses", path)
            try:
                response = self.get(path, max_redirects=self.args.max_redirects)
            except FetchError as exc:
                check.fail(str(exc))
                continue
            if not self.assert_same_origin_chain(check, response):
                continue
            if not self.assert_status(check, response, 200):
                continue
            if path.endswith(".js"):
                # The analytics loader is the one script asset: it is checked
                # as JavaScript, never parsed as JSON.
                self.assert_header(check, response, "Content-Type", "javascript", "contains")
                for marker in markers:
                    self.assert_contains(check, response, marker, "asset marker")
                continue
            self.assert_header(check, response, "Content-Type", "json", "contains")
            for marker in markers:
                self.assert_contains(check, response, marker, "asset marker")
            try:
                json.loads(response.text())
            except ValueError as exc:
                check.fail("body does not parse as JSON: %s" % exc)

    def check_self_containment(self):
        paths = published_paths(self.args)
        check = self.new_check(
            "self-containment",
            "served HTML references no origin but its own",
            "all %d published pages" % len(paths),
        )
        allowed_hosts = set(NAMESPACE_HOSTS)
        served_host = urllib.parse.urlsplit(self.base).hostname
        if served_host:
            allowed_hosts.add(served_host.lower())
        for host in self.args.allow_origin:
            allowed_hosts.add(host.lower())

        for path in paths:
            try:
                response = self.get(path, max_redirects=self.args.max_redirects)
            except FetchError as exc:
                check.fail(str(exc))
                continue
            check.status = response.status
            if response.blocked_redirect:
                check.fail(
                    "%s: refused to follow a redirect to an unexpected origin: %s"
                    % (path, response.blocked_redirect)
                )
                continue
            if response.status != 200:
                check.fail(
                    "%s: expected HTTP 200 before scanning, got HTTP %d" % (path, response.status)
                )
                continue
            is_auth = path in AUTH_SELF_CONTAINMENT_EXEMPT
            hosts = set(allowed_hosts)
            if is_auth:
                hosts.update(AUTH_ALLOWED_ORIGINS)
            violations = scan_self_containment(
                response.text(), hosts, strict_links=self.args.strict_links
            )
            if is_auth:
                # The scanner reports a runtime call by PRIMITIVE as well as by
                # origin, and a sign-in page necessarily makes one. The origin
                # allowance above is what bounds WHERE it may go; this drops only
                # the primitive report, so any other violation on these two pages
                # still fails.
                violations = [v for v in violations if "runtime network call" not in v]
            for violation in violations:
                check.fail("%s: %s" % (path, violation))

    def check_security_headers(self):
        check = self.new_check("security-headers", "application security header policy", "/")
        try:
            response = self.get("/", max_redirects=self.args.max_redirects)
        except FetchError as exc:
            check.fail(str(exc))
            return
        if not self.assert_same_origin_chain(check, response):
            return
        if not self.assert_status(check, response, 200):
            return
        self.assert_header(check, response, "X-Content-Type-Options", "nosniff", "equals")
        self.assert_header(check, response, "Referrer-Policy")
        self.assert_header(check, response, "Permissions-Policy")
        self.assert_header(check, response, "Content-Security-Policy", "frame-ancestors", "contains")
        self.assert_header(check, response, "Cache-Control", "no-cache", "contains")
        csp = response.header("Content-Security-Policy") or ""
        if "default-src" not in csp.lower():
            check.fail("Content-Security-Policy has no default-src directive: %r" % csp)
        xfo = response.header("X-Frame-Options")
        if xfo is not None and xfo.strip().lower() not in ("deny", "sameorigin"):
            check.fail("X-Frame-Options must be DENY or SAMEORIGIN, got %r" % xfo)

    def check_signin_is_reachable(self):
        """The sign-in feature must be FINDABLE on the served site, not merely
        present.

        It shipped once fully working and effectively invisible: /progress/ was
        200, the OAuth flow was correct, and the only way in was a sentence of
        body copy under a lesson's completion button. Everything the release
        gate asked was true and a reader still could not find it. So this asks
        the question that was missing -- can you SEE the way in -- from every
        page shape a reader actually lands on.

        The expected href is pinned per shape rather than merely looked for,
        because it is RELATIVE and so differs by page depth. A control present
        with the wrong number of `../` is valid markup that reads as working
        and 404s only when somebody clicks it.
        """
        # The generated library, NOT the trading pages: the trading courses
        # carry no completion toggle, so there is nothing there to sync and
        # nothing to advertise. Sampling one of each shape is enough -- the
        # markup comes from one shared renderer, so a break is never local to
        # a single lesson.
        targets = (
            ("signin-on-index", SITE_INDEX_PATH, "./progress/"),
            ("signin-on-path-page", MATH_PATH_PAGE_PATH, "../../progress/"),
            ("signin-on-course-home", MATH_COURSE_HOMES[0][1], "../progress/"),
            ("signin-on-lesson", MATH_COURSE_LESSONS[0][1], "../../progress/"),
            ("signin-on-progress-page", "/progress/", "../progress/"),
        )
        for check_id, path, expected_href in targets:
            check = self.new_check(
                check_id, "masthead offers the way in to /progress/", path
            )
            try:
                response = self.get(path, max_redirects=self.args.max_redirects)
            except FetchError as exc:
                check.fail(str(exc))
                continue
            if not self.assert_status(check, response, 200):
                continue
            self.assert_contains(
                check,
                response,
                'id="signinLink" href="%s"' % expected_href,
                "masthead sign-in control",
            )

    def check_unknown_path_404(self):
        path = self.args.unknown_path or "/release-smoke-unknown-%s" % uuid.uuid4().hex[:12]
        check = self.new_check("unknown-path-404", "unknown path is a real 404", path)
        try:
            response = self.get(path, max_redirects=0)
        except FetchError as exc:
            check.fail(str(exc))
            return
        if response.status in (301, 302, 303, 307, 308):
            check.status = response.status
            check.fail(
                "unknown path redirected to %r instead of returning 404"
                % (response.header("Location") or "")
            )
            return
        self.assert_status(check, response, 404)

    def run(self):
        self.check_internal_health()
        self.check_learn_index()
        self.check_path_pages()
        self.check_capstone_pages()
        self.check_course_homes()
        self.check_lesson_pages()
        self.check_published_assets()
        self.check_self_containment()
        self.check_security_headers()
        self.check_signin_is_reachable()
        self.check_unknown_path_404()
        return self.checks


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="smoke.py",
        description="Blocking acceptance smoke checks for the learn.geterdone.io release.",
    )
    parser.add_argument("base_url", help="scheme://host[:port] of the deployment under test")
    parser.add_argument("--timeout", type=float, default=10.0, help="per-request timeout seconds (default: 10)")
    parser.add_argument("--max-redirects", type=int, default=2, help="redirect hops allowed for document requests (default: 2)")
    parser.add_argument("--health-path", default="/healthz")
    parser.add_argument(
        "--course-path",
        default=COURSE_PATH,
        help="course 1's home URL, checked as contract id course-home (default: %s); "
        "the other course homes are fixed by the published URL map" % COURSE_PATH,
    )
    parser.add_argument(
        "--lesson-path",
        default=LESSON_01_PATH,
        help="course 1 lab 01's URL, checked as contract id lesson-page (default: %s); "
        "every other lesson of all eight courses is fixed by the published URL map"
        % LESSON_01_PATH,
    )
    parser.add_argument("--unknown-path", default=None, help="override the 404 probe path (default: random)")
    parser.add_argument(
        "--index-marker",
        action="append",
        default=None,
        help="string that must appear in the Learn index (repeatable)",
    )
    parser.add_argument(
        "--course-marker",
        action="append",
        default=None,
        help="string that must appear in the --course-path page (repeatable)",
    )
    parser.add_argument(
        "--lesson-marker",
        action="append",
        default=None,
        help="string that must appear in the --lesson-path page (repeatable); "
        "the other labs carry their own markers",
    )
    parser.add_argument(
        "--path-marker",
        action="append",
        default=None,
        help="string that must appear in the path page at %s (repeatable)"
        % PATH_PAGE_PATH,
    )
    parser.add_argument(
        "--allow-origin",
        action="append",
        default=None,
        metavar="HOST",
        help="additional host allowed to appear in served HTML (repeatable); "
        "defaults to the canonical public host so rel=canonical is not a violation",
    )
    parser.add_argument(
        "--strict-links",
        action="store_true",
        help="also fail on outbound <a href> navigation to another origin "
        "(off by default: a hyperlink loads nothing from the other origin)",
    )
    parser.add_argument("--ca-file", default=None, help="PEM bundle for TLS verification")
    parser.add_argument("--json", action="store_true", help="emit a machine-readable report")
    args = parser.parse_args(argv)

    # The site index is the library's front door: it lists the PATHS and names
    # the courses each one holds, and it is the only way a reader reaches a path
    # at all -- so the link to the path page is a marker, not an assumption. The
    # index names every AVAILABLE course, so each course title is a marker; a
    # course that vanished from the index would still leave its own page serving
    # 200 and nothing else would notice. That list is ALL EIGHT now: it stopped
    # at course 5 while three courses were unpublished, and a title left out here
    # is a course the index could silently drop. The index does not link a course
    # home directly (a course is opened from its path, or from a search result),
    # which is why the course titles are checked as text rather than as links.
    if args.index_marker is None:
        args.index_marker = [
            canonical_marker(SITE_INDEX_PATH),
            "paths/trading/",
            COURSE_1_TITLE_MARKER,
            COURSE_2_TITLE_MARKER,
            COURSE_3_TITLE_MARKER,
            COURSE_4_TITLE_MARKER,
            COURSE_5_TITLE_MARKER,
            COURSE_6_TITLE_MARKER,
            COURSE_7_TITLE_MARKER,
            COURSE_8_TITLE_MARKER,
        ]
    if args.path_marker is None:
        args.path_marker = list(PATH_PAGE_MARKERS)
    # Course 1's home and its lab 01 share the title "Market Structure", and the
    # course path is a prefix of the lab path, so neither a title nor a bare path
    # marker discriminates between them: each document satisfies the other's
    # markers. /paths/trading/ shares no prefix with any course home, and it is
    # built the same way regardless -- a marker set that discriminates only when
    # the URLs happen to overlap is a marker set nobody can reason about. The full canonical TAG does discriminate, because the closing
    # quote stops the prefix overlap. Every page check in this file is built that
    # way (see canonical_marker), so any of them can detect a document served at
    # the wrong URL.
    if args.course_marker is None:
        args.course_marker = list(page_markers(COURSE_PATH, COURSE_1_TITLE_MARKER))
    if args.lesson_marker is None:
        args.lesson_marker = list(page_markers(LESSON_01_PATH, COURSE_1_TITLE_MARKER))
    if args.allow_origin is None:
        args.allow_origin = ["learn.geterdone.io"]

    parts = urllib.parse.urlsplit(args.base_url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        parser.error("base_url must be http://host[:port] or https://host[:port]")
    if parts.path.rstrip("/"):
        parser.error("base_url must not carry a path: %r" % parts.path)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if args.max_redirects < 0:
        parser.error("--max-redirects must not be negative")
    if not args.course_path.startswith("/"):
        parser.error("--course-path must start with /")
    if not args.lesson_path.startswith("/"):
        parser.error("--lesson-path must start with /")
    if not args.health_path.startswith("/"):
        parser.error("--health-path must start with /")
    return args


def report_text(args, checks, stream):
    print(
        "learn.geterdone.io smoke  base=%s  timeout=%.1fs"
        % (args.base_url.rstrip("/"), args.timeout),
        file=stream,
    )
    for check in checks:
        verdict = "PASS" if check.passed else "FAIL"
        status = "HTTP %s" % check.status if check.status is not None else "no response"
        timing = " %.0f ms" % check.elapsed_ms if check.elapsed_ms is not None else ""
        print("%s  %-39s %-34s %s%s" % (verdict, check.id, check.target, status, timing), file=stream)
        for failure in check.failures:
            print("        - %s" % failure, file=stream)
    failed = [c for c in checks if not c.passed]
    print(
        "%d passed, %d failed" % (len(checks) - len(failed), len(failed)),
        file=stream,
    )


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    checks = Smoke(args).run()
    failed = [c for c in checks if not c.passed]
    if args.json:
        json.dump(
            {
                "base_url": args.base_url.rstrip("/"),
                "passed": len(checks) - len(failed),
                "failed": len(failed),
                "checks": [
                    {
                        "id": c.id,
                        "description": c.description,
                        "target": c.target,
                        "status": c.status,
                        "elapsed_ms": c.elapsed_ms,
                        "result": "PASS" if c.passed else "FAIL",
                        "failures": c.failures,
                    }
                    for c in checks
                ],
            },
            sys.stdout,
            indent=2,
        )
        sys.stdout.write("\n")
    else:
        report_text(args, checks, sys.stdout)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
