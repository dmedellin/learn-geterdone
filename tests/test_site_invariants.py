#!/usr/bin/env python3
"""Machine-checkable form of the learn.geterdone.io site invariants.

Standard library only. Run from the repository root:

    python3 -m unittest discover -s tests -v

These tests assert against the files on disk, before any image is built. They are
the pre-build half of the acceptance evidence; scripts/smoke.py asserts the same
invariants against the SERVED response after the container is running. The
self-containment scanner is imported from scripts/smoke.py on purpose, so the
on-disk verdict and the served verdict can never drift apart.

What is deliberately strict here:
  * Self-containment is about LOADS. An external <a href> navigates and fetches
    nothing, so it is not a violation; an external script/style/icon/font/image/
    iframe/@import/url()/fetch/XHR is.
  * The published layout is checked against the canonical URLs, because
    Containerfile.release publishes site/ as the document root of
    https://learn.geterdone.io/ . An extra directory level silently changes every
    public URL.
  * The site is a subject-agnostic LIBRARY OF PATHS. A path is an ordered
    sequence of courses on one subject; trading was the first and discrete
    mathematics is the second. So the shared chrome -- the site index at / and
    one path page per subject at /paths/<subject>/ -- is tested for the things
    that must hold for ANY subject, and the trading vocabulary is allowed only
    on the course and lesson pages themselves.
  * EVERY per-path invariant is now stated per path and asserted for each of
    them. PATHS below is the list, and each entry carries its own course tuple,
    its own length and its own required material notice. A guard that iterates
    one path's courses and calls the job done is the failure this structure
    exists to prevent: the trading path was complete and correct on the day the
    mathematics path shipped with no pager at all, and only a per-path sweep
    would have caught it.
  * Every invariant that used to be "the course" is stated per course and
    asserted for every one of them. The
    theme localStorage key is checked site-wide for exactly that reason: courses
    that each persist the reader's theme under their own key is a bug that looks
    like nothing until a reader crosses from one course to the next.
  * Eight courses share one origin, one visual system and one navigation model,
    so the conventions that cross course boundaries -- the lesson pager markup,
    the light palette token VALUES, and the theme-toggle button -- are pinned in
    TestPinnedConventions. Each course inventing its own variant is invisible in
    review (every variant works inside its own course) and visible to a reader
    the moment they cross from one course into the next.
  * The path page is NEITHER a course home NOR a lesson. It is declared on its
    own line (PATH_PAGE) and every per-course collection is built by excluding
    it, because it is two segments deep exactly like a lesson is and a guard
    that classifies by URL SHAPE would demand a lesson pager on it.
"""

import html
import json
import os
import re
import importlib
import sys
import unittest
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_ROOT = Path(os.environ.get("SITE_ROOT") or (REPO_ROOT / "site")).resolve()
CANONICAL_ORIGIN = "https://learn.geterdone.io"
CANONICAL_HOST = "learn.geterdone.io"

# The published URL space:
#
#     /                                  the site index (paths, plus course search)
#     /paths/trading/                    the trading PATH PAGE: its ordered courses
#     /market-structure/                 course 1 home, "Market Structure"
#     /market-structure/<lesson>/        course 1's seven lessons, in course order
#     /trade-setup-execution/            course 2 home, "Trade Setup and Execution"
#     /trade-setup-execution/<lesson>/   course 2's fifteen lessons, in course order
#     /options-trading/                  course 3 home, "Options Trading"
#     /options-trading/<lesson>/         course 3's sixteen lessons, in course order
#     /technical-indicators/             course 4 home, "Technical Indicators"
#     /technical-indicators/<lesson>/    course 4's sixteen lessons, in course order
#     /volume-and-order-flow/            course 5 home, "Volume and Order Flow"
#     /volume-and-order-flow/<lesson>/   course 5's sixteen lessons, in course order
#     /trading-risk-management/          course 6 home, "Trading Risk Management"
#     /trading-risk-management/<lesson>/ course 6's sixteen lessons, in course order
#     /backtesting-and-trading-systems/  course 7 home, "Backtesting and Trading Systems"
#     /backtesting-and-trading-systems/<lesson>/
#                                        course 7's sixteen lessons, in course order
#     /algorithmic-and-automated-trading/
#                                        course 8 home, "Algorithmic and Automated Trading"
#     /algorithmic-and-automated-trading/<lesson>/
#                                        course 8's sixteen lessons, in course order
#
# That is 128 HTML pages, and it is the COURSE TREE. Two further HTML pages are
# published under the path page -- the dated, real-data CAPSTONE and its slide
# deck (REAL_DATA_PAGES below) -- for 130 in all. The capstone is a worked
# example, not a ninth course: nothing about it may grow COURSES, and the path
# is still eight courses long everywhere a count appears.
#
# The document root publishes exactly eight further things, all non-HTML assets:
# one exchange schema per course that ships one, plus the capstone's dataset --
# declared separately in NON_HTML_ASSETS below.
#
# The trading path is COMPLETE at course 8. Every course it was ever going to
# hold is published, so there is no announced-but-unpublished entry anywhere in
# this file any more, and none may be re-added without a page behind it.
#
# Containerfile.release, .github/workflows/{ci,pages}.yml, release/contract.json
# (acceptance.checks) and scripts/smoke.py all assert the same mapping; changing
# one without the others is how a lesson silently stops being published.
#
# Course 1 was published at /market-structure-lab/ until the library became a
# library of PATHS: the old slug named the whole site, not the course, so the
# course took its own name. The old URLs are gone, there are no redirect stubs,
# and the same is true of the seven FLAT lesson URLs course 1 published before
# that. Neither may be re-added here: a path listed below is a path that must
# exist.
#
# LESSON ORDER IS THE COURSE SEQUENCE, not alphabetical order. It is declared
# once, here, and TestLessonChain walks the prev/next pager against it, so a
# course whose pager disagrees with its own syllabus fails rather than shipping.
SITE_INDEX = "/"

# The path page. It is NEITHER a course home NOR a lesson, and no test may
# classify it as either. It is two segments deep exactly like a lesson is
# (/paths/trading/ has the same shape as /options-trading/moneyness/), so any
# guard that infers "two segments means a lesson" would sweep it into the
# per-course suites and demand a lesson pager, an owning course home, and the
# course disclaimer -- none of which a path page has or should have. It is
# therefore declared on its own line here, and every per-course collection below
# is built by EXCLUDING it rather than by matching a URL shape.
PATH_PAGE = "/paths/trading/"

# The paths layer owns this first segment. A course may never claim it, or
# /paths/ would answer for a course home and vice versa.
PATHS_PREFIX = "/paths/"

COURSE_1_HOME = "/market-structure/"
COURSE_1_LESSONS = (
    "market-structure",
    "ranges-breakouts-liquidity",
    "multi-timeframe-market-structure",
    "pullbacks-entry-models",
    "invalidation-stops-risk-reward",
    "volume-relative-strength",
    "options-contract-selection",
)

COURSE_2_HOME = "/trade-setup-execution/"
COURSE_2_LESSONS = (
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

COURSE_3_HOME = "/options-trading/"
COURSE_3_LESSONS = (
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

COURSE_4_HOME = "/technical-indicators/"
COURSE_4_LESSONS = (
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

COURSE_5_HOME = "/volume-and-order-flow/"
COURSE_5_LESSONS = (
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

COURSE_6_HOME = "/trading-risk-management/"
COURSE_6_LESSONS = (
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

COURSE_7_HOME = "/backtesting-and-trading-systems/"
COURSE_7_LESSONS = (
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

COURSE_8_HOME = "/algorithmic-and-automated-trading/"
COURSE_8_LESSONS = (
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

# NOTE: course 6 ships a lesson slug "position-sizing" and so does course 2, and
# course 7 ships "position-sizing-and-portfolio-accounting". Slugs are only ever
# unique WITHIN a course -- they are resolved beneath their own course home, and
# the uniqueness assertion below is per course for exactly that reason.

# (course title, course home URL, lesson slugs in course order). The order of
# this tuple IS the order of the path: index 0 is course 1. TestPathPosition
# reads it that way, so a course inserted in the wrong place fails there.
COURSES = (
    ("Market Structure", COURSE_1_HOME, COURSE_1_LESSONS),
    ("Trade Setup and Execution", COURSE_2_HOME, COURSE_2_LESSONS),
    ("Options Trading", COURSE_3_HOME, COURSE_3_LESSONS),
    ("Technical Indicators", COURSE_4_HOME, COURSE_4_LESSONS),
    ("Volume and Order Flow", COURSE_5_HOME, COURSE_5_LESSONS),
    ("Trading Risk Management", COURSE_6_HOME, COURSE_6_LESSONS),
    ("Backtesting and Trading Systems", COURSE_7_HOME, COURSE_7_LESSONS),
    ("Algorithmic and Automated Trading", COURSE_8_HOME, COURSE_8_LESSONS),
)

# ---------------------------------------------------------------------------
# The second path: DISCRETE MATHEMATICS
# ---------------------------------------------------------------------------
# Eight courses, 106 lessons, published at /paths/discrete-math/ and at eight
# further top-level course homes. It is GENERATED: content/discrete_math/ holds
# the lessons as data and scripts/build_paths.py renders the pages, so
# the slugs below are a copy of a declaration that lives in the content package.
# TestGeneratedPathIsCurrent asserts the two agree, which is what stops this
# list drifting from the pages it claims to describe.
#
# No math course home may collide with a trading one, share a prefix with one,
# or take the /paths/ segment. That is asserted rather than assumed, in
# test_declared_url_space_is_the_index_the_path_pages_and_the_course_trees.
MATH_PATH_PAGE = "/paths/discrete-math/"

MATH_COURSE_1_HOME = "/logic-and-proof/"
MATH_COURSE_1_LESSONS = (
    "propositions-and-truth-values", "logical-connectives", "truth-tables",
    "conditional-statements", "logical-equivalence",
    "tautologies-and-satisfiability", "normal-forms-and-boolean-algebra",
    "predicates-and-quantifiers", "nested-quantifiers",
    "negating-quantified-statements", "rules-of-inference", "direct-proof",
    "contraposition-and-contradiction", "proof-by-cases-and-counterexample",
)

MATH_COURSE_2_HOME = "/sets-relations-functions/"
MATH_COURSE_2_LESSONS = (
    "sets-and-membership", "subsets-and-power-sets", "set-operations",
    "set-identities", "cartesian-products-and-tuples", "binary-relations",
    "properties-of-relations", "equivalence-relations-and-partitions",
    "partial-orders", "functions", "injective-surjective-bijective",
    "composition-and-inverses", "cardinality-and-countability",
    "the-pigeonhole-principle",
)

MATH_COURSE_3_HOME = "/induction-and-recursion/"
MATH_COURSE_3_LESSONS = (
    "the-well-ordering-principle", "mathematical-induction",
    "induction-with-sums-and-products",
    "induction-with-inequalities-and-divisibility", "strong-induction",
    "recursive-definitions", "structural-induction", "recursive-algorithms",
    "recurrence-relations", "solving-linear-recurrences",
    "divide-and-conquer-recurrences", "loop-invariants-and-correctness",
)

MATH_COURSE_4_HOME = "/combinatorics-and-counting/"
MATH_COURSE_4_LESSONS = (
    "sum-and-product-rules", "counting-with-restrictions", "permutations",
    "combinations", "binomial-coefficients", "the-binomial-theorem",
    "permutations-with-repetition", "combinations-with-repetition",
    "inclusion-exclusion", "derangements", "generalized-pigeonhole",
    "generating-functions", "combinatorial-proof", "choosing-a-counting-method",
)

MATH_COURSE_5_HOME = "/discrete-probability/"
MATH_COURSE_5_LESSONS = (
    "sample-spaces-and-events", "computing-probabilities", "probability-axioms",
    "conditional-probability", "independence", "bayes-theorem",
    "random-variables", "expected-value", "linearity-of-expectation",
    "variance", "binomial-distribution", "geometric-distribution",
)

MATH_COURSE_6_HOME = "/number-theory-and-cryptography/"
MATH_COURSE_6_LESSONS = (
    "divisibility-and-the-division-algorithm", "primes-and-factorisation",
    "the-sieve-of-eratosthenes", "greatest-common-divisor",
    "the-euclidean-algorithm", "bezout-and-modular-inverses",
    "modular-arithmetic", "modular-exponentiation", "linear-congruences",
    "chinese-remainder-theorem", "fermat-and-euler",
    "hashing-and-pseudorandom-numbers", "classical-ciphers", "rsa-encryption",
)

MATH_COURSE_7_HOME = "/graphs-and-trees/"
MATH_COURSE_7_LESSONS = (
    "graphs-and-graph-models", "degree-and-the-handshake-theorem",
    "graph-representations", "paths-and-connectivity", "graph-isomorphism",
    "bipartite-graphs", "euler-and-hamilton", "graph-traversal",
    "shortest-paths", "trees", "tree-traversals", "spanning-trees",
    "graph-colouring", "planar-graphs",
)

MATH_COURSE_8_HOME = "/algorithms-and-complexity/"
MATH_COURSE_8_LESSONS = (
    "algorithms-and-pseudocode", "correctness-and-termination",
    "growth-of-functions", "big-o-notation", "analysing-iterative-algorithms",
    "searching-and-sorting", "divide-and-conquer",
    "recursion-trees-and-amortised-analysis", "greedy-algorithms",
    "dynamic-programming", "complexity-classes",
    "decidability-and-the-halting-problem",
)

MATH_COURSES = (
    ("Logic and Proof", MATH_COURSE_1_HOME, MATH_COURSE_1_LESSONS),
    ("Sets, Relations, and Functions", MATH_COURSE_2_HOME, MATH_COURSE_2_LESSONS),
    ("Induction and Recursion", MATH_COURSE_3_HOME, MATH_COURSE_3_LESSONS),
    ("Combinatorics and Counting", MATH_COURSE_4_HOME, MATH_COURSE_4_LESSONS),
    ("Discrete Probability", MATH_COURSE_5_HOME, MATH_COURSE_5_LESSONS),
    ("Number Theory and Cryptography", MATH_COURSE_6_HOME, MATH_COURSE_6_LESSONS),
    ("Graphs and Trees", MATH_COURSE_7_HOME, MATH_COURSE_7_LESSONS),
    ("Algorithms and Complexity", MATH_COURSE_8_HOME, MATH_COURSE_8_LESSONS),
)

# Every course on the site, in path order, path by path. Any invariant that is
# about A COURSE rather than about a particular subject iterates this.

# ---------------------------------------------------------------------------
# The third path: ALGEBRA
# ---------------------------------------------------------------------------
# Eight courses, 105 lessons, published at /paths/algebra/ and at eight further
# top-level course homes. GENERATED, like the mathematics path:
# content/algebra/ holds the lessons as data and scripts/build_paths.py renders
# the pages, so the slugs below are a copy of a declaration that lives in the
# content package. TestGeneratedPathIsCurrent asserts the two agree.
#
# No algebra course home may collide with a trading or discrete mathematics
# one, share a prefix with one, or take the /paths/ segment. That is asserted
# rather than assumed, in
# test_declared_url_space_is_the_index_the_path_pages_and_the_course_trees.
ALGEBRA_PATH_PAGE = "/paths/algebra/"
SYSDESIGN_PATH_PAGE = "/paths/system-design/"
ALGO_PATH_PAGE = "/paths/algorithms/"
OR_PATH_PAGE = "/paths/operations-research/"
PHIL_PATH_PAGE = "/paths/philosophy/"

ALGEBRA_COURSE_1_HOME = "/algebra-foundations/"
ALGEBRA_COURSE_1_LESSONS = (
    "real-numbers-and-the-number-line", "order-of-operations",
    "algebraic-expressions-and-terms", "properties-of-the-real-numbers",
    "absolute-value", "integer-exponents", "scientific-notation",
    "roots-and-radicals", "rational-exponents", "the-distributive-law",
    "combining-like-terms", "evaluating-expressions",
    "translating-words-into-algebra",
)

ALGEBRA_COURSE_2_HOME = "/linear-equations-and-inequalities/"
ALGEBRA_COURSE_2_LESSONS = (
    "what-it-means-to-solve-an-equation", "one-and-two-step-equations",
    "variables-on-both-sides", "equations-with-fractions",
    "literal-equations-and-formulas", "identities-and-contradictions",
    "ratio-proportion-and-percent", "modelling-with-linear-equations",
    "linear-inequalities", "compound-inequalities",
    "absolute-value-equations", "absolute-value-inequalities",
    "interval-and-set-builder-notation",
)

ALGEBRA_COURSE_3_HOME = "/lines-functions-and-graphs/"
ALGEBRA_COURSE_3_LESSONS = (
    "the-coordinate-plane", "graphing-a-linear-equation", "slope",
    "slope-intercept-form", "point-slope-and-standard-form",
    "parallel-and-perpendicular-lines", "linear-inequalities-in-two-variables",
    "what-a-function-is", "function-notation", "domain-and-range", "piecewise-functions",
    "transformations-of-graphs", "composition-of-functions",
    "inverse-functions",
)

ALGEBRA_COURSE_4_HOME = "/polynomials-and-factoring/"
ALGEBRA_COURSE_4_LESSONS = (
    "polynomials-degree-and-standard-form",
    "adding-and-subtracting-polynomials", "multiplying-polynomials",
    "special-products", "factoring-out-the-greatest-common-factor",
    "factoring-by-grouping", "factoring-simple-trinomials", "the-ac-method",
    "factoring-special-forms", "polynomial-long-division",
    "synthetic-division-and-the-remainder-theorem",
    "the-factor-theorem-and-rational-roots",
    "graphs-of-polynomial-functions",
)

ALGEBRA_COURSE_5_HOME = "/rational-and-radical-expressions/"
ALGEBRA_COURSE_5_LESSONS = (
    "rational-expressions-and-their-domains",
    "simplifying-rational-expressions",
    "multiplying-and-dividing-rational-expressions",
    "adding-and-subtracting-rational-expressions", "complex-fractions",
    "solving-rational-equations", "graphs-and-asymptotes",
    "simplifying-radical-expressions", "operations-with-radicals",
    "rationalizing-denominators", "solving-radical-equations",
    "radical-functions-and-their-graphs",
)

ALGEBRA_COURSE_6_HOME = "/quadratics-and-complex-numbers/"
ALGEBRA_COURSE_6_LESSONS = (
    "quadratic-equations-and-the-zero-product-property",
    "solving-by-factoring", "the-square-root-property",
    "completing-the-square", "the-quadratic-formula", "the-discriminant",
    "complex-numbers", "operations-with-complex-numbers",
    "complex-roots-of-quadratics", "graphs-of-quadratic-functions",
    "vertex-form-and-the-axis-of-symmetry", "maximum-and-minimum-problems",
    "quadratic-inequalities", "equations-reducible-to-quadratic-form",
)

ALGEBRA_COURSE_7_HOME = "/exponential-and-logarithmic-functions/"
ALGEBRA_COURSE_7_LESSONS = (
    "exponential-functions", "growth-and-decay", "the-number-e",
    "what-a-logarithm-is", "logarithmic-functions-and-their-graphs",
    "the-laws-of-logarithms", "common-and-natural-logarithms",
    "change-of-base", "solving-exponential-equations",
    "solving-logarithmic-equations",
    "compound-interest-and-continuous-growth", "logarithmic-scales",
)

ALGEBRA_COURSE_8_HOME = "/systems-and-matrices/"
ALGEBRA_COURSE_8_LESSONS = (
    "systems-of-two-linear-equations", "solving-by-substitution",
    "solving-by-elimination", "systems-in-three-variables",
    "matrices-and-row-operations", "gaussian-elimination",
    "matrix-arithmetic", "determinants-and-cramers-rule",
    "inverse-matrices", "systems-of-inequalities-and-linear-programming",
)

ALGEBRA_COURSE_9_HOME = "/sequences-and-series/"
ALGEBRA_COURSE_9_LESSONS = (
    "sequences-and-recursion", "sigma-notation",
    "arithmetic-sequences-and-series", "geometric-sequences-and-series",
    "partial-sums-and-telescoping", "infinite-geometric-series",
    "repeating-decimals-as-series", "annuities-and-accumulated-payments",
    "pascals-triangle", "the-binomial-theorem",
    "the-general-term-of-an-expansion",
)

ALGEBRA_COURSES = (
    ("Foundations of Algebra", ALGEBRA_COURSE_1_HOME, ALGEBRA_COURSE_1_LESSONS),
    ("Linear Equations and Inequalities", ALGEBRA_COURSE_2_HOME, ALGEBRA_COURSE_2_LESSONS),
    ("Lines, Functions and Graphs", ALGEBRA_COURSE_3_HOME, ALGEBRA_COURSE_3_LESSONS),
    ("Polynomials and Factoring", ALGEBRA_COURSE_4_HOME, ALGEBRA_COURSE_4_LESSONS),
    ("Rational and Radical Expressions", ALGEBRA_COURSE_5_HOME, ALGEBRA_COURSE_5_LESSONS),
    ("Quadratics and Complex Numbers", ALGEBRA_COURSE_6_HOME, ALGEBRA_COURSE_6_LESSONS),
    ("Exponential and Logarithmic Functions", ALGEBRA_COURSE_7_HOME, ALGEBRA_COURSE_7_LESSONS),
    ("Systems and Matrices", ALGEBRA_COURSE_8_HOME, ALGEBRA_COURSE_8_LESSONS),
    ("Sequences and Series", ALGEBRA_COURSE_9_HOME, ALGEBRA_COURSE_9_LESSONS),
)

# The algebra path is complete too: eight courses, all published, nothing
# announced. Declared separately from the other two so that a future path
# arriving part-written cannot be smuggled in under a finished path's
# completeness.
ALGEBRA_PATH_COURSE_COUNT = 9
ALGEBRA_UPCOMING_COURSES = ()

# The System Design path: ten courses, all published. Generated from
# content/system_design/ so these cannot disagree with what is built.
SYSDESIGN_COURSE_1_HOME = "/capacity-estimation/"
SYSDESIGN_COURSE_1_LESSONS = (
    "orders-of-magnitude", "rates-and-the-day-in-seconds", "read-write-ratio",
    "storage-from-ingest-and-retention", "bandwidth-bits-and-overhead",
    "latency-numbers-on-a-log-scale", "peak-to-average",
    "from-request-cost-to-machine-count", "memory-and-the-working-set",
    "triangulating-an-estimate"
)
SYSDESIGN_COURSE_2_HOME = "/latency-and-the-tail/"
SYSDESIGN_COURSE_2_LESSONS = (
    "latency-is-not-throughput", "the-speed-of-light-floor",
    "round-trips-not-bytes", "serial-sums-parallel-maxes",
    "percentiles-from-a-sample", "tail-amplification-under-fan-out",
    "hedged-requests", "percentiles-do-not-add", "latency-budgets",
    "timeouts-and-retries-in-the-budget", "packet-loss-and-throughput"
)
SYSDESIGN_COURSE_3_HOME = "/queues-and-utilisation/"
SYSDESIGN_COURSE_3_LESSONS = (
    "arrival-rate-service-rate-utilisation", "littles-law-from-a-trace",
    "sizing-with-littles-law", "why-queues-form-below-full-utilisation",
    "memoryless-waiting", "poisson-arrivals-and-bursts", "the-mm1-queue",
    "the-knee", "variability-and-kingman", "many-servers-and-pooling",
    "bounded-queues-and-loss", "token-buckets-and-rate-limiting",
    "transient-overload-and-backlog"
)
SYSDESIGN_COURSE_4_HOME = "/caching-and-hit-rates/"
SYSDESIGN_COURSE_4_LESSONS = (
    "hit-rate-and-backend-load", "average-latency-under-a-cache",
    "popularity-is-skewed", "cache-size-and-hit-rate",
    "replacement-policies-on-a-trace", "ttl-and-staleness", "cache-stampedes",
    "write-policies", "multi-level-caches", "cdn-egress-and-origin-load"
)
SYSDESIGN_COURSE_5_HOME = "/availability-and-failure/"
SYSDESIGN_COURSE_5_LESSONS = (
    "nines-and-downtime", "mtbf-and-mttr", "chains-multiply",
    "redundancy-and-parallel-paths", "k-of-n-and-quorums",
    "correlated-failure", "error-budgets",
    "retries-and-request-amplification", "retry-storms", "backoff-and-jitter",
    "load-shedding-and-circuit-breakers", "replica-loss-and-durability",
    "shuffle-sharding"
)
SYSDESIGN_COURSE_6_HOME = "/replication-and-consistency/"
SYSDESIGN_COURSE_6_LESSONS = (
    "reads-scale-writes-do-not", "synchronous-writes-wait-for-the-slowest",
    "replication-lag-and-stale-reads", "quorums-overlap", "quorum-latency",
    "sloppy-quorums", "majorities-and-fault-tolerance",
    "randomised-election-timeouts", "lamport-clocks",
    "vector-clocks-and-concurrency", "physical-clocks-and-drift",
    "linearizability-by-enumeration", "conflict-resolution-counted"
)
SYSDESIGN_COURSE_7_HOME = "/partitioning-and-load-balancing/"
SYSDESIGN_COURSE_7_LESSONS = (
    "how-many-shards", "hash-partitioning-and-imbalance",
    "rehashing-when-n-changes", "consistent-hashing-and-virtual-nodes",
    "range-partitioning-and-hot-ranges", "hot-keys-and-salting", "stragglers",
    "the-power-of-two-choices", "scatter-gather-cost",
    "local-vs-global-secondary-indexes", "cross-shard-transactions",
    "rebalancing-cost"
)
SYSDESIGN_COURSE_8_HOME = "/storage-engines-and-indexes/"
SYSDESIGN_COURSE_8_LESSONS = (
    "sequential-vs-random-io", "the-height-of-a-b-tree",
    "hash-vs-tree-for-ranges", "the-write-cost-of-an-index",
    "write-amplification-in-lsm-trees", "bloom-filters", "the-rum-trade-off",
    "fsync-and-group-commit", "row-vs-column-storage",
    "working-set-and-the-page-cache", "rpo-and-rto"
)
SYSDESIGN_COURSE_9_HOME = "/scaling-laws-and-cost/"
SYSDESIGN_COURSE_9_LESSONS = (
    "amdahls-law", "the-universal-scalability-law",
    "batching-cost-and-latency", "vertical-vs-horizontal",
    "utilisation-and-waste", "reserved-vs-on-demand", "autoscaling-lag",
    "cost-per-request", "storage-tiers", "compress-or-not",
    "move-the-data-or-the-compute"
)
SYSDESIGN_COURSE_10_HOME = "/measuring-systems/"
SYSDESIGN_COURSE_10_LESSONS = (
    "slis-as-ratios", "percentiles-do-not-average",
    "histograms-and-bucket-error", "coordinated-omission", "scrape-intervals",
    "sampling-and-rare-events", "metric-cardinality",
    "how-long-to-run-a-load-test", "burn-rate-alerts",
    "threshold-alerts-and-false-alarms"
)

SYSDESIGN_COURSES = (
    ("Capacity Estimation", SYSDESIGN_COURSE_1_HOME, SYSDESIGN_COURSE_1_LESSONS),
    ("Latency and the Tail", SYSDESIGN_COURSE_2_HOME, SYSDESIGN_COURSE_2_LESSONS),
    ("Queues and Utilisation", SYSDESIGN_COURSE_3_HOME, SYSDESIGN_COURSE_3_LESSONS),
    ("Caching and Hit Rates", SYSDESIGN_COURSE_4_HOME, SYSDESIGN_COURSE_4_LESSONS),
    ("Availability and Failure", SYSDESIGN_COURSE_5_HOME, SYSDESIGN_COURSE_5_LESSONS),
    ("Replication and Consistency", SYSDESIGN_COURSE_6_HOME, SYSDESIGN_COURSE_6_LESSONS),
    ("Partitioning and Load Balancing", SYSDESIGN_COURSE_7_HOME, SYSDESIGN_COURSE_7_LESSONS),
    ("Storage Engines and Indexes", SYSDESIGN_COURSE_8_HOME, SYSDESIGN_COURSE_8_LESSONS),
    ("Scaling Laws and Cost", SYSDESIGN_COURSE_9_HOME, SYSDESIGN_COURSE_9_LESSONS),
    ("Measuring Systems", SYSDESIGN_COURSE_10_HOME, SYSDESIGN_COURSE_10_LESSONS),
)

SYSDESIGN_PATH_COURSE_COUNT = 10
SYSDESIGN_UPCOMING_COURSES = ()

# The Algorithms path: nine courses, all published. Generated from
# content/algorithms/ so these cannot disagree with what is built.
ALGO_COURSE_1_HOME = "/data-structures/"
ALGO_COURSE_1_LESSONS = (
    "arrays-linked-lists-and-the-cost-model",
    "stacks-queues-and-the-two-stack-queue",
    "priority-queues-and-binary-heaps", "building-a-heap-in-linear-time",
    "hashing-with-chaining", "open-addressing-and-linear-probing",
    "resizing-and-the-load-factor", "binary-search-trees",
    "the-shape-problem-and-random-bsts", "rotations-and-the-avl-invariant",
    "avl-insertion", "augmenting-a-tree", "union-find", "choosing-a-structure"
)
ALGO_COURSE_2_HOME = "/sorting-and-selection/"
ALGO_COURSE_2_LESSONS = (
    "what-a-sort-must-promise", "partitioning", "quicksort-and-its-worst-case",
    "randomised-quicksort", "heapsort", "counting-sort", "radix-sort",
    "bucket-sort-and-average-case-claims", "quickselect", "median-of-medians",
    "adversary-arguments", "k-way-merge-and-external-sorting"
)
ALGO_COURSE_3_HOME = "/graph-algorithms/"
ALGO_COURSE_3_LESSONS = (
    "depth-first-search-and-the-timestamps", "topological-order",
    "bridges-and-cut-vertices", "strongly-connected-components",
    "the-cut-property", "kruskals-algorithm", "prims-algorithm",
    "relaxation-and-dijkstras-schedule", "negative-weights-and-bellman-ford",
    "shortest-and-longest-paths-in-a-dag", "augmenting-paths",
    "max-flow-and-min-cut", "bipartite-matching"
)
ALGO_COURSE_4_HOME = "/greedy-and-matroids/"
ALGO_COURSE_4_LESSONS = (
    "greedy-rules-and-the-optimum", "the-exchange-argument",
    "interval-partitioning-and-the-depth", "huffman-codes",
    "why-huffman-is-optimal", "independence-systems-and-matroids",
    "greedy-for-every-weighting", "stable-matching-and-who-it-favours",
    "caching-and-the-offline-bound", "fractional-and-0-1-knapsack"
)
ALGO_COURSE_5_HOME = "/dynamic-programming/"
ALGO_COURSE_5_LESSONS = (
    "where-the-greedy-choice-fails", "overlapping-subproblems-and-the-memo",
    "the-fill-order-is-part-of-the-algorithm",
    "every-bracketing-and-the-one-the-table-found",
    "the-knapsack-table-and-what-each-cell-reads",
    "one-row-and-the-direction-of-the-loop",
    "edit-distance-and-performing-the-script",
    "the-tails-array-is-not-the-subsequence",
    "combinations-or-ordered-sequences", "dynamic-programming-on-a-tree",
    "won-and-lost-positions", "subsets-as-a-table-and-where-it-loses"
)
ALGO_COURSE_6_HOME = "/strings-and-pattern-matching/"
ALGO_COURSE_6_LESSONS = (
    "naive-matching-and-the-two-numbers", "where-the-simple-algorithm-wins",
    "the-text-built-to-reach-the-bound", "borders-and-the-failure-function",
    "the-amortised-bound-as-a-count", "the-matcher-as-a-machine",
    "shifting-by-more-than-one", "the-text-where-nothing-is-skipped",
    "a-rolling-hash-and-its-collisions", "choosing-a-modulus",
    "one-pass-for-every-word", "the-suffix-array-and-what-it-answers"
)
ALGO_COURSE_7_HOME = "/geometric-algorithms/"
ALGO_COURSE_7_LESSONS = (
    "the-orientation-test", "the-magnitude-where-doubles-lose-the-sign",
    "the-vertex-a-rounded-determinant-deletes",
    "the-convex-hull-and-its-definition",
    "three-answers-on-a-square-with-midpoints", "the-two-furthest-points",
    "do-two-segments-meet", "four-zero-signs-and-two-different-answers",
    "the-sweep-line-and-the-work-it-does-not-save",
    "the-doubled-area-and-what-its-sign-carries",
    "inside-by-parity-and-by-winding", "the-closest-pair-and-the-strip"
)
ALGO_COURSE_8_HOME = "/randomised-algorithms/"
ALGO_COURSE_8_LESSONS = (
    "uniform-sampling-and-the-shuffle-that-is-not",
    "the-cost-is-a-distribution", "from-an-expectation-to-a-probability",
    "balls-in-bins-and-the-birthday-bound", "universal-hashing",
    "the-probabilistic-method", "where-the-7m-8-argument-stops",
    "kargers-contraction", "repetition-and-the-probability-it-buys",
    "witnesses-liars-and-one-sided-error", "treaps", "skip-lists",
    "bloom-filters", "the-count-min-sketch"
)
ALGO_COURSE_9_HOME = "/intractability-and-approximation/"
ALGO_COURSE_9_LESSONS = (
    "decision-search-and-the-certificate", "a-reduction-is-a-construction",
    "what-the-solution-map-preserves", "one-structure-three-problems",
    "numbers-as-gadgets", "circuits-tours-and-the-chain",
    "a-bound-the-search-can-see", "parameterising-the-budget",
    "twice-a-matching", "the-hypothesis-doing-the-work",
    "charging-every-element", "accuracy-by-the-epsilon",
    "what-a-measurement-settles"
)

ALGO_COURSES = (
    ("Data Structures", ALGO_COURSE_1_HOME, ALGO_COURSE_1_LESSONS),
    ("Sorting and Selection", ALGO_COURSE_2_HOME, ALGO_COURSE_2_LESSONS),
    ("Graph Algorithms", ALGO_COURSE_3_HOME, ALGO_COURSE_3_LESSONS),
    ("Greedy Algorithms and Matroids",
     ALGO_COURSE_4_HOME, ALGO_COURSE_4_LESSONS),
    ("Dynamic Programming and Optimal Substructure",
     ALGO_COURSE_5_HOME, ALGO_COURSE_5_LESSONS),
    ("Strings and Pattern Matching",
     ALGO_COURSE_6_HOME, ALGO_COURSE_6_LESSONS),
    ("Geometric Algorithms", ALGO_COURSE_7_HOME, ALGO_COURSE_7_LESSONS),
    ("Randomised Algorithms", ALGO_COURSE_8_HOME, ALGO_COURSE_8_LESSONS),
    ("Intractability and Approximation",
     ALGO_COURSE_9_HOME, ALGO_COURSE_9_LESSONS),
)

ALGO_PATH_COURSE_COUNT = 9
ALGO_UPCOMING_COURSES = ()

# The Operations Research path: ten courses, all published. Generated from
# content/operations_research/ so these cannot disagree with what is built.
OR_COURSE_1_HOME = "/linear-programming-models/"
OR_COURSE_1_LESSONS = (
    "decision-variables-objective-and-constraints",
    "product-mix-and-resource-constraints",
    "covering-diet-and-minimisation-models", "blending-and-ratio-constraints",
    "multiperiod-planning-and-balance-constraints",
    "reformulations-that-keep-linearity",
    "goal-programming-and-deviation-variables",
    "standard-form-slack-and-surplus", "basic-solutions-and-corners",
    "convexity-and-why-a-local-optimum-is-global"
)
OR_COURSE_2_HOME = "/the-simplex-method/"
OR_COURSE_2_LESSONS = (
    "adjacent-corners-and-the-simplex-idea", "the-simplex-tableau",
    "the-ratio-test", "reduced-costs-and-the-optimality-test",
    "artificial-variables-and-two-phase-simplex",
    "unbounded-and-alternative-optima-in-the-tableau",
    "degeneracy-cycling-and-blands-rule", "the-tableau-as-a-matrix-product",
    "termination-and-the-klee-minty-cube"
)
OR_COURSE_3_HOME = "/duality-and-sensitivity-analysis/"
OR_COURSE_3_LESSONS = (
    "the-dual-problem", "weak-duality-and-certificates-of-optimality",
    "strong-duality-from-the-final-tableau", "complementary-slackness",
    "shadow-prices-and-right-hand-side-ranging",
    "objective-coefficient-ranging-and-reduced-costs",
    "pricing-a-new-activity-and-adding-a-constraint",
    "the-dual-simplex-method", "parametric-objectives-and-the-pareto-front",
    "zero-sum-games-and-the-minimax-theorem"
)
OR_COURSE_4_HOME = "/networks-flows-paths-and-assignments/"
OR_COURSE_4_LESSONS = (
    "arcs-capacities-and-conservation", "the-minimum-cost-flow-programme",
    "the-transportation-problem", "potentials-and-the-stepping-stone-cycle",
    "total-unimodularity-and-integer-corners", "the-assignment-problem",
    "project-networks-and-the-critical-path",
    "shortest-paths-and-node-potentials", "maximum-flow-and-minimum-cut",
    "bipartite-matching-and-halls-condition"
)
OR_COURSE_5_HOME = "/integer-programming/"
OR_COURSE_5_LESSONS = (
    "when-rounding-fails-the-lp-relaxation",
    "binary-variables-and-logical-constraints",
    "the-knapsack-and-set-covering-models",
    "fixed-charges-facility-location-and-big-m",
    "either-or-constraints-and-disjunctions", "branch-and-bound",
    "incumbents-bounds-and-the-optimality-gap",
    "cutting-planes-and-gomory-cuts", "the-travelling-salesman-problem"
)
OR_COURSE_6_HOME = "/scheduling/"
OR_COURSE_6_LESSONS = (
    "one-machine-and-six-objectives",
    "shortest-processing-time-and-the-adjacent-exchange",
    "smiths-rule-and-weighted-completion-time",
    "earliest-due-date-and-maximum-lateness",
    "minimising-the-number-of-late-jobs",
    "two-machines-in-series-and-johnsons-rule",
    "machines-in-parallel-and-the-lpt-bound",
    "the-job-shop-and-disjunctive-orientations",
    "crashing-a-project-and-the-time-cost-curve"
)
OR_COURSE_7_HOME = "/dynamic-programming-and-sequential-decisions/"
OR_COURSE_7_LESSONS = (
    "filling-the-table-from-the-end", "the-state-is-what-is-left",
    "wagner-whitin-and-the-order-intervals", "silver-meal-and-least-unit-cost",
    "the-stochastic-recursion", "folding-a-decision-tree-back",
    "thresholds-and-when-to-stop-looking", "the-secretary-problem-exactly",
    "value-iteration-and-the-fixed-point"
)
OR_COURSE_8_HOME = "/inventory-models/"
OR_COURSE_8_LESSONS = (
    "the-economic-order-quantity", "the-order-quantity-as-a-discriminant",
    "all-units-price-breaks", "production-runs-and-planned-backorders",
    "the-newsvendor-and-the-critical-ratio",
    "reorder-points-and-two-service-levels",
    "periodic-review-and-the-base-stock-level"
)
OR_COURSE_9_HOME = "/markov-chains-decisions-and-queues/"
OR_COURSE_9_LESSONS = (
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
)
OR_COURSE_10_HOME = "/simulation-and-variance-reduction/"
OR_COURSE_10_LESSONS = (
    "random-numbers-and-inverse-transform-sampling",
    "monte-carlo-and-the-standard-error", "how-sure-chebyshevs-bound",
    "discrete-event-simulation-of-a-queue",
    "warm-up-and-the-initial-transient", "common-random-numbers",
    "antithetic-variates", "control-variates",
    "importance-sampling-for-rare-events"
)

OR_COURSES = (
    ("Linear Programming Models", OR_COURSE_1_HOME, OR_COURSE_1_LESSONS),
    ("The Simplex Method", OR_COURSE_2_HOME, OR_COURSE_2_LESSONS),
    ("Duality and Sensitivity Analysis",
     OR_COURSE_3_HOME, OR_COURSE_3_LESSONS),
    ("Networks: Flows, Paths and Assignments",
     OR_COURSE_4_HOME, OR_COURSE_4_LESSONS),
    ("Integer Programming", OR_COURSE_5_HOME, OR_COURSE_5_LESSONS),
    ("Scheduling", OR_COURSE_6_HOME, OR_COURSE_6_LESSONS),
    ("Dynamic Programming and Sequential Decisions",
     OR_COURSE_7_HOME, OR_COURSE_7_LESSONS),
    ("Inventory Models", OR_COURSE_8_HOME, OR_COURSE_8_LESSONS),
    ("Markov Chains, Decisions and Queues",
     OR_COURSE_9_HOME, OR_COURSE_9_LESSONS),
    ("Simulation and Variance Reduction",
     OR_COURSE_10_HOME, OR_COURSE_10_LESSONS),
)

OR_PATH_COURSE_COUNT = 10
OR_UPCOMING_COURSES = ()

# The Philosophy path: ten courses, all published. Generated from
# content/philosophy/ so these cannot disagree with what is built.
PHIL_COURSE_1_HOME = "/arguments-and-validity/"
PHIL_COURSE_1_LESSONS = (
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
)
PHIL_COURSE_2_HOME = "/knowledge-and-evidence/"
PHIL_COURSE_2_LESSONS = (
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
)
PHIL_COURSE_3_HOME = "/science-induction-and-causation/"
PHIL_COURSE_3_LESSONS = (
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
)
PHIL_COURSE_4_HOME = "/decision-and-rationality/"
PHIL_COURSE_4_LESSONS = (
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
)
PHIL_COURSE_5_HOME = "/games-and-the-social-contract/"
PHIL_COURSE_5_LESSONS = (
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
)
PHIL_COURSE_6_HOME = "/ethics-and-welfare/"
PHIL_COURSE_6_LESSONS = (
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
)
PHIL_COURSE_7_HOME = "/justice-and-collective-choice/"
PHIL_COURSE_7_LESSONS = (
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
)
PHIL_COURSE_8_HOME = "/identity-modality-and-freedom/"
PHIL_COURSE_8_LESSONS = (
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
)
PHIL_COURSE_9_HOME = "/mind-language-and-meaning/"
PHIL_COURSE_9_LESSONS = (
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
)
PHIL_COURSE_10_HOME = "/paradoxes-and-their-exits/"
PHIL_COURSE_10_LESSONS = (
    "the-barber-and-the-anatomy-of-a-paradox",
    "the-liar",
    "zenos-dichotomy",
    "achilles-and-the-tortoise",
    "thomsons-lamp-and-supertasks",
    "the-two-envelopes",
    "sleeping-beauty",
    "monty-hall",
    "moores-paradox-and-what-cannot-be-believed",
)

PHIL_COURSES = (
    ("Arguments and Validity", PHIL_COURSE_1_HOME, PHIL_COURSE_1_LESSONS),
    ("Knowledge and Evidence", PHIL_COURSE_2_HOME, PHIL_COURSE_2_LESSONS),
    ("Science, Induction and Causation",
     PHIL_COURSE_3_HOME, PHIL_COURSE_3_LESSONS),
    ("Decision and Rationality", PHIL_COURSE_4_HOME, PHIL_COURSE_4_LESSONS),
    ("Games and the Social Contract",
     PHIL_COURSE_5_HOME, PHIL_COURSE_5_LESSONS),
    ("Ethics and the Arithmetic of Welfare",
     PHIL_COURSE_6_HOME, PHIL_COURSE_6_LESSONS),
    ("Justice and Collective Choice",
     PHIL_COURSE_7_HOME, PHIL_COURSE_7_LESSONS),
    ("Identity, Modality and Freedom",
     PHIL_COURSE_8_HOME, PHIL_COURSE_8_LESSONS),
    ("Mind, Language and Meaning", PHIL_COURSE_9_HOME, PHIL_COURSE_9_LESSONS),
    ("Paradoxes and Their Exits", PHIL_COURSE_10_HOME, PHIL_COURSE_10_LESSONS),
)

PHIL_PATH_COURSE_COUNT = 10
PHIL_UPCOMING_COURSES = ()


ENG_PATH_PAGE = "/paths/english/"

ENG_COURSE_1_HOME = "/tense-tables/"
ENG_COURSE_1_LESSONS = (
    "five-forms-and-the-whole-table",
    "scoring-a-rule-on-real-verbs",
    "when-the-last-letter-doubles",
    "how-ed-and-s-are-said",
)

ENG_COURSE_2_HOME = "/irregular-verbs/"
ENG_COURSE_2_LESSONS = (
    "the-verbs-that-break-the-rules",
    "six-patterns-not-one-hundred-and-eighty",
    "how-much-of-english-is-irregular",
)

ENG_COURSE_3_HOME = "/helping-verbs/"
ENG_COURSE_3_LESSONS = (
    "the-s-belongs-to-he-she-and-it",
    "after-a-modal-the-verb-is-bare",
    "have-is-two-words",
    "be-is-mostly-a-main-verb",
    "where-not-goes",
    "which-of-the-twelve-boxes-get-used",
)

ENG_COURSE_4_HOME = "/nouns-and-articles/"
ENG_COURSE_4_LESSONS = (
    "one-noun-two-nouns",
    "nouns-with-no-plural",
    "a-or-an-by-sound-not-by-letter",
    "the-before-the-only-one",
)

ENG_COURSE_5_HOME = "/word-order/"
ENG_COURSE_5_LESSONS = (
    "who-does-what-to-whom",
    "where-the-adverb-goes",
    "asking-a-question",
    "how-people-really-ask",
)

ENG_COURSE_6_HOME = "/small-words-and-comparisons/"
ENG_COURSE_6_LESSONS = (
    "in-on-at-for-time",
    "bigger-or-more-big",
    "happily-simply-truly",
    "give-it-up-not-give-up-it",
)

ENG_COURSE_7_HOME = "/spelling-to-sound/"
ENG_COURSE_7_LESSONS = (
    "c-and-g-before-e-i-and-y",
    "the-silent-e-and-the-vowels-name",
    "i-before-e-and-its-failure-rate",
    "letters-you-do-not-say",
    "tion-sion-and-ture",
)

ENG_COURSE_8_HOME = "/word-stress/"
ENG_COURSE_8_LESSONS = (
    "nouns-at-the-front-verbs-at-the-back",
    "endings-that-pull-the-stress",
    "endings-that-leave-it-alone",
    "the-flat-vowel",
)

ENG_COURSE_9_HOME = "/listening/"
ENG_COURSE_9_LESSONS = (
    "why-it-sounds-too-fast",
    "where-a-word-begins",
    "where-the-small-words-went",
    "why-words-run-together",
)

ENG_COURSE_10_HOME = "/vocabulary-and-reading/"
ENG_COURSE_10_LESSONS = (
    "how-much-of-a-page-you-know",
    "ten-words-are-a-quarter-of-the-page",
    "word-or-word-family",
)

ENG_COURSES = (
    ("Tense Tables", ENG_COURSE_1_HOME, ENG_COURSE_1_LESSONS),
    ("Irregular Verbs", ENG_COURSE_2_HOME, ENG_COURSE_2_LESSONS),
    ("Helping Verbs", ENG_COURSE_3_HOME, ENG_COURSE_3_LESSONS),
    ("Nouns and Articles", ENG_COURSE_4_HOME, ENG_COURSE_4_LESSONS),
    ("Word Order", ENG_COURSE_5_HOME, ENG_COURSE_5_LESSONS),
    ("Small Words and Comparisons", ENG_COURSE_6_HOME, ENG_COURSE_6_LESSONS),
    ("Spelling to Sound", ENG_COURSE_7_HOME, ENG_COURSE_7_LESSONS),
    ("Word Stress", ENG_COURSE_8_HOME, ENG_COURSE_8_LESSONS),
    ("Listening", ENG_COURSE_9_HOME, ENG_COURSE_9_LESSONS),
    ("Vocabulary and Reading", ENG_COURSE_10_HOME, ENG_COURSE_10_LESSONS),
)

ENG_PATH_COURSE_COUNT = 10
# Every course of this Subject is published; nothing is promised without a page.
ENG_UPCOMING_COURSES = ()


# The Differential Equations path: ten courses, all published. Generated from
# content/differential_equations/ so these cannot disagree with what is built.
DE_PATH_PAGE = "/paths/differential-equations/"

DE_COURSE_1_HOME = "/rates-of-change-and-the-derivative/"
DE_COURSE_1_LESSONS = (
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
)
DE_COURSE_2_HOME = "/accumulation-and-the-integral/"
DE_COURSE_2_LESSONS = (
    "total-change-from-a-rate",
    "left-and-right-sums",
    "refining-the-partition",
    "trapezoid-and-midpoint-rules",
    "the-antiderivative-and-the-fundamental-theorem",
    "the-constant-of-integration",
    "the-integral-sign-and-its-rules",
    "the-integral-of-one-over-t",
)
DE_COURSE_3_HOME = "/differential-equations-and-eulers-method/"
DE_COURSE_3_LESSONS = (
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
)
DE_COURSE_4_HOME = "/separable-equations-growth-and-decay/"
DE_COURSE_4_LESSONS = (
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
)
DE_COURSE_5_HOME = "/equilibria-stability-and-phase-lines/"
DE_COURSE_5_LESSONS = (
    "autonomous-equations",
    "the-phase-line",
    "stable-unstable-and-semistable",
    "linearisation-and-the-sign-of-f-prime",
    "long-run-behaviour-without-solving",
    "one-parameter-families",
    "bifurcation-diagrams",
    "sketching-solutions-from-the-phase-line",
)
DE_COURSE_6_HOME = "/first-order-linear-equations/"
DE_COURSE_6_LESSONS = (
    "the-standard-form",
    "constant-coefficients-and-the-steady-state",
    "the-integrating-factor",
    "homogeneous-plus-particular",
    "polynomial-forcing",
    "exponential-and-sinusoidal-forcing",
    "circuits-tanks-and-loans",
    "stiffness-when-the-step-is-too-big",
)
DE_COURSE_7_HOME = "/second-order-linear-equations/"
DE_COURSE_7_LESSONS = (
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
)
DE_COURSE_8_HOME = "/oscillators-damping-and-resonance/"
DE_COURSE_8_LESSONS = (
    "the-mass-spring-model",
    "amplitude-phase-and-period",
    "energy-and-the-phase-ellipse",
    "overdamped-critical-and-underdamped",
    "underdamped-motion-and-the-envelope",
    "critical-damping-and-design",
    "forced-oscillation",
    "resonance-and-beats",
    "damped-forcing-and-the-amplitude-curve",
)
DE_COURSE_9_HOME = "/systems-and-the-phase-plane/"
DE_COURSE_9_LESSONS = (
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
)
DE_COURSE_10_HOME = "/laplace-transforms/"
DE_COURSE_10_LESSONS = (
    "the-laplace-transform",
    "linearity-and-the-table",
    "the-transform-of-a-derivative",
    "solving-an-initial-value-problem",
    "partial-fractions-exactly",
    "the-transfer-function-and-its-poles",
    "the-unit-step-and-switched-forcing",
    "three-methods-one-equation",
)

DE_COURSES = (
    ("Rates of Change and the Derivative", DE_COURSE_1_HOME, DE_COURSE_1_LESSONS),
    ("Accumulation and the Integral", DE_COURSE_2_HOME, DE_COURSE_2_LESSONS),
    ("Differential Equations and Euler's Method",
     DE_COURSE_3_HOME, DE_COURSE_3_LESSONS),
    ("Separable Equations, Growth and Decay", DE_COURSE_4_HOME, DE_COURSE_4_LESSONS),
    ("Equilibria, Stability and Phase Lines", DE_COURSE_5_HOME, DE_COURSE_5_LESSONS),
    ("First-Order Linear Equations", DE_COURSE_6_HOME, DE_COURSE_6_LESSONS),
    ("Second-Order Linear Equations", DE_COURSE_7_HOME, DE_COURSE_7_LESSONS),
    ("Oscillators, Damping and Resonance", DE_COURSE_8_HOME, DE_COURSE_8_LESSONS),
    ("Systems and the Phase Plane", DE_COURSE_9_HOME, DE_COURSE_9_LESSONS),
    ("Laplace Transforms", DE_COURSE_10_HOME, DE_COURSE_10_LESSONS),
)

DE_PATH_COURSE_COUNT = 10
DE_UPCOMING_COURSES = ()

# The Capital path: fourteen courses, all published. Generated from
# content/capital/ so these cannot disagree with what is built.
CAP_PATH_PAGE = "/paths/capital/"

CAP_COURSE_1_HOME = "/capital-commodities-and-money/"
CAP_COURSE_1_LESSONS = (
    "the-two-factors-of-a-commodity",
    "the-twofold-character-of-labour",
    "the-form-of-value",
    "the-fetishism-of-commodities",
    "exchange",
    "money-as-measure-and-means-of-circulation",
    "hoards-and-means-of-payment",
    "world-money",
)
CAP_COURSE_2_HOME = "/capital-money-into-surplus-value/"
CAP_COURSE_2_LESSONS = (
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
)
CAP_COURSE_3_HOME = "/capital-relative-surplus-value/"
CAP_COURSE_3_LESSONS = (
    "the-concept-of-relative-surplus-value",
    "co-operation",
    "division-of-labour-and-manufacture",
    "machinery-and-the-value-it-transfers",
    "machinery-and-the-worker",
    "machinery-and-the-displaced-worker",
    "absolute-and-relative-surplus-value",
    "price-of-labour-power-and-surplus-value",
    "formulae-for-the-rate-of-surplus-value",
)
CAP_COURSE_4_HOME = "/capital-wages-and-accumulation/"
CAP_COURSE_4_LESSONS = (
    "value-of-labour-power-into-wages",
    "time-wages",
    "piece-wages",
    "national-differences-of-wages",
    "simple-reproduction",
    "surplus-value-into-capital",
    "accumulation-with-constant-composition",
    "the-reserve-army",
    "the-general-law-of-accumulation",
)
CAP_COURSE_5_HOME = "/capital-primitive-accumulation/"
CAP_COURSE_5_LESSONS = (
    "the-secret-of-primitive-accumulation",
    "expropriation-from-the-land",
    "bloody-legislation",
    "the-capitalist-farmer",
    "the-home-market",
    "the-industrial-capitalist",
    "the-historical-tendency",
    "the-modern-theory-of-colonisation",
)
CAP_COURSE_6_HOME = "/capital-circuits-of-capital/"
CAP_COURSE_6_LESSONS = (
    "the-circuit-of-money-capital",
    "the-circuit-of-productive-capital",
    "the-circuit-of-commodity-capital",
    "the-three-formulas-of-the-circuit",
    "the-time-of-circulation",
    "the-costs-of-circulation",
)
CAP_COURSE_7_HOME = "/capital-turnover-of-capital/"
CAP_COURSE_7_LESSONS = (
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
)
CAP_COURSE_8_HOME = "/capital-social-reproduction/"
CAP_COURSE_8_LESSONS = (
    "the-object-of-the-inquiry",
    "former-presentations",
    "simple-reproduction-the-three-exchanges",
    "simple-reproduction-fixed-capital-and-money",
    "accumulation-and-money",
    "extended-reproduction",
)
CAP_COURSE_9_HOME = "/capital-cost-price-and-profit/"
CAP_COURSE_9_LESSONS = (
    "cost-price-and-profit",
    "the-rate-of-profit",
    "rate-of-profit-and-rate-of-surplus-value",
    "turnover-and-the-rate-of-profit",
    "economy-in-constant-capital",
    "price-fluctuations-of-raw-materials",
    "supplementary-remarks-on-profit",
)
CAP_COURSE_10_HOME = "/capital-prices-of-production/"
CAP_COURSE_10_LESSONS = (
    "different-compositions-different-rates",
    "the-general-rate-of-profit",
    "market-value-and-surplus-profit",
    "wages-and-prices-of-production",
    "supplementary-remarks-on-prices",
    "the-law-as-such",
    "counteracting-influences",
    "internal-contradictions-of-the-law",
)
CAP_COURSE_11_HOME = "/capital-merchants-and-interest/"
CAP_COURSE_11_LESSONS = (
    "commercial-capital",
    "commercial-profit",
    "the-turnover-of-merchants-capital",
    "money-dealing-capital",
    "history-of-merchants-capital",
    "interest-bearing-capital",
    "the-rate-of-interest",
    "interest-and-profit-of-enterprise",
    "interest-bearing-capital-as-a-thing",
)
CAP_COURSE_12_HOME = "/capital-credit-and-fictitious-capital/"
CAP_COURSE_12_LESSONS = (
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
)
CAP_COURSE_13_HOME = "/capital-ground-rent/"
CAP_COURSE_13_LESSONS = (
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
)
CAP_COURSE_14_HOME = "/capital-revenues-and-their-sources/"
CAP_COURSE_14_LESSONS = (
    "the-trinity-formula",
    "analysis-of-the-process-of-production",
    "illusions-created-by-competition",
    "distribution-and-production-relations",
    "classes",
)

CAP_COURSES = (
    ("Commodities and Money", CAP_COURSE_1_HOME, CAP_COURSE_1_LESSONS),
    ("From Money to Surplus Value", CAP_COURSE_2_HOME, CAP_COURSE_2_LESSONS),
    ("Relative Surplus Value", CAP_COURSE_3_HOME, CAP_COURSE_3_LESSONS),
    ("Wages and Accumulation", CAP_COURSE_4_HOME, CAP_COURSE_4_LESSONS),
    ("So-Called Primitive Accumulation", CAP_COURSE_5_HOME, CAP_COURSE_5_LESSONS),
    ("The Circuits of Capital", CAP_COURSE_6_HOME, CAP_COURSE_6_LESSONS),
    ("The Turnover of Capital", CAP_COURSE_7_HOME, CAP_COURSE_7_LESSONS),
    ("Reproduction of the Social Capital", CAP_COURSE_8_HOME, CAP_COURSE_8_LESSONS),
    ("Cost Price and the Rate of Profit", CAP_COURSE_9_HOME, CAP_COURSE_9_LESSONS),
    ("Average Profit and Its Fall", CAP_COURSE_10_HOME, CAP_COURSE_10_LESSONS),
    ("Merchant's Capital and Interest", CAP_COURSE_11_HOME, CAP_COURSE_11_LESSONS),
    ("Credit and Fictitious Capital", CAP_COURSE_12_HOME, CAP_COURSE_12_LESSONS),
    ("Ground Rent", CAP_COURSE_13_HOME, CAP_COURSE_13_LESSONS),
    ("Revenues and Their Sources", CAP_COURSE_14_HOME, CAP_COURSE_14_LESSONS),
)

CAP_PATH_COURSE_COUNT = 14
CAP_UPCOMING_COURSES = ()

# The Phenomenology path: seven courses, all published. Generated from
# content/phenomenology/ so these cannot disagree with what is built.
PHEN_PATH_PAGE = "/paths/phenomenology/"

PHEN_COURSE_1_HOME = "/perception-what-phenomenology-is/"
PHEN_COURSE_1_LESSONS = (
    "description-not-explanation",
    "the-reduction-and-its-limit",
    "essences-and-existence",
    "intentionality-and-rationality",
)
PHEN_COURSE_2_HOME = "/perception-classical-prejudices/"
PHEN_COURSE_2_LESSONS = (
    "the-idea-of-pure-sensation",
    "the-constancy-hypothesis",
    "association-and-the-projection-of-memories",
    "attention-and-judgment",
    "the-phenomenal-field",
)
PHEN_COURSE_3_HOME = "/perception-the-lived-body/"
PHEN_COURSE_3_LESSONS = (
    "experience-and-objective-thought",
    "the-phantom-limb",
    "the-habitual-body",
    "the-permanence-of-ones-own-body",
    "the-body-schema",
    "schneider-concrete-and-abstract-movement",
    "the-intentional-arc",
    "habit-and-the-blind-mans-cane",
)
PHEN_COURSE_4_HOME = "/perception-the-expressive-body/"
PHEN_COURSE_4_LESSONS = (
    "the-body-as-a-work-of-art",
    "the-body-as-a-sexed-being",
    "speech-as-gesture",
    "the-spoken-word-and-thought",
)
PHEN_COURSE_5_HOME = "/perception-sensing-and-space/"
PHEN_COURSE_5_LESSONS = (
    "the-body-and-perception",
    "the-motor-physiognomy-of-colours",
    "the-anonymous-subject-of-sensing",
    "the-unity-of-the-senses",
    "up-and-down",
    "depth",
    "movement",
    "lived-space",
)
PHEN_COURSE_6_HOME = "/perception-things-world-and-others/"
PHEN_COURSE_6_LESSONS = (
    "size-and-shape-constancy",
    "colour-and-lighting",
    "the-thing-and-the-real",
    "the-natural-world",
    "hallucination",
    "the-cultural-world-and-others",
    "the-truth-of-solipsism",
)
PHEN_COURSE_7_HOME = "/perception-cogito-time-and-freedom/"
PHEN_COURSE_7_LESSONS = (
    "the-cogito-and-the-certainty-of-seeing",
    "the-triangle",
    "the-tacit-cogito",
    "time-is-not-in-things",
    "the-field-of-presence",
    "time-as-subject",
    "the-rock-and-the-project",
    "freedom-in-situation",
)

PHEN_COURSES = (
    ("What Phenomenology Is", PHEN_COURSE_1_HOME, PHEN_COURSE_1_LESSONS),
    ("Classical Prejudices", PHEN_COURSE_2_HOME, PHEN_COURSE_2_LESSONS),
    ("The Lived Body", PHEN_COURSE_3_HOME, PHEN_COURSE_3_LESSONS),
    ("The Expressive Body", PHEN_COURSE_4_HOME, PHEN_COURSE_4_LESSONS),
    ("Sensing and Space", PHEN_COURSE_5_HOME, PHEN_COURSE_5_LESSONS),
    ("Things, the World and Others", PHEN_COURSE_6_HOME, PHEN_COURSE_6_LESSONS),
    ("The Cogito, Time and Freedom", PHEN_COURSE_7_HOME, PHEN_COURSE_7_LESSONS),
)

PHEN_PATH_COURSE_COUNT = 7
PHEN_UPCOMING_COURSES = ()

# The Reading Faster path: eight courses, all published. Generated from
# content/reading/ so these cannot disagree with what is built.
READ_PATH_PAGE = "/paths/reading-faster/"

READ_COURSE_1_HOME = "/reading-measure-your-reading/"
READ_COURSE_1_LESSONS = (
    "words-per-minute",
    "comprehension-and-effective-rate",
    "one-reading-is-one-measurement",
    "typical-rates-and-reading-gears",
    "keeping-a-practice-log",
)
READ_COURSE_2_HOME = "/reading-guided-practice/"
READ_COURSE_2_LESSONS = (
    "reading-with-a-pacer",
    "choosing-a-target-pace",
    "the-daily-drill",
    "sprints-above-comfort",
    "repeated-reading-and-transfer",
)
READ_COURSE_3_HOME = "/reading-how-the-eyes-read/"
READ_COURSE_3_LESSONS = (
    "fixations-and-saccades",
    "the-perceptual-span",
    "looking-back",
    "fewer-needless-regressions",
    "the-speed-ceiling",
    "training-the-periphery",
)
READ_COURSE_4_HOME = "/reading-inner-voice-and-flashing-words/"
READ_COURSE_4_LESSONS = (
    "the-inner-voice",
    "silencing-the-inner-voice",
    "one-word-at-a-time",
    "reading-in-phrases",
    "rsvp-without-looking-back",
    "testing-a-speed-claim",
)
READ_COURSE_5_HOME = "/reading-skim-scan-and-preview/"
READ_COURSE_5_LESSONS = (
    "scanning-for-a-target",
    "skimming-for-gist",
    "what-skimming-costs",
    "previewing-before-reading",
    "inspectional-reading",
    "triaging-a-reading-list",
    "shifting-gears",
)
READ_COURSE_6_HOME = "/reading-words-knowledge-and-difficulty/"
READ_COURSE_6_LESSONS = (
    "your-rate-on-hard-text",
    "measuring-difficulty",
    "unknown-words-and-coverage",
    "what-you-already-know",
    "how-much-you-read",
)
READ_COURSE_7_HOME = "/reading-remembering-what-you-read/"
READ_COURSE_7_LESSONS = (
    "free-recall",
    "retrieval-beats-rereading",
    "spacing-your-reviews",
    "notes-in-your-own-words",
)
READ_COURSE_8_HOME = "/reading-your-training-plan/"
READ_COURSE_8_LESSONS = (
    "a-practice-week",
    "reading-your-curve",
    "plateaus-and-transfer",
    "the-full-battery",
)

READ_COURSES = (
    ("Measure Your Reading", READ_COURSE_1_HOME, READ_COURSE_1_LESSONS),
    ("Guided Practice", READ_COURSE_2_HOME, READ_COURSE_2_LESSONS),
    ("How the Eyes Read", READ_COURSE_3_HOME, READ_COURSE_3_LESSONS),
    ("The Inner Voice and Flashing Words", READ_COURSE_4_HOME, READ_COURSE_4_LESSONS),
    ("Skimming, Scanning and Previewing", READ_COURSE_5_HOME, READ_COURSE_5_LESSONS),
    ("Words, Knowledge and Difficulty", READ_COURSE_6_HOME, READ_COURSE_6_LESSONS),
    ("Remembering What You Read", READ_COURSE_7_HOME, READ_COURSE_7_LESSONS),
    ("Your Training Plan", READ_COURSE_8_HOME, READ_COURSE_8_LESSONS),
)

READ_PATH_COURSE_COUNT = 8
READ_UPCOMING_COURSES = ()

# The Code Complete path: seven courses, all published. Generated from
# content/code_complete/ so these cannot disagree with what is built.
CC_PATH_PAGE = "/paths/code-complete/"

CC_COURSE_1_HOME = "/code-complete-laying-the-foundation/"
CC_COURSE_1_LESSONS = (
    "construction-and-its-metaphors",
    "upstream-prerequisites",
    "key-construction-decisions",
)
CC_COURSE_2_HOME = "/code-complete-high-quality-code/"
CC_COURSE_2_LESSONS = (
    "design-challenges-and-complexity",
    "design-heuristics-and-information-hiding",
    "abstract-data-types-and-interfaces",
    "inheritance-containment-and-members",
    "reasons-to-create-a-routine",
    "routine-length-and-parameters",
    "assertions-and-error-handling",
    "exceptions-and-barricades",
    "the-pseudocode-programming-process",
)
CC_COURSE_3_HOME = "/code-complete-variables/"
CC_COURSE_3_LESSONS = (
    "declaring-and-initializing-variables",
    "scope-span-and-live-time",
    "the-power-of-variable-names",
    "integers-and-floating-point",
    "named-constants-and-other-types",
    "structures-pointers-and-global-data",
)
CC_COURSE_4_HOME = "/code-complete-statements/"
CC_COURSE_4_LESSONS = (
    "organizing-straight-line-code",
    "using-conditionals",
    "controlling-loops",
    "unusual-control-structures",
    "table-driven-methods",
    "boolean-expressions",
    "nesting-and-complexity",
)
CC_COURSE_5_HOME = "/code-complete-code-improvements/"
CC_COURSE_5_LESSONS = (
    "the-software-quality-landscape",
    "collaborative-construction",
    "structured-basis-testing",
    "boundaries-and-bad-data",
    "debugging-as-science",
    "refactoring-safely",
    "code-tuning-strategies",
    "code-tuning-techniques",
)
CC_COURSE_6_HOME = "/code-complete-system-considerations/"
CC_COURSE_6_LESSONS = (
    "how-program-size-affects-construction",
    "managing-construction",
    "integration-order",
    "programming-tools",
)
CC_COURSE_7_HOME = "/code-complete-software-craftsmanship/"
CC_COURSE_7_LESSONS = (
    "layout-and-style",
    "self-documenting-code",
    "personal-character",
    "themes-of-craftsmanship",
)

CC_COURSES = (
    ("Laying the Foundation", CC_COURSE_1_HOME, CC_COURSE_1_LESSONS),
    ("Creating High-Quality Code", CC_COURSE_2_HOME, CC_COURSE_2_LESSONS),
    ("Variables", CC_COURSE_3_HOME, CC_COURSE_3_LESSONS),
    ("Statements", CC_COURSE_4_HOME, CC_COURSE_4_LESSONS),
    ("Code Improvements", CC_COURSE_5_HOME, CC_COURSE_5_LESSONS),
    ("System Considerations", CC_COURSE_6_HOME, CC_COURSE_6_LESSONS),
    ("Software Craftsmanship", CC_COURSE_7_HOME, CC_COURSE_7_LESSONS),
)

CC_PATH_COURSE_COUNT = 7
CC_UPCOMING_COURSES = ()

# The Enterprise Application Patterns path: seven courses, all published.
# Generated from content/enterprise_patterns/ so these cannot disagree with
# what is built.
EAA_PATH_PAGE = "/paths/enterprise-patterns/"

EAA_COURSE_1_HOME = "/enterprise-patterns-layers-and-performance/"
EAA_COURSE_1_LESSONS = (
    "enterprise-applications",
    "performance-terms",
    "capacity-and-scalability",
    "layering",
    "layer-supertype-and-separated-interface",
)
EAA_COURSE_2_HOME = "/enterprise-patterns-domain-logic/"
EAA_COURSE_2_LESSONS = (
    "transaction-script",
    "domain-model",
    "table-module-and-making-a-choice",
    "service-layer",
    "value-object",
    "money",
    "special-case",
)
EAA_COURSE_3_HOME = "/enterprise-patterns-data-source/"
EAA_COURSE_3_LESSONS = (
    "gateways",
    "row-data-gateway-and-finders",
    "active-record",
    "data-mapper",
    "building-the-mapping",
    "database-connections",
)
EAA_COURSE_4_HOME = "/enterprise-patterns-objects-and-tables/"
EAA_COURSE_4_LESSONS = (
    "unit-of-work",
    "identity-map",
    "lazy-load",
    "identity-field-and-foreign-keys",
    "embedded-value-and-serialized-lob",
    "single-table-inheritance",
    "class-and-concrete-table-inheritance",
    "metadata-query-object-repository",
)
EAA_COURSE_5_HOME = "/enterprise-patterns-web-presentation/"
EAA_COURSE_5_LESSONS = (
    "model-view-controller",
    "page-controller",
    "front-controller",
    "template-and-transform-view",
    "two-step-view",
    "application-controller",
)
EAA_COURSE_6_HOME = "/enterprise-patterns-concurrency-and-session-state/"
EAA_COURSE_6_LESSONS = (
    "concurrency-problems",
    "optimistic-and-pessimistic-control",
    "transactions-and-isolation",
    "optimistic-offline-lock",
    "pessimistic-and-coarse-grained-locks",
    "the-value-of-statelessness",
    "session-state",
)
EAA_COURSE_7_HOME = "/enterprise-patterns-distribution/"
EAA_COURSE_7_LESSONS = (
    "distribution-strategies",
    "remote-facade",
    "data-transfer-object",
    "putting-it-all-together",
    "plugin-and-service-stub",
)

EAA_COURSES = (
    ("Layers and Performance", EAA_COURSE_1_HOME, EAA_COURSE_1_LESSONS),
    ("Organizing Domain Logic", EAA_COURSE_2_HOME, EAA_COURSE_2_LESSONS),
    ("Talking to the Database", EAA_COURSE_3_HOME, EAA_COURSE_3_LESSONS),
    ("Objects and Tables", EAA_COURSE_4_HOME, EAA_COURSE_4_LESSONS),
    ("Web Presentation", EAA_COURSE_5_HOME, EAA_COURSE_5_LESSONS),
    ("Concurrency and Session State", EAA_COURSE_6_HOME, EAA_COURSE_6_LESSONS),
    ("Distribution and Putting It Together", EAA_COURSE_7_HOME, EAA_COURSE_7_LESSONS),
)

EAA_PATH_COURSE_COUNT = 7
EAA_UPCOMING_COURSES = ()

# The Introduction to Algorithms path: eight courses, all published.
# Generated from content/intro_algorithms/ so these cannot disagree with
# what is built.
ITA_PATH_PAGE = "/paths/intro-algorithms/"

ITA_COURSE_1_HOME = "/intro-algorithms-foundations/"
ITA_COURSE_1_LESSONS = (
    "algorithms-as-a-technology",
    "insertion-sort-and-loop-invariants",
    "analyzing-insertion-sort",
    "merge-sort-and-divide-and-conquer",
    "asymptotic-notation",
    "the-maximum-subarray-problem-and-strassen",
    "solving-recurrences",
    "the-hiring-problem-and-randomized-algorithms",
)
ITA_COURSE_2_HOME = "/intro-algorithms-sorting/"
ITA_COURSE_2_LESSONS = (
    "heaps",
    "heapsort-and-priority-queues",
    "quicksort",
    "analysis-of-randomized-quicksort",
    "lower-bounds-and-counting-sort",
    "radix-sort-and-bucket-sort",
    "medians-and-order-statistics",
)
ITA_COURSE_3_HOME = "/intro-algorithms-data-structures/"
ITA_COURSE_3_LESSONS = (
    "stacks-queues-and-linked-lists",
    "hash-tables",
    "hash-functions",
    "open-addressing",
    "binary-search-trees",
    "red-black-trees",
    "red-black-insertion-and-deletion",
    "augmenting-data-structures",
)
ITA_COURSE_4_HOME = "/intro-algorithms-design-techniques/"
ITA_COURSE_4_LESSONS = (
    "rod-cutting",
    "matrix-chain-multiplication",
    "elements-of-dynamic-programming",
    "longest-common-subsequence",
    "optimal-binary-search-trees",
    "activity-selection-and-the-greedy-strategy",
    "huffman-codes",
    "matroids-and-greedy-methods",
    "amortized-analysis",
)
ITA_COURSE_5_HOME = "/intro-algorithms-advanced-structures/"
ITA_COURSE_5_LESSONS = (
    "b-trees",
    "fibonacci-heaps",
    "decrease-key-and-the-degree-bound",
    "van-emde-boas-trees",
    "disjoint-sets",
)
ITA_COURSE_6_HOME = "/intro-algorithms-graphs/"
ITA_COURSE_6_LESSONS = (
    "breadth-first-search",
    "depth-first-search",
    "topological-sort-and-strong-components",
    "minimum-spanning-trees",
    "bellman-ford-and-dag-shortest-paths",
    "dijkstra-and-difference-constraints",
    "all-pairs-shortest-paths",
    "maximum-flow",
    "maximum-bipartite-matching",
)
ITA_COURSE_7_HOME = "/intro-algorithms-algebraic-topics/"
ITA_COURSE_7_LESSONS = (
    "multithreaded-algorithms",
    "solving-linear-systems",
    "linear-programming-and-the-simplex-algorithm",
    "duality-and-the-initial-solution",
    "polynomials-and-the-fft",
    "number-theoretic-algorithms",
    "rsa-and-primality-testing",
)
ITA_COURSE_8_HOME = "/intro-algorithms-strings-geometry-hardness/"
ITA_COURSE_8_LESSONS = (
    "naive-and-rabin-karp-matching",
    "automata-and-knuth-morris-pratt",
    "line-segment-properties",
    "convex-hull-and-closest-pair",
    "polynomial-time-and-verification",
    "np-completeness-and-reductions",
    "vertex-cover-and-tsp-approximation",
    "set-cover-randomization-and-subset-sum",
)

ITA_COURSES = (
    ("Foundations", ITA_COURSE_1_HOME, ITA_COURSE_1_LESSONS),
    ("Sorting and Order Statistics", ITA_COURSE_2_HOME, ITA_COURSE_2_LESSONS),
    ("Data Structures", ITA_COURSE_3_HOME, ITA_COURSE_3_LESSONS),
    ("Advanced Design and Analysis Techniques", ITA_COURSE_4_HOME, ITA_COURSE_4_LESSONS),
    ("Advanced Data Structures", ITA_COURSE_5_HOME, ITA_COURSE_5_LESSONS),
    ("Graph Algorithms", ITA_COURSE_6_HOME, ITA_COURSE_6_LESSONS),
    ("Parallel, Matrix, Linear and Number Algorithms", ITA_COURSE_7_HOME, ITA_COURSE_7_LESSONS),
    ("Strings, Geometry and Hardness", ITA_COURSE_8_HOME, ITA_COURSE_8_LESSONS),
)

ITA_PATH_COURSE_COUNT = 8
ITA_UPCOMING_COURSES = ()

# The Domain-Driven Design path: nine courses, all published.
# Generated from content/domain_driven_design/ so these cannot disagree with
# what is built.
DDD_PATH_PAGE = "/paths/domain-driven-design/"

DDD_COURSE_1_HOME = "/ddd-putting-the-model-to-work/"
DDD_COURSE_1_LESSONS = (
    "crunching-knowledge",
    "knowledge-rich-design-and-deep-models",
    "ubiquitous-language",
    "documents-and-explanatory-models",
    "model-driven-design-and-hands-on-modelers",
)
DDD_COURSE_2_HOME = "/ddd-building-blocks/"
DDD_COURSE_2_LESSONS = (
    "layered-architecture",
    "the-smart-ui-anti-pattern",
    "associations",
    "entities",
    "value-objects",
    "services",
    "modules-and-modeling-paradigms",
)
DDD_COURSE_3_HOME = "/ddd-life-cycle/"
DDD_COURSE_3_LESSONS = (
    "aggregates",
    "aggregate-invariants-and-locking",
    "factories",
    "repositories",
    "an-extended-example",
    "refactoring-the-example-and-modules",
)
DDD_COURSE_4_HOME = "/ddd-implicit-concepts/"
DDD_COURSE_4_LESSONS = (
    "breakthrough",
    "digging-out-concepts",
    "constraints-and-processes",
    "specification",
    "applying-specification",
)
DDD_COURSE_5_HOME = "/ddd-supple-design/"
DDD_COURSE_5_LESSONS = (
    "intention-revealing-interfaces",
    "side-effect-free-functions",
    "assertions",
    "conceptual-contours",
    "standalone-classes-and-closure",
    "declarative-design",
    "angles-of-attack",
)
DDD_COURSE_6_HOME = "/ddd-patterns-and-refactoring/"
DDD_COURSE_6_LESSONS = (
    "analysis-patterns",
    "posting-rules",
    "strategy-and-composite",
    "refactoring-toward-deeper-insight",
)
DDD_COURSE_7_HOME = "/ddd-model-integrity/"
DDD_COURSE_7_LESSONS = (
    "bounded-context",
    "continuous-integration",
    "context-map",
    "shared-kernel-and-customer-supplier",
    "conformist-and-anticorruption-layer",
    "separate-ways-open-host-and-published-language",
    "unifying-an-elephant",
    "transformations",
)
DDD_COURSE_8_HOME = "/ddd-distillation/"
DDD_COURSE_8_LESSONS = (
    "core-domain",
    "generic-subdomains",
    "domain-vision-statement-and-highlighted-core",
    "cohesive-mechanisms",
    "segregated-and-abstract-core",
)
DDD_COURSE_9_HOME = "/ddd-large-scale-structure/"
DDD_COURSE_9_LESSONS = (
    "evolving-order-and-system-metaphor",
    "responsibility-layers",
    "knowledge-level",
    "pluggable-component-framework",
    "bringing-the-strategy-together",
    "who-sets-the-strategy",
)

DDD_COURSES = (
    ("Putting the Domain Model to Work", DDD_COURSE_1_HOME, DDD_COURSE_1_LESSONS),
    ("The Building Blocks of a Model-Driven Design", DDD_COURSE_2_HOME, DDD_COURSE_2_LESSONS),
    ("The Life Cycle of a Domain Object", DDD_COURSE_3_HOME, DDD_COURSE_3_LESSONS),
    ("Breakthroughs and Implicit Concepts", DDD_COURSE_4_HOME, DDD_COURSE_4_LESSONS),
    ("Supple Design", DDD_COURSE_5_HOME, DDD_COURSE_5_LESSONS),
    ("Analysis Patterns, Design Patterns and Refactoring", DDD_COURSE_6_HOME, DDD_COURSE_6_LESSONS),
    ("Maintaining Model Integrity", DDD_COURSE_7_HOME, DDD_COURSE_7_LESSONS),
    ("Distillation", DDD_COURSE_8_HOME, DDD_COURSE_8_LESSONS),
    ("Large-Scale Structure and Strategy", DDD_COURSE_9_HOME, DDD_COURSE_9_LESSONS),
)

DDD_PATH_COURSE_COUNT = 9
DDD_UPCOMING_COURSES = ()

# The Design Patterns path: six courses, all published.
# Generated from content/design_patterns/ so these cannot disagree with
# what is built.
GOF_PATH_PAGE = "/paths/design-patterns/"

GOF_COURSE_1_HOME = "/gof-introduction/"
GOF_COURSE_1_LESSONS = (
    "what-is-a-design-pattern",
    "describing-and-organizing-the-catalog",
    "objects-interfaces-and-implementations",
    "inheritance-versus-composition",
    "designing-for-change",
    "selecting-and-using-a-pattern",
)
GOF_COURSE_2_HOME = "/gof-document-editor/"
GOF_COURSE_2_LESSONS = (
    "document-structure",
    "formatting",
    "embellishing-the-interface",
    "look-and-feel",
    "window-systems",
    "user-operations",
    "spelling-and-hyphenation",
)
GOF_COURSE_3_HOME = "/gof-creational/"
GOF_COURSE_3_LESSONS = (
    "abstract-factory",
    "builder",
    "factory-method",
    "prototype",
    "singleton",
    "creational-discussion",
)
GOF_COURSE_4_HOME = "/gof-structural/"
GOF_COURSE_4_LESSONS = (
    "adapter",
    "bridge",
    "composite",
    "decorator",
    "facade",
    "flyweight",
    "proxy",
    "structural-discussion",
)
GOF_COURSE_5_HOME = "/gof-behavioral-requests/"
GOF_COURSE_5_LESSONS = (
    "chain-of-responsibility",
    "command",
    "interpreter",
    "iterator",
    "mediator",
    "memento",
)
GOF_COURSE_6_HOME = "/gof-behavioral-objects/"
GOF_COURSE_6_LESSONS = (
    "observer",
    "state",
    "strategy",
    "template-method",
    "visitor",
    "behavioral-discussion",
    "conclusion",
)

GOF_COURSES = (
    ("What Design Patterns Are", GOF_COURSE_1_HOME, GOF_COURSE_1_LESSONS),
    ("A Case Study: Designing a Document Editor", GOF_COURSE_2_HOME, GOF_COURSE_2_LESSONS),
    ("Creational Patterns", GOF_COURSE_3_HOME, GOF_COURSE_3_LESSONS),
    ("Structural Patterns", GOF_COURSE_4_HOME, GOF_COURSE_4_LESSONS),
    ("Behavioral Patterns I: Requests, Languages and Traversal", GOF_COURSE_5_HOME, GOF_COURSE_5_LESSONS),
    ("Behavioral Patterns II: Notification, State and Algorithms, and the Conclusion", GOF_COURSE_6_HOME, GOF_COURSE_6_LESSONS),
)

GOF_PATH_COURSE_COUNT = 6
GOF_UPCOMING_COURSES = ()

# The Accelerate path: eight courses, all published.
# Generated from content/accelerate/ so these cannot disagree with
# what is built.
ACC_PATH_PAGE = "/paths/accelerate/"

ACC_COURSE_1_HOME = "/accelerate-measuring-performance/"
ACC_COURSE_1_LESSONS = (
    "capabilities-not-maturity",
    "the-flaws-in-previous-measures",
    "the-four-measures",
    "high-medium-and-low-performers",
    "delivery-and-organizational-performance",
)
ACC_COURSE_2_HOME = "/accelerate-culture/"
ACC_COURSE_2_LESSONS = (
    "modeling-culture",
    "likert-type-questions",
    "what-westrum-culture-predicts",
    "how-do-we-change-culture",
)
ACC_COURSE_3_HOME = "/accelerate-technical-practices/"
ACC_COURSE_3_LESSONS = (
    "what-is-continuous-delivery",
    "the-impact-of-continuous-delivery",
    "version-control-and-test-automation",
    "trunk-based-development",
    "deployability-and-testability",
    "loosely-coupled-architecture-enables-scaling",
    "tools-and-architects",
)
ACC_COURSE_4_HOME = "/accelerate-lean-management/"
ACC_COURSE_4_LESSONS = (
    "shifting-left-on-security",
    "lean-management-practices",
    "lightweight-change-management",
    "lean-product-development",
    "team-experimentation-and-product-management",
)
ACC_COURSE_5_HOME = "/accelerate-people/"
ACC_COURSE_5_LESSONS = (
    "deployment-pain",
    "burnout",
    "employee-loyalty-and-nps",
    "identity-and-job-satisfaction",
    "diversity-in-tech",
    "transformational-leadership",
    "the-role-of-managers",
)
ACC_COURSE_6_HOME = "/accelerate-the-science/"
ACC_COURSE_6_LESSONS = (
    "primary-secondary-qualitative-quantitative",
    "descriptive-and-exploratory-analysis",
    "inferential-predictive-analysis",
    "classification-analysis",
    "latent-constructs",
    "several-views-and-rogue-data",
    "latent-constructs-and-system-data",
)
ACC_COURSE_7_HOME = "/accelerate-surveys-and-data/"
ACC_COURSE_7_LESSONS = (
    "surveys-collect-data-quickly",
    "you-can-trust-survey-data",
    "the-data-for-the-project",
    "tests-for-bias",
    "tests-of-the-measurement-model",
    "tests-for-relationships-and-classification",
)
ACC_COURSE_8_HOME = "/accelerate-transformation/"
ACC_COURSE_8_LESSONS = (
    "a-high-performing-management-framework",
    "stand-ups-catchball-and-kata",
    "transforming-leadership-and-team-practices",
    "conclusion",
    "capabilities-and-the-stats",
)

ACC_COURSES = (
    ("Accelerate and Measuring Performance", ACC_COURSE_1_HOME, ACC_COURSE_1_LESSONS),
    ("Measuring and Changing Culture", ACC_COURSE_2_HOME, ACC_COURSE_2_LESSONS),
    ("Technical Practices and Architecture", ACC_COURSE_3_HOME, ACC_COURSE_3_LESSONS),
    ("Security, Lean Management and Product Development", ACC_COURSE_4_HOME, ACC_COURSE_4_LESSONS),
    ("Sustainable Work, Satisfaction and Leadership", ACC_COURSE_5_HOME, ACC_COURSE_5_LESSONS),
    ("The Science Behind the Book", ACC_COURSE_6_HOME, ACC_COURSE_6_LESSONS),
    ("Surveys, Data and Statistical Methods", ACC_COURSE_7_HOME, ACC_COURSE_7_LESSONS),
    ("Transformation", ACC_COURSE_8_HOME, ACC_COURSE_8_LESSONS),
)

ACC_PATH_COURSE_COUNT = 8
ACC_UPCOMING_COURSES = ()

# The Wealth of Nations path: thirteen courses, all published.
# Generated from content/wealth_of_nations/ so these cannot disagree with
# what is built.
WON_PATH_PAGE = "/paths/wealth-of-nations/"

WON_COURSE_1_HOME = "/wealth-division-of-labour/"
WON_COURSE_1_LESSONS = (
    "the-annual-labour-of-every-nation",
    "the-pin-factory",
    "the-propensity-to-truck-and-barter",
    "the-extent-of-the-market",
)
WON_COURSE_2_HOME = "/wealth-money-and-measure/"
WON_COURSE_2_LESSONS = (
    "the-origin-and-use-of-money",
    "labour-the-real-measure",
    "corn-rents-and-money-rents",
    "gold-silver-and-copper-coin",
)
WON_COURSE_3_HOME = "/wealth-component-parts-of-price/"
WON_COURSE_3_LESSONS = (
    "wages-profit-and-rent",
    "natural-and-market-price",
    "monopoly-and-the-natural-price",
)
WON_COURSE_4_HOME = "/wealth-wages-and-profits/"
WON_COURSE_4_LESSONS = (
    "the-masters-and-the-workmen",
    "the-funds-destined-for-maintaining-labour",
    "the-liberal-reward-of-labour",
    "the-profits-of-stock",
    "high-profits-raise-prices",
)
WON_COURSE_5_HOME = "/wealth-different-employments/"
WON_COURSE_5_LESSONS = (
    "the-five-circumstances",
    "the-lottery-of-the-professions",
    "the-apothecary-and-the-grocer",
    "apprenticeship-and-corporations",
    "the-law-of-settlements",
)
WON_COURSE_6_HOME = "/wealth-rent-of-land/"
WON_COURSE_6_LESSONS = (
    "rent-as-a-monopoly-price",
    "produce-which-always-affords-rent",
    "produce-which-sometimes-affords-rent",
    "the-value-of-silver-over-four-centuries",
    "silver-from-america",
    "improvement-and-the-three-orders",
)
WON_COURSE_7_HOME = "/wealth-stock-and-money/"
WON_COURSE_7_LESSONS = (
    "stock-must-be-accumulated-first",
    "fixed-and-circulating-capital",
    "gross-and-net-revenue",
    "paper-money-and-the-scottish-banks",
    "drawing-and-redrawing",
)
WON_COURSE_8_HOME = "/wealth-accumulation/"
WON_COURSE_8_LESSONS = (
    "productive-and-unproductive-labour",
    "parsimony-and-the-prodigal",
    "stock-lent-at-interest",
    "the-four-ways-of-employing-capital",
    "home-foreign-and-carrying-trade",
)
WON_COURSE_9_HOME = "/wealth-progress-of-opulence/"
WON_COURSE_9_LESSONS = (
    "the-natural-progress-of-opulence",
    "primogeniture-entails-and-tenants",
    "the-rise-of-towns",
    "how-commerce-improved-the-country",
)
WON_COURSE_10_HOME = "/wealth-mercantile-system/"
WON_COURSE_10_LESSONS = (
    "wealth-does-not-consist-in-money",
    "the-invisible-hand",
    "the-balance-of-trade-and-banks-of-deposit",
    "drawbacks",
    "bounties-and-the-corn-trade",
    "treaties-of-commerce",
)
WON_COURSE_11_HOME = "/wealth-colonies-and-agricultural-systems/"
WON_COURSE_11_LESSONS = (
    "motives-for-new-colonies",
    "the-prosperity-of-new-colonies",
    "the-monopoly-of-the-colony-trade",
    "the-conclusion-of-the-mercantile-system",
    "the-agricultural-systems",
)
WON_COURSE_12_HOME = "/wealth-expenses-of-the-sovereign/"
WON_COURSE_12_LESSONS = (
    "the-expense-of-defence",
    "the-expense-of-justice",
    "public-works-and-tolls",
    "trading-companies",
    "the-education-of-youth",
    "the-instruction-of-people-of-all-ages",
)
WON_COURSE_13_HOME = "/wealth-taxes-and-public-debts/"
WON_COURSE_13_LESSONS = (
    "the-funds-of-the-sovereign",
    "the-four-maxims-of-taxation",
    "taxes-upon-rent-and-profit",
    "taxes-upon-wages",
    "taxes-upon-consumable-commodities",
    "public-debts",
    "the-debasement-of-the-coin",
)

WON_COURSES = (
    ("The Division of Labour", WON_COURSE_1_HOME, WON_COURSE_1_LESSONS),
    ("Money and the Measure of Value", WON_COURSE_2_HOME, WON_COURSE_2_LESSONS),
    ("The Component Parts of Price", WON_COURSE_3_HOME, WON_COURSE_3_LESSONS),
    ("Wages and Profits", WON_COURSE_4_HOME, WON_COURSE_4_LESSONS),
    ("Wages and Profit in Different Employments", WON_COURSE_5_HOME, WON_COURSE_5_LESSONS),
    ("The Rent of Land", WON_COURSE_6_HOME, WON_COURSE_6_LESSONS),
    ("Stock, Money and Banks", WON_COURSE_7_HOME, WON_COURSE_7_LESSONS),
    ("Accumulation and the Employments of Capital", WON_COURSE_8_HOME, WON_COURSE_8_LESSONS),
    ("The Progress of Opulence", WON_COURSE_9_HOME, WON_COURSE_9_LESSONS),
    ("The Mercantile System", WON_COURSE_10_HOME, WON_COURSE_10_LESSONS),
    ("Colonies and the Agricultural Systems", WON_COURSE_11_HOME, WON_COURSE_11_LESSONS),
    ("The Expenses of the Sovereign", WON_COURSE_12_HOME, WON_COURSE_12_LESSONS),
    ("Taxes and Public Debts", WON_COURSE_13_HOME, WON_COURSE_13_LESSONS),
)

WON_PATH_COURSE_COUNT = 13
WON_UPCOMING_COURSES = ()

# The Leviathan path: nine courses, all published.
# Generated from content/leviathan/ so these cannot disagree with
# what is built.
LEV_PATH_PAGE = "/paths/leviathan/"

LEV_COURSE_1_HOME = "/leviathan-sense-and-speech/"
LEV_COURSE_1_LESSONS = (
    "the-artificial-man",
    "sense-and-imagination",
    "the-train-of-imaginations",
    "speech-and-names",
    "truth-and-definitions",
)
LEV_COURSE_2_HOME = "/leviathan-reason-and-passions/"
LEV_COURSE_2_LESSONS = (
    "reason-is-reckoning",
    "absurdity-and-science",
    "the-passions",
    "deliberation-and-will",
    "discourse-belief-and-faith",
    "wit-and-madness",
    "the-subjects-of-knowledge",
)
LEV_COURSE_3_HOME = "/leviathan-power-manners-religion/"
LEV_COURSE_3_LESSONS = (
    "power-and-worth",
    "honour-and-dignity",
    "a-restless-desire-of-power",
    "the-seeds-of-religion",
    "religion-and-policy",
)
LEV_COURSE_4_HOME = "/leviathan-natural-condition/"
LEV_COURSE_4_LESSONS = (
    "equality-of-ability",
    "the-war-of-every-man",
    "right-and-law-of-nature",
    "contracts-and-covenants",
    "covenants-and-the-sword",
    "justice-and-the-fool",
    "the-other-laws-of-nature",
)
LEV_COURSE_5_HOME = "/leviathan-generation-of-commonwealth/"
LEV_COURSE_5_LESSONS = (
    "persons-authors-and-actors",
    "one-person-by-consent",
    "the-generation-of-a-commonwealth",
    "the-rights-of-sovereigns",
    "kinds-of-commonwealth",
    "the-right-of-succession",
)
LEV_COURSE_6_HOME = "/leviathan-dominion-and-liberty/"
LEV_COURSE_6_LESSONS = (
    "dominion-paternal-and-despotical",
    "liberty-and-necessity",
    "the-true-liberties-of-subjects",
    "systems-and-public-ministers",
)
LEV_COURSE_7_HOME = "/leviathan-office-of-sovereign/"
LEV_COURSE_7_LESSONS = (
    "nutrition-and-procreation",
    "counsel",
    "civil-laws",
    "crimes-excuses-and-extenuations",
    "punishments-and-rewards",
    "the-diseases-of-a-commonwealth",
    "the-office-of-the-sovereign",
    "the-kingdom-of-god-by-nature",
)
LEV_COURSE_8_HOME = "/leviathan-christian-commonwealth/"
LEV_COURSE_8_LESSONS = (
    "the-principles-of-christian-politics",
    "the-books-of-scripture",
    "spirit-angel-and-inspiration",
    "the-kingdom-of-god-and-the-word",
    "miracles-and-their-use",
    "eternal-life-and-the-church",
    "the-sovereigns-of-israel-and-christ",
    "power-ecclesiastical-and-salvation",
)
LEV_COURSE_9_HOME = "/leviathan-kingdom-of-darkness/"
LEV_COURSE_9_LESSONS = (
    "spiritual-darkness",
    "demonology-and-images",
    "vain-philosophy",
    "who-benefits-from-darkness",
    "review-and-conclusion",
)

LEV_COURSES = (
    ("Sense, Imagination and Speech", LEV_COURSE_1_HOME, LEV_COURSE_1_LESSONS),
    ("Reason, Science and the Passions", LEV_COURSE_2_HOME, LEV_COURSE_2_LESSONS),
    ("Power, Manners and Religion", LEV_COURSE_3_HOME, LEV_COURSE_3_LESSONS),
    ("The Natural Condition and the Laws of Nature", LEV_COURSE_4_HOME, LEV_COURSE_4_LESSONS),
    ("Persons and the Generation of a Commonwealth", LEV_COURSE_5_HOME, LEV_COURSE_5_LESSONS),
    ("Dominion, Liberty and the Parts of a Commonwealth", LEV_COURSE_6_HOME, LEV_COURSE_6_LESSONS),
    ("Wealth, Counsel, Law and the Office of the Sovereign", LEV_COURSE_7_HOME, LEV_COURSE_7_LESSONS),
    ("Of a Christian Commonwealth", LEV_COURSE_8_HOME, LEV_COURSE_8_LESSONS),
    ("The Kingdom of Darkness, and the Review and Conclusion", LEV_COURSE_9_HOME, LEV_COURSE_9_LESSONS),
)

LEV_PATH_COURSE_COUNT = 9
LEV_UPCOMING_COURSES = ()

ALL_COURSES = (COURSES + MATH_COURSES + ALGEBRA_COURSES + SYSDESIGN_COURSES
               + ALGO_COURSES + OR_COURSES + PHIL_COURSES + ENG_COURSES
               + DE_COURSES + CAP_COURSES + PHEN_COURSES
               + READ_COURSES + CC_COURSES + EAA_COURSES
               + ITA_COURSES + DDD_COURSES + GOF_COURSES
               + ACC_COURSES + WON_COURSES
               + LEV_COURSES)

# The trading path is EIGHT courses long and all eight are published. This tuple
# is EMPTY, and that is the finished state rather than an oversight: an entry
# here is a promise with no page behind it, and there are none left to make.
#
# Courses 5, 6, 7 and finally 8 each moved OUT of this tuple and into COURSES on
# the day their pages landed. That direction is one-way, and course 8 was the
# last move it will ever carry for this path: nothing may be added back without a
# published page, and a ninth course was never announced, so no page may reserve
# a slot for one. TestPathIsComplete asserts the consequences -- every course on
# the path links, and no page anywhere still calls a course unavailable.
PATH_COURSE_COUNT = 8
UPCOMING_COURSES = ()

# The discrete mathematics path is also complete: eight courses, all published,
# nothing announced. Same finished state, declared separately so that a future
# path arriving part-written cannot be smuggled in under the trading path's
# completeness.
MATH_PATH_COURSE_COUNT = 8
MATH_UPCOMING_COURSES = ()

# ---------------------------------------------------------------------------
# The capstone: a dated, REAL-DATA worked example
# ---------------------------------------------------------------------------
# Two pages published UNDER the path page, at /paths/trading/<dated slug>/ .
# They are not a ninth course, not lessons, and not shared chrome:
#
#   * they are not a course -- there are eight, the path is complete, and
#     COURSES may not grow for them (TestPathIsComplete still asserts that);
#   * they are not lessons -- they have no owning course home and no pager, so
#     every per-course collection below is built by EXCLUDING them by name, the
#     same way PATH_PAGE is;
#   * they are not chrome -- they are the most subject-specific pages on the
#     site, so the subject-agnostic sweeps do not apply to them either.
#
# What makes them different from every other published page is the DATA. Every
# course page on this site teaches with synthetic series and says so, in the
# pinned sentence SYNTHETIC_DISCLAIMER_RE matches. These two pages analyse a
# real listed security over a real, closed window of real market data, so that
# sentence would be FALSE on them -- and a disclaimer that is false is worse
# than none, because it is the sentence a reader trusts.
#
# So the exception is declared here BY NAME, and it is a trade, not a waiver:
# a page in REAL_DATA_PAGES is exempt from the synthetic assertion and is
# required instead to carry
#
#   * the real-data notice, phrase by phrase (REAL_DATA_DISCLAIMER_PHRASES:
#     real market data, not investment advice, not a trade signal, and the
#     point-in-time framing), and
#   * the AS-OF DATE in the page BODY, not merely in <title> -- the analysis
#     ages, and a reader arriving months later must not be able to mistake it
#     for a present-tense view;
#
# and it is forbidden to carry the synthetic sentence at all. That is strictly
# MORE than a course page must satisfy. TestRealDataPages proves the exemption
# cannot be used as a loophole: a page in this set that carries neither
# disclaimer fails, and the set may never name course material.
CAPSTONE_HOME = PATH_PAGE + "iren-analysis-2026-08-16/"
CAPSTONE_SLIDES = CAPSTONE_HOME + "slides/"
CAPSTONE_DATASET = CAPSTONE_HOME + "iren-analysis-data.json"

# The as-of date, written the way the pages write it. The analysis is a
# snapshot of Sunday 2026-08-16 looking ahead to the Monday 2026-08-17 session;
# an undated real-data page is the failure this string exists to catch.
CAPSTONE_AS_OF = "August 16, 2026"

# The declared exception. Two pages, listed one per line: a third real-data page
# is a third LINE here plus the notice it has to carry, never a reason to soften
# the assertion that binds the other 126.
REAL_DATA_PAGES = (CAPSTONE_HOME, CAPSTONE_SLIDES)

# ---------------------------------------------------------------------------
# The two pages that may talk to Microsoft
# ---------------------------------------------------------------------------
# Every other page on this site makes ZERO network requests, save the one named
# exception: Google Analytics 4 via the first-party analytics.js, after consent
# (AGENTS.md section 2), which these two pages never load (TestAnalytics pins
# it). That invariant is why the material reads offline, and it is not
# negotiable for course content. Signing in cannot honour it: OAuth is a
# conversation with an identity provider. So the conversation is confined to
# exactly two pages, named here, and the other 367 are untouched.
#
#   /oauth2/spa/callback/  receives the authorization code and exchanges it
#   /progress/             signs in, shows your marks, syncs them
#
# The exemption is NARROW and it is a trade, not a waiver. These pages are
# excused from self-containment and from the external-origin sweep, and from
# nothing else: they carry the pinned palette, both light paths, the shared
# theme key, the pinned theme toggle, a correct canonical tag and relative
# links, exactly as a lesson page does. A sign-in page that looked foreign
# would be a page a reader is right to distrust.
#
# They are also NOT course pages: they teach nothing, so the material
# disclaimer sweep skips them.
#
# What they may reach is fixed here rather than left to the page:
AUTH_PAGES = ("/oauth2/spa/callback/", "/progress/")
AUTH_ORIGINS = frozenset({
    "login.microsoftonline.com",   # authorize + token endpoints (PKCE, no secret)
    "graph.microsoft.com",         # the reader's OWN OneDrive app folder
})

UNKNOWN_PATH_CHECK = "/release-smoke-unknown-path"

# ---------------------------------------------------------------------------
# Google Analytics 4: the one reviewed exception to self-containment
# ---------------------------------------------------------------------------
# Every page but the sign-in pages carries exactly one document-relative
# <script src="(../)*analytics.js" defer></script>. That first-party file asks
# for consent where required and only then loads Google's gtag.js; it is the
# only file in site/ that may name a Google URL. The sign-in pages never load
# it: an OAuth callback URL can carry an authorization code, and analytics
# records page URLs. TestAnalytics pins all of that.
ANALYTICS_LOADER = "/analytics.js"
ANALYTICS_MEASUREMENT_ID = "G-3R2W18LWFZ"
ANALYTICS_STORAGE_KEY = "learn-analytics-consent"
ANALYTICS_GTAG_URL = "https://www.googletagmanager.com/gtag/js"
ANALYTICS_TAG_RE = re.compile(r'<script src="((?:\.\./)*)analytics\.js" defer></script>')
ANALYTICS_CSP_ORIGINS = {
    "script-src": ("https://www.googletagmanager.com",),
    "connect-src": ("https://*.google-analytics.com", "https://*.analytics.google.com",
                    "https://*.googletagmanager.com"),
    "img-src": ("https://*.google-analytics.com", "https://*.googletagmanager.com"),
}

# ---------------------------------------------------------------------------
# /reels/: every published lesson's short video in one vertical feed
# ---------------------------------------------------------------------------
# Rendered by scripts/mathpath/reels.py through scripts/build_paths.py, so
# TestGeneratedPathIsCurrent covers it. It is SHARED CHROME, not course
# material: it lists lessons from every Subject, as the site index does, and
# teaches none of them itself. It is NOT exempt from self-containment: the
# page loads nothing until the reader taps, and the media URLs live only in
# its inline script (TestReelsPage).
REELS_PAGE = "/reels/"

# ---------------------------------------------------------------------------
# /privacy/: what the site's analytics collects, and the reader's choice
# ---------------------------------------------------------------------------
# Rendered by scripts/mathpath/privacy.py through scripts/build_paths.py, so
# TestGeneratedPathIsCurrent covers it. SHARED CHROME: it teaches nothing and
# belongs to no Subject. Every footer links to it (TestPrivacyPage).
PRIVACY_PAGE = "/privacy/"


def lesson_url(home, slug):
    """The published URL of one lesson of the course whose home is `home`."""
    return "%s%s/" % (home, slug)


def source_of(url):
    """The file under site/ that must be published at this directory URL."""
    return url.lstrip("/") + "index.html"


# The site index and the path page are SHARED CHROME: the same frame will hold
# a mathematics path or a computer-science path without being rewritten. They
# are published pages like any other, so every whole-tree invariant applies to
# them -- but the per-course invariants do not, because neither is a course.
SHARED_CHROME_PAGES = (SITE_INDEX, PATH_PAGE, MATH_PATH_PAGE, ALGEBRA_PATH_PAGE,
                       SYSDESIGN_PATH_PAGE, ALGO_PATH_PAGE, OR_PATH_PAGE,
                       PHIL_PATH_PAGE, ENG_PATH_PAGE, DE_PATH_PAGE,
                       CAP_PATH_PAGE, PHEN_PATH_PAGE, READ_PATH_PAGE,
                       CC_PATH_PAGE, EAA_PATH_PAGE, ITA_PATH_PAGE,
                       DDD_PATH_PAGE, GOF_PATH_PAGE, ACC_PATH_PAGE,
                       WON_PATH_PAGE,
                       LEV_PATH_PAGE,
                       REELS_PAGE,
                       PRIVACY_PAGE)

# Every path, as one row: the subject name, its page, its courses and the
# length it claims. Each per-path invariant below iterates THIS, so a third
# path is a third row plus its pages -- never a relaxed assertion.
PATHS = (
    ("Trading", PATH_PAGE, COURSES, PATH_COURSE_COUNT, UPCOMING_COURSES),
    ("Discrete Mathematics", MATH_PATH_PAGE, MATH_COURSES, MATH_PATH_COURSE_COUNT,
     MATH_UPCOMING_COURSES),
    ("Algebra", ALGEBRA_PATH_PAGE, ALGEBRA_COURSES, ALGEBRA_PATH_COURSE_COUNT,
     ALGEBRA_UPCOMING_COURSES),
    ("System Design", SYSDESIGN_PATH_PAGE, SYSDESIGN_COURSES,
     SYSDESIGN_PATH_COURSE_COUNT, SYSDESIGN_UPCOMING_COURSES),
    ("Algorithms", ALGO_PATH_PAGE, ALGO_COURSES, ALGO_PATH_COURSE_COUNT,
     ALGO_UPCOMING_COURSES),
    ("Operations Research", OR_PATH_PAGE, OR_COURSES, OR_PATH_COURSE_COUNT,
     OR_UPCOMING_COURSES),
    ("Philosophy", PHIL_PATH_PAGE, PHIL_COURSES, PHIL_PATH_COURSE_COUNT,
     PHIL_UPCOMING_COURSES),
    ("English", ENG_PATH_PAGE, ENG_COURSES, ENG_PATH_COURSE_COUNT,
     ENG_UPCOMING_COURSES),
    ("Differential Equations", DE_PATH_PAGE, DE_COURSES, DE_PATH_COURSE_COUNT,
     DE_UPCOMING_COURSES),
    ("Capital", CAP_PATH_PAGE, CAP_COURSES, CAP_PATH_COURSE_COUNT,
     CAP_UPCOMING_COURSES),
    ("Phenomenology", PHEN_PATH_PAGE, PHEN_COURSES, PHEN_PATH_COURSE_COUNT,
     PHEN_UPCOMING_COURSES),
    ("Reading Faster", READ_PATH_PAGE, READ_COURSES, READ_PATH_COURSE_COUNT,
     READ_UPCOMING_COURSES),
    ("Code Complete, Read Along", CC_PATH_PAGE, CC_COURSES, CC_PATH_COURSE_COUNT,
     CC_UPCOMING_COURSES),
    ("Patterns of Enterprise Application Architecture, Read Along", EAA_PATH_PAGE,
     EAA_COURSES, EAA_PATH_COURSE_COUNT, EAA_UPCOMING_COURSES),
    ("Introduction to Algorithms, Read Along", ITA_PATH_PAGE,
     ITA_COURSES, ITA_PATH_COURSE_COUNT, ITA_UPCOMING_COURSES),
    ("Domain-Driven Design, Read Along", DDD_PATH_PAGE,
     DDD_COURSES, DDD_PATH_COURSE_COUNT, DDD_UPCOMING_COURSES),
    ("Design Patterns, Read Along", GOF_PATH_PAGE,
     GOF_COURSES, GOF_PATH_COURSE_COUNT, GOF_UPCOMING_COURSES),
    ("Accelerate, Read Along", ACC_PATH_PAGE,
     ACC_COURSES, ACC_PATH_COURSE_COUNT, ACC_UPCOMING_COURSES),
    ("The Wealth of Nations, Read Along", WON_PATH_PAGE,
     WON_COURSES, WON_PATH_COURSE_COUNT, WON_UPCOMING_COURSES),
    ("Leviathan, Read Along", LEV_PATH_PAGE,
     LEV_COURSES, LEV_PATH_COURSE_COUNT, LEV_UPCOMING_COURSES),
)

PATH_PAGES = tuple(page for _t, page, _c, _n, _u in PATHS)

# Which path a course home belongs to. Built from PATHS so it cannot disagree
# with it, and used by the disclaimer sweep: what a course page must promise
# its reader depends on the subject, and nothing else in this file does.
PATH_OF_COURSE = {}
for _subject, _page, _courses, _n, _upcoming in PATHS:
    for _t, _home, _slugs in _courses:
        PATH_OF_COURSE[_home] = _page

REQUIRED_PAGES = {SITE_INDEX: "index.html"}
for _page in PATH_PAGES:
    REQUIRED_PAGES[_page] = source_of(_page)
for _title, _home, _slugs in ALL_COURSES:
    REQUIRED_PAGES[_home] = source_of(_home)
    for _slug in _slugs:
        REQUIRED_PAGES[lesson_url(_home, _slug)] = source_of(lesson_url(_home, _slug))
# The capstone pages are published like any other page -- every whole-tree
# invariant (self-containment, subpath safety, metadata, theme key, the pinned
# palette and toggle) applies to them unchanged. Only the DISCLAIMER differs,
# and only because the synthetic one would be false; see REAL_DATA_PAGES.
for _url in REAL_DATA_PAGES:
    REQUIRED_PAGES[_url] = source_of(_url)
# The sign-in pages are published like any other page; only the network
# sweeps treat them differently.
for _url in AUTH_PAGES:
    REQUIRED_PAGES[_url] = source_of(_url)
# The reels feed is published like any other page.
REQUIRED_PAGES[REELS_PAGE] = source_of(REELS_PAGE)
# So is the privacy page.
REQUIRED_PAGES[PRIVACY_PAGE] = source_of(PRIVACY_PAGE)

# Published, but NOT a document. The HTML invariants -- <title>,
# <meta name="description">, rel=canonical, the educational-use disclaimer --
# are properties of a page a reader reads; a JSON schema file has none of them
# and never should. Rather than loosen those checks so one file can slip
# through, the asset is declared here as what it is: it is still published, so
# it is still guarded by every publish-time page list, still probed by
# scripts/smoke.py, and still checked here -- as JSON (TestPublishedAssets).
# Each entry is declared explicitly. A second asset is a second LINE here, never
# a reason to relax an HTML check so both files can pass one sweep.
NON_HTML_ASSETS = {
    "/trade-setup-execution/trade-journal-schema.json":
        "trade-setup-execution/trade-journal-schema.json",
    "/options-trading/options-trade-plan-schema.json":
        "options-trading/options-trade-plan-schema.json",
    "/technical-indicators/indicator-rule-schema.json":
        "technical-indicators/indicator-rule-schema.json",
    "/volume-and-order-flow/volume-order-flow-rule-schema.json":
        "volume-and-order-flow/volume-order-flow-rule-schema.json",
    "/trading-risk-management/trading-risk-plan-schema.json":
        "trading-risk-management/trading-risk-plan-schema.json",
    "/backtesting-and-trading-systems/trading-system-specification-schema.json":
        "backtesting-and-trading-systems/trading-system-specification-schema.json",
    "/algorithmic-and-automated-trading/automated-trading-system-schema.json":
        "algorithmic-and-automated-trading/automated-trading-system-schema.json",
    # Not a schema: the capstone's DATASET. It is published so the analysis is
    # inspectable -- every price, bar, indicator and backtest figure on those two
    # pages derives from this file, and a reader who wants to check the
    # arithmetic can fetch it. Declared as an asset for the same reason the seven
    # schemas are: it is not a document and has none of a document's properties.
    CAPSTONE_DATASET: CAPSTONE_DATASET.lstrip("/"),
    # Not data either: the first-party Google Analytics loader, the ONE reviewed
    # exception to self-containment (AGENTS.md section 2). Every page but the
    # two sign-in pages references it; TestAnalytics checks it as what it is.
    ANALYTICS_LOADER: ANALYTICS_LOADER.lstrip("/"),
}

# Rides along inside the document root without being published content. CNAME
# is GitHub Pages' custom-domain control file (it holds learn.geterdone.io); it
# configures delivery and is not a page or an asset any lesson links to.
DELIVERY_CONTROL_FILES = frozenset({"CNAME"})

COURSE_HOMES = tuple(home for _title, home, _slugs in ALL_COURSES)

# Everything that is not shared chrome is course material -- all eight course
# homes as well as all 118 lessons. All of it teaches trading, so all of it
# carries the same disclaimer. The two chrome pages are excluded BY NAME, not by
# URL shape: /paths/trading/ looks exactly like a lesson URL.
# Everything that is not shared chrome AND not a declared real-data page. The
# real-data pages are excluded BY NAME, exactly like the chrome pages: they are
# published under /paths/trading/ and are two segments deeper than a lesson, so a
# guard that classified by URL SHAPE would demand an owning course home, a lesson
# pager and the synthetic-examples disclaimer of a page that has none of the
# three. Excluding them here is not a hole -- TestRealDataPages asserts a
# strictly larger set of requirements against exactly these URLs.
COURSE_PAGES = {
    url: rel
    for url, rel in REQUIRED_PAGES.items()
    if url not in SHARED_CHROME_PAGES and url not in REAL_DATA_PAGES
}

# The 118 lessons alone, without any course home.
LESSON_PAGES = {url: rel for url, rel in COURSE_PAGES.items()
                if url not in COURSE_HOMES and url not in AUTH_PAGES}

# Every page of the library persists the reader's theme under ONE localStorage
# key. Course 1 shipped "marketStructureTheme", course 2 shipped
# "market-lab-theme", course 3 arrived with a third key, "options-course-theme",
# course 4's source package arrived with a FOURTH, "technical-indicators-theme",
# course 5's arrived with a FIFTH, "vof-theme", courses 6 and 7 arrived with a
# SIXTH and SEVENTH, "trm-theme" and "bts-theme", and course 8 -- the last
# package this path will ever receive -- arrived with an EIGHTH, "aat-theme":
# one per package, every package, without exception; with several courses on one
# origin that meant a reader's choice silently reset at every course boundary.
# Every source package so far has invented its own key, which is why this is
# checked site-wide rather than trusted. The site standardized on "learn-theme"
# everywhere. Note the check below reads storage CALL SITES, not prose:
# site/index.html names retired keys in a comment that explains the migration,
# and documenting the fix must not fail the build.
THEME_STORAGE_KEY = "learn-theme"
RETIRED_THEME_KEYS = (
    "marketStructureTheme", "market-lab-theme", "options-course-theme",
    "technical-indicators-theme", "vof-theme", "trm-theme", "bts-theme",
    "aat-theme",
)

# localStorage.getItem("k") / setItem("k", v) / removeItem("k") -- a literal key.
STORAGE_LITERAL_KEY_RE = re.compile(
    r"""localStorage\s*\.\s*(?:get|set|remove)Item\s*\(\s*(['"])([^'"\n]*)\1"""
)
# The same call with an identifier, e.g. localStorage.setItem(THEME_KEY, next).
STORAGE_IDENT_KEY_RE = re.compile(
    r"""localStorage\s*\.\s*(?:get|set|remove)Item\s*\(\s*([A-Za-z_$][\w$]*)\s*[,)]"""
)
# A storage key is a THEME key when the key itself says so. This is what keeps
# unrelated storage (the journal export key, for instance) out of the check.
THEMEISH_KEY_RE = re.compile(r"(?i)theme")

# The pre-paint read every page must perform, with either quote style.
HEAD_RE = re.compile(r"<head\b[^>]*>(.*?)</head>", re.S | re.I)

PREPAINT_THEME_READ_RE = re.compile(
    r"""localStorage\s*\.\s*getItem\s*\(\s*(['"])%s\1\s*\)""" % THEME_STORAGE_KEY
)

# Every course page (every page that is not shared chrome and not a declared
# real-data page) must keep this disclaimer.
DISCLAIMER_RE = re.compile(r"(?i)educational use only")

# ...and the sentence that says WHAT KIND of material it is. Every one of the
# 126 course pages carries it today; it is asserted here rather than assumed,
# because it is the claim a reader relies on when they see a chart. It was
# previously covered only by the four words above, which a page could satisfy
# while quietly dropping the part that matters.
#
# Written to match the served bytes either way: the em dash before it may be a
# literal or an entity, and only the sentence itself is pinned.
SYNTHETIC_DISCLAIMER_RE = re.compile(
    r"(?i)charts are synthetic examples,\s*not trade signals"
)

# ...and the sentence the DISCRETE MATHEMATICS path carries instead.
#
# The synthetic-examples sentence would be meaningless on that path: there are
# no charts of anything and nothing to signal, and a disclaimer that does not
# apply is worse than none because it is the sentence a reader trusts. What a
# reader of that material needs told is different, and it is two claims that are
# both true and both checkable: every figure is computed in the browser from the
# stated definition (the labs enumerate, count and verify; none ships a
# precomputed answer), and a worked example is not a proof -- which is the
# actual intellectual hazard of learning this subject from interactive examples,
# and the subject of that path's course 3.
#
# Only the second half is pinned here, because it is the half that makes a
# claim about what the material does NOT establish.
MATH_DISCLAIMER_RE = re.compile(r"(?i)a worked example is not a proof")
ALGEBRA_DISCLAIMER_RE = re.compile(
    r"(?i)a step that gives the right answer here is not thereby a valid rule")
# Deliberately apostrophe-free: the rendered clause writes "a model&rsquo;s
# answer", and a regex spanning that entity would pass or fail on the escaping
# rather than on the promise.
SYSDESIGN_DISCLAIMER_RE = re.compile(
    r"(?i)only as true as its assumptions")
# Algorithms promises the reader that every count on the page was produced by
# running the algorithm on the input shown -- and warns that a count is one
# measurement, not the bound the course spends nine courses proving.
ALGO_DISCLAIMER_RE = re.compile(
    r"(?i)a count on one input is not a bound")
# Operations Research promises an exact solve and warns that the optimum is the
# model's, not the situation's. Deliberately apostrophe-free and stopping short
# of the em dash: the rendered clause writes "&mdash;", and a regex spanning
# that entity would pass or fail on the escaping rather than on the promise.
OR_DISCLAIMER_RE = re.compile(
    r"(?i)optimal for the model you wrote down")
# Philosophy promises that every verdict is computed from the premises the
# lesson states, and warns that a verdict is only as good as those premises --
# the part no lab can check. Stopping short of the em dash, for the same reason.
PHIL_DISCLAIMER_RE = re.compile(
    r"(?i)only as good as the premises")

# English promises a hit rate the reader can RECOUNT, not one they are handed.
# That is the whole claim of the Subject, so it is the sentence its pages carry.
ENG_DISCLAIMER_RE = re.compile(
    r"(?i)check by hand rather than something you are told")
# Differential Equations promises exact fractions and warns that they are the
# exact values of an APPROXIMATE method: Euler's polygon, not the curve. Stopping
# short of the em dash and free of apostrophes, for the reason OR's gives.
DE_DISCLAIMER_RE = re.compile(
    r"(?i)exact arithmetic applied to an approximate method")
# Capital promises that every figure is computed from the lesson's quantities
# and the chapter's definitions, and warns that a figure is only as good as
# those definitions -- whether they describe an actual economy is what the book
# argues and no lab settles. Stopping short of the em dash, for OR's reason.
CAP_DISCLAIMER_RE = re.compile(
    r"(?i)only as good as the definitions")
# Phenomenology promises that every figure is what a stated model of perception
# predicts, or a count over a lesson's cases, and warns that what perception
# gives is not a figure -- the claim the book argues and no lab settles.
# Stopping short of the em dash, for OR's reason.
PHEN_DISCLAIMER_RE = re.compile(
    r"(?i)what perception gives is not a figure")
# Reading Faster promises that every figure is computed from what the reader
# did in a drill or from what a lesson states, and warns that a rate measured
# on one passage on one day is one measurement, not the reader's speed --
# which only a log can answer. Stopping short of the em dash, for OR's reason.
READ_DISCLAIMER_RE = re.compile(
    r"(?i)one measurement, not your reading speed")
# Code Complete promises that every figure is computed from the code or the
# quantities a lesson states, and warns that a count over code is a reason to
# look at it, not a verdict on it. Stopping short of the em dash, for OR's
# reason.
CC_DISCLAIMER_RE = re.compile(
    r"(?i)a reason to look at it, not a verdict")
# Enterprise Application Patterns promises that every figure is computed from
# the situation a lesson states, and warns that a count models that situation
# and is not a measurement of the reader's system -- Fowler's own rule.
# Stopping short of the em dash, for OR's reason.
EAA_DISCLAIMER_RE = re.compile(
    r"(?i)not a measurement of your system")
# Introduction to Algorithms promises that every count is produced by running
# the algorithm on the instance a lesson states, and warns that a count is
# evidence about that instance while only the book's proof bounds every input.
# The clause after the em dash, which renders as an entity.
ITA_DISCLAIMER_RE = re.compile(
    r"(?i)only its proof establishes that")
# Domain-Driven Design promises that every figure is counted from the small
# model a lesson states, and warns that a count shows one consequence of one
# modelling choice, not a verdict on it. The clause after the second em dash.
DDD_DISCLAIMER_RE = re.compile(
    r"(?i)one consequence of one modelling choice")
# Design Patterns promises that every figure is counted from the small design
# a lesson states, and warns that a count shows one consequence of applying a
# pattern or not, not a verdict on the pattern. The clause after the second
# em dash.
GOF_DISCLAIMER_RE = re.compile(
    r"(?i)one consequence of applying a pattern or not")
# Accelerate promises that every figure is computed from the small sample a
# lesson states, and warns that it shows what one measure says about that
# sample, not a finding about any team. The clause after the second em dash.
ACC_DISCLAIMER_RE = re.compile(
    r"(?i)shows what one measure says about that sample")
# The Wealth of Nations promises that every figure is computed from the
# quantities a lesson states, and warns that it shows what the chapter's
# reasoning implies, not whether the reasoning is right. Apostrophe-free.
WON_DISCLAIMER_RE = re.compile(
    r"(?i)what the reasoning of the chapter implies for those quantities")
# Leviathan promises that every figure is computed from the names, payoffs and
# numbers a lesson states, and warns that it shows what follows from them on
# Hobbes's definitions, not whether Hobbes is right.
LEV_DISCLAIMER_RE = re.compile(
    r"(?i)what follows from them on Hobbes")

# Which sentence each path's course pages must carry. A path is a KEY here, so
# adding one without deciding what it promises its reader fails immediately
# rather than inheriting another subject's promise.
PATH_MATERIAL_DISCLAIMER = {
    PATH_PAGE: ("the synthetic-examples disclaimer", SYNTHETIC_DISCLAIMER_RE),
    MATH_PATH_PAGE: ("the worked-example-is-not-a-proof disclaimer", MATH_DISCLAIMER_RE),
    ALGEBRA_PATH_PAGE: ("the a-step-is-not-a-rule disclaimer", ALGEBRA_DISCLAIMER_RE),
    SYSDESIGN_PATH_PAGE: ("the only-as-true-as-its-assumptions disclaimer",
                          SYSDESIGN_DISCLAIMER_RE),
    ALGO_PATH_PAGE: ("the a-count-is-not-a-bound disclaimer", ALGO_DISCLAIMER_RE),
    OR_PATH_PAGE: ("the optimal-for-the-model-you-wrote-down disclaimer",
                   OR_DISCLAIMER_RE),
    PHIL_PATH_PAGE: ("the only-as-good-as-the-premises disclaimer",
                     PHIL_DISCLAIMER_RE),
    ENG_PATH_PAGE: ("the check-it-by-hand disclaimer", ENG_DISCLAIMER_RE),
    DE_PATH_PAGE: ("the exact-arithmetic-on-an-approximate-method disclaimer",
                   DE_DISCLAIMER_RE),
    CAP_PATH_PAGE: ("the only-as-good-as-the-definitions disclaimer",
                    CAP_DISCLAIMER_RE),
    PHEN_PATH_PAGE: ("the perception-is-not-a-figure disclaimer",
                     PHEN_DISCLAIMER_RE),
    READ_PATH_PAGE: ("the one-reading-is-one-measurement disclaimer",
                     READ_DISCLAIMER_RE),
    CC_PATH_PAGE: ("the a-count-is-not-a-verdict disclaimer",
                   CC_DISCLAIMER_RE),
    EAA_PATH_PAGE: ("the not-a-measurement-of-your-system disclaimer",
                    EAA_DISCLAIMER_RE),
    ITA_PATH_PAGE: ("the only-its-proof-establishes-that disclaimer",
                    ITA_DISCLAIMER_RE),
    DDD_PATH_PAGE: ("the one-consequence-of-one-modelling-choice disclaimer",
                    DDD_DISCLAIMER_RE),
    GOF_PATH_PAGE: ("the one-consequence-of-applying-a-pattern-or-not disclaimer",
                    GOF_DISCLAIMER_RE),
    ACC_PATH_PAGE: ("the what-one-measure-says-about-that-sample disclaimer",
                    ACC_DISCLAIMER_RE),
    WON_PATH_PAGE: ("the what-the-reasoning-of-the-chapter-implies disclaimer",
                    WON_DISCLAIMER_RE),
    LEV_PATH_PAGE: ("the what-follows-on-Hobbes-definitions disclaimer",
                    LEV_DISCLAIMER_RE),
}

# The notice a REAL-DATA page carries instead. Each phrase is asserted
# separately so a page cannot satisfy the check with a vague gesture at
# "educational": what a reader needs to be told is that the data is real, that
# this is not advice, that it is not a signal, and that it is a snapshot of a
# past moment rather than a live view.
#
# The alternations are deliberately narrow. "not personalized investment advice"
# and "not investment advice" are the same promise and both pass; "point-in-time"
# and "not a live or current view" are the same framing and both pass. Nothing
# weaker than those does.
REAL_DATA_DISCLAIMER_PHRASES = (
    ("real market data", re.compile(r"(?i)\breal market data\b")),
    (
        "not investment advice",
        re.compile(r"(?i)\bnot\s+(?:personalized\s+)?investment advice\b"),
    ),
    ("not a trade signal", re.compile(r"(?i)\bnot a trade signal\b")),
    (
        "point-in-time framing (not a live or current view)",
        re.compile(
            r"(?i)point[\s\u2010-\u2015-]?in[\s\u2010-\u2015-]?time"
            r"|\bnot (?:a )?(?:live|current)\b"
        ),
    ),
)

# The as-of date, as it must appear in the BODY of a real-data page. A date in
# <title> alone is invisible to a reader who has scrolled, and this analysis
# ages: the whole point of the string is that a reader arriving months later
# reads it as history.
AS_OF_DATE_RE = re.compile(r"(?i)" + re.escape(CAPSTONE_AS_OF))

BODY_RE = re.compile(r"<body\b[^>]*>(.*?)</body>", re.S | re.I)


def body_text(markup):
    """Readable copy of the <body> only -- <title> deliberately excluded.

    visible_text() over a whole document keeps the <title> text, which is
    exactly the loophole this helper closes: a real-data page must state its
    as-of date where a reader reads, not only in the tab.
    """
    match = BODY_RE.search(markup)
    return visible_text(match.group(1) if match else markup)


def missing_real_data_phrases(markup):
    """Labels of the real-data notice this document does NOT carry.

    Module level and text-only on purpose: TestRealDataPages hands it planted
    documents to prove the check is not inert, which a method reading files off
    disk could never do.
    """
    missing = [
        label for label, pattern in REAL_DATA_DISCLAIMER_PHRASES
        if not pattern.search(markup)
    ]
    if not AS_OF_DATE_RE.search(body_text(markup)):
        missing.append("the as-of date %r in the page body" % CAPSTONE_AS_OF)
    return missing

SECRET_PATTERNS = [
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("JSON Web Token", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("Authorization header value", re.compile(r"(?i)authorization\s*[:=]\s*['\"]?(?:bearer|basic)\s+\S{8,}")),
    (
        "assigned credential literal",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret|secret[_-]?key|password|passwd|access[_-]?token"
            r"|auth[_-]?token|client[_-]?secret|private[_-]?key)\b\s*[:=]\s*['\"][^'\"]{12,}['\"]"
        ),
    ),
    ("connection string with credentials", re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s/@'\"]+:[^\s/@'\"]+@")),
]

try:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from smoke import scan_self_containment
except ImportError as exc:  # pragma: no cover - a missing smoke client is itself a failure
    raise SystemExit(
        "cannot import the self-containment scanner from scripts/smoke.py: %s" % exc
    )


class Document(HTMLParser):
    """Everything the invariants need to know about one HTML file."""

    URL_ATTRS = {
        "href", "src", "srcset", "imagesrcset", "action", "formaction",
        "poster", "data", "background", "ping", "xlink:href",
    }

    def __init__(self, path, text):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.text = text
        self.title = None
        self.description = None
        self.canonical = None
        self.lang = None
        self.ids = set()
        self.urls = []  # (tag, attr, value, line)
        self.pager = []  # (rel, href, line) for <a rel="prev"|"next">
        self.has_base = False
        self._in_title = False
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        attrd = {}
        for name, value in attrs:
            attrd.setdefault(name.lower(), value)

        if tag == "html":
            self.lang = attrd.get("lang")
        if tag == "base":
            self.has_base = True
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            name = (attrd.get("name") or "").lower()
            if name == "description" and attrd.get("content"):
                self.description = attrd["content"].strip()
        if tag == "link":
            rel = (attrd.get("rel") or "").lower().split()
            if "canonical" in rel:
                self.canonical = (attrd.get("href") or "").strip()
        if tag == "a":
            rel = (attrd.get("rel") or "").lower().split()
            for direction in ("prev", "next"):
                if direction in rel and attrd.get("href"):
                    self.pager.append((direction, attrd["href"].strip(), line))

        if attrd.get("id"):
            self.ids.add(attrd["id"])
        if attrd.get("name") and tag == "a":
            self.ids.add(attrd["name"])

        for attr, value in attrd.items():
            if attr in self.URL_ATTRS and value:
                if attr in ("srcset", "imagesrcset"):
                    for candidate in value.split(","):
                        url = candidate.strip().split(" ", 1)[0]
                        if url:
                            self.urls.append((tag, attr, url, line))
                else:
                    self.urls.append((tag, attr, value.strip(), line))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title = (self.title or "") + data


def html_files():
    return sorted(p for p in SITE_ROOT.rglob("*.html") if p.is_file())


def served_path(path):
    """Public URL path a file is published at, given SITE_ROOT is the document root."""
    rel = path.relative_to(SITE_ROOT).as_posix()
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel


class SiteFixture(unittest.TestCase):
    documents = None

    @classmethod
    def setUpClass(cls):
        if not SITE_ROOT.is_dir():
            raise unittest.SkipTest("no site directory at %s" % SITE_ROOT)
        cls.documents = [
            Document(path, path.read_text(encoding="utf-8")) for path in html_files()
        ]


class TestPublishedLayout(SiteFixture):
    def test_site_root_contains_pages(self):
        self.assertTrue(self.documents, "no HTML files found under %s" % SITE_ROOT)

    def test_required_pages_exist_at_their_published_paths(self):
        for url, relative in sorted(REQUIRED_PAGES.items()):
            with self.subTest(url=url):
                target = SITE_ROOT / relative
                self.assertTrue(
                    target.is_file(),
                    "%s must be served from %s, but that file does not exist. "
                    "Containerfile.release publishes site/ as the document root of %s, "
                    "so an extra directory level changes the public URL."
                    % (url, target, CANONICAL_ORIGIN),
                )

    def test_no_page_is_published_outside_the_declared_url_space(self):
        published = {served_path(doc.path) for doc in self.documents}
        unexpected = published - set(REQUIRED_PAGES)
        self.assertEqual(
            set(),
            unexpected,
            "pages published at undeclared URLs: %s. The public URL space is a "
            "contract (registry domains, canonical tags, and the acceptance checks "
            "in release/contract.example.json all name it). When a lesson is added "
            "on purpose, add its URL to REQUIRED_PAGES here and to the acceptance "
            "checks; do not delete this test." % sorted(unexpected),
        )

    def test_no_file_is_published_outside_the_declared_url_space(self):
        """Same contract, applied to everything in the tree, not only to pages.

        A .json, .css or .png dropped into site/ is published at a live URL the
        moment it is committed, and the HTML-only sweep above would never see
        it. Declaring it (NON_HTML_ASSETS) is one line; publishing something
        nothing has declared is how an unreviewed file goes live.
        """
        declared = set(REQUIRED_PAGES.values()) | set(NON_HTML_ASSETS.values())
        published = {
            path.relative_to(SITE_ROOT).as_posix()
            for path in SITE_ROOT.rglob("*")
            if path.is_file()
        }
        undeclared = sorted(
            rel for rel in published - declared
            if Path(rel).name not in DELIVERY_CONTROL_FILES
        )
        self.assertEqual(
            [],
            undeclared,
            "files published under undeclared URLs: %s. Add each to "
            "REQUIRED_PAGES (a page) or NON_HTML_ASSETS (an asset), and to the "
            "publish guards in ci.yml, pages.yml and Containerfile.release."
            % undeclared,
        )


class TestDeclaredUrlSpaceAgrees(unittest.TestCase):
    """The published URL map is declared in several places. Drift is the failure.

    REQUIRED_PAGES above is the on-disk declaration. scripts/smoke.py declares the
    same map for the SERVED responses and release/contract.json declares it as the
    acceptance matrix. A page added to one and not the others is a live page that
    nothing probes, which is exactly the hole these tests exist to close. The
    course homes count: they are published, so they are probed -- and so is the
    path page, and so are all seven non-HTML assets, each checked as JSON rather
    than as a page.
    """

    def test_declared_url_space_is_the_index_the_path_pages_and_the_course_trees(self):
        """Site index, path page, a home per course and that course's lessons,
        then the capstone.

        The COURSE TREE is 365 URLs exactly: the site index, three path pages,
        25 course homes, and the lessons beneath them -- 118 trading, 106
        discrete mathematics, 112 algebra. The flat /<lesson>/ URLs and the old
        /market-structure-lab/ course prefix were retired without redirects, so
        a two-segment lesson path under a declared course home is the only shape
        a lesson may have; re-adding either would declare a page that no longer
        exists on disk.

        The capstone adds two more pages BESIDE that tree, under the path page.
        They are counted separately here on purpose: the number that must never
        drift is the course tree, and folding the capstone into it would let a
        course quietly disappear behind a worked example being added.
        """
        trading_tree = (
            1  # the trading path page
            + len(COURSES)
            + sum(len(slugs) for _t, _h, slugs in COURSES)
        )
        math_tree = (
            1  # the discrete mathematics path page
            + len(MATH_COURSES)
            + sum(len(slugs) for _t, _h, slugs in MATH_COURSES)
        )
        algebra_tree = (
            1  # the algebra path page
            + len(ALGEBRA_COURSES)
            + sum(len(slugs) for _t, _h, slugs in ALGEBRA_COURSES)
        )
        sysdesign_tree = (
            1  # the system design path page
            + len(SYSDESIGN_COURSES)
            + sum(len(slugs) for _t, _h, slugs in SYSDESIGN_COURSES)
        )
        algo_tree = (
            1  # the algorithms path page
            + len(ALGO_COURSES)
            + sum(len(slugs) for _t, _h, slugs in ALGO_COURSES)
        )
        or_tree = (
            1  # the operations research path page
            + len(OR_COURSES)
            + sum(len(slugs) for _t, _h, slugs in OR_COURSES)
        )
        phil_tree = (
            1  # the philosophy path page
            + len(PHIL_COURSES)
            + sum(len(slugs) for _t, _h, slugs in PHIL_COURSES)
        )
        eng_tree = (
            1  # the English path page
            + len(ENG_COURSES)
            + sum(len(slugs) for _t, _h, slugs in ENG_COURSES)
        )
        de_tree = (
            1  # the Differential Equations path page
            + len(DE_COURSES)
            + sum(len(slugs) for _t, _h, slugs in DE_COURSES)
        )
        cap_tree = (
            1  # the Capital path page
            + len(CAP_COURSES)
            + sum(len(slugs) for _t, _h, slugs in CAP_COURSES)
        )
        phen_tree = (
            1  # the Phenomenology path page
            + len(PHEN_COURSES)
            + sum(len(slugs) for _t, _h, slugs in PHEN_COURSES)
        )
        read_tree = (
            1  # the Reading Faster path page
            + len(READ_COURSES)
            + sum(len(slugs) for _t, _h, slugs in READ_COURSES)
        )
        cc_tree = (
            1  # the Code Complete path page
            + len(CC_COURSES)
            + sum(len(slugs) for _t, _h, slugs in CC_COURSES)
        )
        eaa_tree = (
            1  # the Enterprise Application Patterns path page
            + len(EAA_COURSES)
            + sum(len(slugs) for _t, _h, slugs in EAA_COURSES)
        )
        ita_tree = (
            1  # the Introduction to Algorithms path page
            + len(ITA_COURSES)
            + sum(len(slugs) for _t, _h, slugs in ITA_COURSES)
        )
        ddd_tree = (
            1  # the Domain-Driven Design path page
            + len(DDD_COURSES)
            + sum(len(slugs) for _t, _h, slugs in DDD_COURSES)
        )
        gof_tree = (
            1  # the Design Patterns path page
            + len(GOF_COURSES)
            + sum(len(slugs) for _t, _h, slugs in GOF_COURSES)
        )
        acc_tree = (
            1  # the Accelerate path page
            + len(ACC_COURSES)
            + sum(len(slugs) for _t, _h, slugs in ACC_COURSES)
        )
        won_tree = (
            1  # the Wealth of Nations path page
            + len(WON_COURSES)
            + sum(len(slugs) for _t, _h, slugs in WON_COURSES)
        )
        lev_tree = (
            1  # the Leviathan path page
            + len(LEV_COURSES)
            + sum(len(slugs) for _t, _h, slugs in LEV_COURSES)
        )
        course_tree = (1 + trading_tree + math_tree + algebra_tree
                       + sysdesign_tree + algo_tree + or_tree
                       + phil_tree + eng_tree + de_tree
                       + cap_tree + phen_tree + read_tree
                       + cc_tree + eaa_tree + ita_tree
                       + ddd_tree + gof_tree + acc_tree
                       + won_tree
                       + lev_tree)  # 1 for the index
        self.assertEqual(
            127,
            trading_tree,
            "the trading path is 1 + 8 + 7 + 15 + 16 + 16 + 16 + 16 + 16 + 16 = 127 "
            "pages, got %d" % trading_tree,
        )
        self.assertEqual(
            115,
            math_tree,
            "the discrete mathematics path is 1 + 8 + 14 + 14 + 12 + 14 + 12 + 14 "
            "+ 14 + 12 = 115 pages, got %d" % math_tree,
        )
        self.assertEqual(
            122,
            algebra_tree,
            "the algebra path is 1 + 9 + 13 + 13 + 14 + 13 + 12 + 14 + 12 + 10 + 11 = 122 "
            "pages, got %d" % algebra_tree,
        )
        self.assertEqual(
            125,
            sysdesign_tree,
            "the system design path is 1 + 10 + 10 + 11 + 13 + 10 + 13 + 13 + 12 + 11 "
            "+ 11 + 10 = 125 pages, got %d" % sysdesign_tree,
        )
        self.assertEqual(
            122,
            algo_tree,
            "the algorithms path is 1 + 9 + 14 + 12 + 13 + 10 + 12 + 12 + 12 + 14 "
            "+ 13 = 122 pages, got %d" % algo_tree,
        )
        self.assertEqual(
            103,
            or_tree,
            "the operations research path is 1 + 10 + 10 + 9 + 10 + 10 + 9 + 9 + 9 "
            "+ 7 + 10 + 9 = 103 pages, got %d" % or_tree,
        )
        self.assertEqual(
            119,
            phil_tree,
            "the philosophy path is 1 + 10 + 12 + 12 + 10 + 10 + 11 + 12 + 10 + 12 "
            "+ 10 + 9 = 119 pages, got %d" % phil_tree,
        )
        self.assertEqual(
            52,
            eng_tree,
            "the English path is 1 + 10 + 4 + 3 + 6 + 4 + 4 + 4 + 5 + 4 + 4 + 3 "
            "= 52 pages, got %d" % eng_tree,
        )
        self.assertEqual(
            103,
            de_tree,
            "the Differential Equations path is 1 + 10 + 11 + 8 + 10 + 10 + 8 + 8 "
            "+ 10 + 9 + 10 + 8 = 103 pages, got %d" % de_tree,
        )
        self.assertEqual(
            134,
            cap_tree,
            "the Capital path is 1 + 14 + 8 + 10 + 9 + 9 + 8 + 6 + 11 + 6 + 7 + 8 + 9 + 12 + 11 + 5 "
            "= 134 pages, got %d" % cap_tree,
        )
        self.assertEqual(
            52,
            phen_tree,
            "the Phenomenology path is 1 + 7 + 4 + 5 + 8 + 4 + 8 + 7 + 8 "
            "= 52 pages, got %d" % phen_tree,
        )
        self.assertEqual(
            51,
            read_tree,
            "the Reading Faster path is 1 + 8 + 5 + 5 + 6 + 6 + 7 + 5 + 4 + 4 "
            "= 51 pages, got %d" % read_tree,
        )
        self.assertEqual(
            49,
            cc_tree,
            "the Code Complete path is 1 + 7 + 3 + 9 + 6 + 7 + 8 + 4 + 4 "
            "= 49 pages, got %d" % cc_tree,
        )
        self.assertEqual(
            52,
            eaa_tree,
            "the Enterprise Application Patterns path is 1 + 7 + 5 + 7 + 6 + 8 + 6 + 7 + 5 "
            "= 52 pages, got %d" % eaa_tree,
        )
        self.assertEqual(
            70,
            ita_tree,
            "the Introduction to Algorithms path is 1 + 8 + 8 + 7 + 8 + 9 + 5 + 9 + 7 + 8 "
            "= 70 pages, got %d" % ita_tree,
        )
        self.assertEqual(
            63,
            ddd_tree,
            "the Domain-Driven Design path is 1 + 9 + 5 + 7 + 6 + 5 + 7 + 4 + 8 + 5 + 6 "
            "= 63 pages, got %d" % ddd_tree,
        )
        self.assertEqual(
            47,
            gof_tree,
            "the Design Patterns path is 1 + 6 + 6 + 7 + 6 + 8 + 6 + 7 "
            "= 47 pages, got %d" % gof_tree,
        )
        self.assertEqual(
            55,
            acc_tree,
            "the Accelerate path is 1 + 8 + 5 + 4 + 7 + 5 + 7 + 7 + 6 + 5 "
            "= 55 pages, got %d" % acc_tree,
        )
        self.assertEqual(
            79,
            won_tree,
            "the Wealth of Nations path is 1 + 13 + 4 + 4 + 3 + 5 + 5 + 6 + 5 + 5 + 4 + 6 + 5 + 6 + 7 "
            "= 79 pages, got %d" % won_tree,
        )
        self.assertEqual(
            65,
            lev_tree,
            "the Leviathan path is 1 + 9 + 5 + 7 + 5 + 7 + 6 + 4 + 8 + 8 + 5 "
            "= 65 pages, got %d" % lev_tree,
        )
        self.assertEqual(
            1706,
            course_tree,
            "the site index plus all twenty path trees is 1706 pages, got %d" % course_tree,
        )
        self.assertEqual(
            2,
            len(REAL_DATA_PAGES),
            "the capstone is two pages: the interactive lab and the slide deck",
        )
        # The two sign-in pages are published like any other page; only the
        # network sweeps treat them differently.
        # So are the reels feed and the privacy page.
        expected = course_tree + len(REAL_DATA_PAGES) + len(AUTH_PAGES) + 2
        self.assertEqual(
            1712,
            expected,
            "1706 course-tree pages, the 2 capstone pages, the 2 sign-in pages, "
            "the reels feed and the privacy page is 1712, got %d" % expected,
        )
        self.assertEqual(
            expected,
            len(REQUIRED_PAGES),
            "expected %d published URLs, got %d" % (expected, len(REQUIRED_PAGES)),
        )
        self.assertEqual(8, len(COURSES), "the trading path publishes eight courses")
        self.assertEqual(
            8, len(MATH_COURSES),
            "the discrete mathematics path publishes eight courses",
        )
        self.assertEqual(
            [14, 14, 12, 14, 12, 14, 14, 12],
            [len(slugs) for _t, _h, slugs in MATH_COURSES],
            "the discrete mathematics course lengths, in path order",
        )
        self.assertEqual(
            106,
            sum(len(slugs) for _t, _h, slugs in MATH_COURSES),
            "the discrete mathematics path is 106 lessons",
        )
        self.assertEqual(
            9, len(ALGEBRA_COURSES), "the algebra path publishes nine courses",
        )
        self.assertEqual(
            [13, 13, 14, 13, 12, 14, 12, 10, 11],
            [len(slugs) for _t, _h, slugs in ALGEBRA_COURSES],
            "the algebra course lengths, in path order. Courses 8 and 9 were one "
            "course until sequences and series were separated from systems and "
            "matrices: they shared a course because there was a slot, not because "
            "they share a subject.",
        )
        self.assertEqual(
            112,
            sum(len(slugs) for _t, _h, slugs in ALGEBRA_COURSES),
            "the algebra path is 112 lessons",
        )
        self.assertEqual(7, len(COURSE_1_LESSONS), "course 1 is seven lessons")
        self.assertEqual(15, len(COURSE_2_LESSONS), "course 2 is fifteen lessons")
        self.assertEqual(16, len(COURSE_3_LESSONS), "course 3 is sixteen lessons")
        self.assertEqual(16, len(COURSE_4_LESSONS), "course 4 is sixteen lessons")
        self.assertEqual(16, len(COURSE_5_LESSONS), "course 5 is sixteen lessons")
        self.assertEqual(16, len(COURSE_6_LESSONS), "course 6 is sixteen lessons")
        self.assertEqual(16, len(COURSE_7_LESSONS), "course 7 is sixteen lessons")
        self.assertEqual(16, len(COURSE_8_LESSONS), "course 8 is sixteen lessons")
        for title, _home, slugs in ALL_COURSES:
            with self.subTest(course=title):
                self.assertEqual(
                    len(set(slugs)), len(slugs), "duplicate slug in course %r" % title
                )
        for _title, home, _slugs in ALL_COURSES:
            with self.subTest(course=home):
                self.assertIn(home, REQUIRED_PAGES, "the course home must be published")
        # The path page is published, and it is neither a course home nor a
        # lesson. Stating that here means a future guard cannot quietly start
        # classifying it by URL shape: it is two segments deep exactly like a
        # lesson, and it lives under a first segment no course may take.
        for page in PATH_PAGES:
            with self.subTest(path=page):
                self.assertIn(page, REQUIRED_PAGES, "the path page must be published")
                self.assertNotIn(page, COURSE_HOMES, "a path page is not a course home")
                self.assertNotIn(page, LESSON_PAGES, "a path page is not a lesson")
                self.assertNotIn(page, COURSE_PAGES, "a path page is not course material")
                self.assertTrue(
                    page.startswith(PATHS_PREFIX),
                    "a path page lives under %s" % PATHS_PREFIX,
                )
        self.assertEqual(
            len(set(PATH_PAGES)), len(PATH_PAGES), "two paths declare the same page"
        )
        for _title, home, _slugs in ALL_COURSES:
            with self.subTest(course=home):
                self.assertFalse(
                    home.startswith(PATHS_PREFIX) or PATHS_PREFIX.startswith(home),
                    "%s collides with the paths layer at %s" % (home, PATHS_PREFIX),
                )
        # No course home may be a prefix of another: the first path segment
        # must identify the course on its own, or /a/ and /a-b/x/ start
        # answering for each other in guards that match on prefixes. This runs
        # ACROSS paths as well as within one: both paths publish their courses
        # at the top level, so a mathematics slug colliding with a trading slug
        # would be one URL claimed by two builders.
        for _title, home, _slugs in ALL_COURSES:
            for _other_title, other, _other_slugs in ALL_COURSES:
                if home is other:
                    continue
                with self.subTest(home=home, other=other):
                    self.assertFalse(
                        home.startswith(other) or other.startswith(home),
                        "course homes %s and %s are prefix-ambiguous" % (home, other),
                    )
        for url, relative in sorted(REQUIRED_PAGES.items()):
            with self.subTest(url=url):
                self.assertTrue(url.startswith("/") and url.endswith("/"),
                                "a published URL is a directory URL")
                self.assertEqual(url.lstrip("/"), relative[: -len("index.html")],
                                 "URL and source file disagree")
        for url in sorted(LESSON_PAGES):
            with self.subTest(url=url):
                owners = [home for home in COURSE_HOMES if url.startswith(home)]
                self.assertEqual(
                    1,
                    len(owners),
                    "a lesson lives under exactly one course home, %s matched %s"
                    % (url, owners),
                )
                self.assertEqual(
                    2,
                    url.strip("/").count("/") + 1,
                    "a lesson URL is exactly <course>/<lesson>/, got %s" % url,
                )

    def test_declared_assets_are_not_pages(self):
        """The asset map exists so no page check has to be softened for it.

        All seven published schemas are declared here, one line each, and so is
        the capstone's dataset -- which is not a schema at all, but is published
        for the same reason and is not a document either. Every new one is the
        moment the temptation appears to relax an HTML assertion so a JSON file
        can slip through the page sweep; the fix for "this check cannot apply to
        that file" is another declaration, never a weaker check.
        """
        self.assertEqual(
            9,
            len(NON_HTML_ASSETS),
            "the first-party analytics loader, and all seven published JSON "
            "schemas must stay declared: course 2's "
            "trade journal exchange schema, course 3's options trade plan "
            "schema, course 4's indicator rule schema, course 5's volume "
            "and order flow rule schema, course 6's trading risk plan schema, "
            "course 7's trading system specification schema, and course 8's "
            "automated trading system schema -- plus the capstone's published "
            "dataset, which is not a schema but is the file every figure on the "
            "two real-data pages derives from",
        )
        self.assertIn(
            CAPSTONE_DATASET,
            NON_HTML_ASSETS,
            "the capstone dataset is published so the analysis is inspectable; "
            "declare it or stop publishing it",
        )
        for url, relative in sorted(NON_HTML_ASSETS.items()):
            with self.subTest(url=url):
                self.assertNotIn(
                    url, REQUIRED_PAGES, "an asset is not a page; declare it once"
                )
                self.assertFalse(
                    url.endswith("/"), "an asset URL names a file, not a directory"
                )
                self.assertEqual(
                    url.lstrip("/"), relative, "asset URL and source file disagree"
                )

    def test_smoke_client_probes_every_published_page(self):
        from smoke import parse_args, published_paths

        args = parse_args([CANONICAL_ORIGIN])
        probed = set(published_paths(args))
        self.assertEqual(
            set(REQUIRED_PAGES),
            probed,
            "scripts/smoke.py probes a different URL set than this suite declares "
            "(only in smoke: %s; only here: %s). A production smoke run would leave "
            "a published page unchecked."
            % (sorted(probed - set(REQUIRED_PAGES)), sorted(set(REQUIRED_PAGES) - probed)),
        )

    def test_smoke_client_probes_every_published_asset(self):
        """The asset is published, so a whole-site probe must fetch it too.

        It is probed by its own check, not folded into the page sweep: an
        HTML-shaped assertion against a JSON body proves nothing.
        """
        from smoke import parse_args, asset_targets

        args = parse_args([CANONICAL_ORIGIN])
        probed = {path for _check_id, path, _markers in asset_targets(args)}
        self.assertEqual(
            set(NON_HTML_ASSETS),
            probed,
            "scripts/smoke.py probes a different asset set than this suite "
            "declares (only in smoke: %s; only here: %s)"
            % (sorted(probed - set(NON_HTML_ASSETS)), sorted(set(NON_HTML_ASSETS) - probed)),
        )

    def test_smoke_declares_lessons_in_the_order_content_renders_them(self):
        """smoke.py's per-course lesson tuples must be in content order.

        smoke.py is standard-library only on purpose: it is the client that
        verifies a DEPLOYED site, so it cannot import content/. That leaves its
        course tuples hand-maintained, and a hand-maintained copy of an order
        can drift from the order without anything noticing -- the URL-set tests
        above compare sets, and a set does not have an order.

        It already drifted once, and the damage landed somewhere else entirely.
        The release contract's per-lesson descriptions were generated from this
        ordering, so sixteen Algebra lessons were described by a position they
        no longer occupied: order-of-operations as "lesson 03" where the reader
        meets it second. Right when written, silently wrong after the course was
        reordered, and invisible because nothing re-reads a description.

        So: compare the order, not just the set.
        """
        import smoke
        sys.path.insert(0, str(REPO_ROOT / "content"))
        declared = {
            "algebra": getattr(smoke, "ALGEBRA_COURSES", ()),
            "discrete_math": getattr(smoke, "MATH_COURSES", ()),
            "system_design": getattr(smoke, "SYSDESIGN_COURSES", ()),
            "algorithms": getattr(smoke, "ALGO_COURSES", ()),
            "operations_research": getattr(smoke, "OR_COURSES", ()),
            "philosophy": getattr(smoke, "PHIL_COURSES", ()),
            "english": getattr(smoke, "ENG_COURSES", ()),
            "differential_equations": getattr(smoke, "DE_COURSES", ()),
            "capital": getattr(smoke, "CAP_COURSES", ()),
            "phenomenology": getattr(smoke, "PHEN_COURSES", ()),
            "reading": getattr(smoke, "READ_COURSES", ()),
            "code_complete": getattr(smoke, "CC_COURSES", ()),
            "enterprise_patterns": getattr(smoke, "EAA_COURSES", ()),
            "intro_algorithms": getattr(smoke, "ITA_COURSES", ()),
            "domain_driven_design": getattr(smoke, "DDD_COURSES", ()),
            "design_patterns": getattr(smoke, "GOF_COURSES", ()),
            "accelerate": getattr(smoke, "ACC_COURSES", ()),
            "wealth_of_nations": getattr(smoke, "WON_COURSES", ()),
            "leviathan": getattr(smoke, "LEV_COURSES", ()),
        }
        for package, courses in declared.items():
            if not courses:
                continue
            path = importlib.import_module(package).PATH
            by_slug = {c["slug"]: [l["slug"] for l in c["lessons"]]
                       for c in path["courses"]}
            for slug, _title, lessons in courses:
                with self.subTest(package=package, course=slug):
                    self.assertIn(slug, by_slug,
                                  "%s declares a course content does not have" % slug)
                    self.assertEqual(
                        by_slug[slug], list(lessons),
                        "smoke.py lists %s's lessons in a different order than "
                        "content/%s renders them; a generator keyed on this "
                        "order will number lessons wrongly" % (slug, package),
                    )

    def test_smoke_check_ids_are_release_contract_check_ids(self):
        """One smoke report line maps onto one acceptance check, by id.

        The two files already agree on the URL SET (the tests above). They also
        have to agree on the NAME of each check, because that is what makes a
        failing smoke line traceable to the contract clause it violates -- and
        because release/contract.schema.json caps a check id at 72 characters
        while nothing caps a lesson slug. Course 8's lesson 16 slug is long
        enough to exceed the cap, so smoke.py shortens that one id deliberately;
        if the shortening ever drifts from the contract, the two files name the
        same page differently and this fails rather than shipping.
        """
        from smoke import (
            parse_args, lesson_targets, course_home_targets, asset_targets,
            path_page_targets, capstone_page_targets,
        )

        args = parse_args([CANONICAL_ORIGIN])
        probed = {
            check_id
            for check_id, _path, _markers in (
                lesson_targets(args) + course_home_targets(args)
                + asset_targets(args) + path_page_targets(args)
                + capstone_page_targets(args)
            )
        }
        for name in ("contract.json", "contract.example.json"):
            path = REPO_ROOT / "release" / name
            with self.subTest(contract=name):
                if not path.is_file():
                    self.skipTest("no release/%s in this checkout" % name)
                document = json.loads(path.read_text(encoding="utf-8"))
                declared = {
                    check["id"]
                    for check in document["acceptance"]["checks"]
                    if check.get("scope") == "public"
                }
                missing = sorted(probed - declared)
                self.assertEqual(
                    [],
                    missing,
                    "scripts/smoke.py reports check id(s) %s that release/%s does "
                    "not declare; a failing smoke line would name a contract "
                    "clause that does not exist" % (missing, name),
                )
                overlong = sorted(i for i in declared if len(i) > 72)
                self.assertEqual(
                    [],
                    overlong,
                    "release/%s declares check id(s) longer than the 72 characters "
                    "release/contract.schema.json allows: %s" % (name, overlong),
                )

    def test_smoke_probes_the_capstone_with_real_data_markers(self):
        """The served capstone must prove the notice that is TRUE about it.

        A page check whose markers include the synthetic-examples disclaimer
        would demand a false sentence from these two pages; one that dropped the
        disclaimer and asked for nothing in its place would accept a real-data
        analysis served with no notice and no date at all. So the markers are
        asserted here: the real-data phrases AND the as-of date, and NOT the
        course disclaimer.
        """
        from smoke import parse_args, capstone_page_targets, DISCLAIMER_MARKER

        args = parse_args([CANONICAL_ORIGIN])
        targets = capstone_page_targets(args)
        self.assertEqual(
            set(REAL_DATA_PAGES),
            {path for _check_id, path, _markers in targets},
            "scripts/smoke.py probes a different set of real-data pages than "
            "this suite declares",
        )
        for check_id, path, markers in targets:
            with self.subTest(page=path):
                joined = " ".join(markers)
                self.assertIn(
                    CAPSTONE_AS_OF,
                    joined,
                    "%s is probed without its as-of date; a served page that "
                    "lost its date would pass" % check_id,
                )
                for phrase in ("real market data", "not a trade signal"):
                    self.assertIn(
                        phrase,
                        joined,
                        "%s is probed without the phrase %r" % (check_id, phrase),
                    )
                self.assertNotIn(
                    DISCLAIMER_MARKER,
                    markers,
                    "%s demands the course disclaimer of a page built from real "
                    "market data" % check_id,
                )

    def test_release_contract_accepts_every_published_page(self):
        for name in ("contract.json", "contract.example.json"):
            path = REPO_ROOT / "release" / name
            with self.subTest(contract=name):
                if not path.is_file():
                    self.skipTest("no release/%s in this checkout" % name)
                document = json.loads(path.read_text(encoding="utf-8"))
                checked = {
                    check["path"]
                    for check in document["acceptance"]["checks"]
                    if check.get("scope") == "public"
                }
                published = set(REQUIRED_PAGES) | set(NON_HTML_ASSETS)
                missing = sorted(published - checked)
                self.assertEqual(
                    [],
                    missing,
                    "release/%s declares no public acceptance check for %s; a release "
                    "would be accepted without ever fetching those pages" % (name, missing),
                )
                # Bidirectional on purpose: a one-way check would let a retired
                # URL linger in the contract forever, quietly asserting a page
                # that is no longer published.
                stale = sorted(checked - published - {UNKNOWN_PATH_CHECK})
                self.assertEqual(
                    [],
                    stale,
                    "release/%s declares public acceptance checks for %s, which the "
                    "site does not publish; the contract has drifted from the tree"
                    % (name, stale),
                )

    def test_the_release_schema_requires_every_declared_check_by_name(self):
        """The schema is the guard on the contract; it has to name every check.

        release/contract.schema.json does not merely count checks: it carries one
        `contains` clause per required id, so a check cannot be dropped, renamed
        or swapped for another and still validate. That only holds while the
        clause list keeps up with the tree. Course 8 landed with its eighteen
        checks written into both contract documents and NONE of them required by
        the schema, which validated cleanly and would have kept validating with
        the whole course missing from the acceptance matrix -- a guard that
        cannot fail. This asserts the list is exhaustive in both directions, and
        that minItems agrees with it, so the next course cannot repeat it.
        """
        schema_path = REPO_ROOT / "release" / "contract.schema.json"
        if not schema_path.is_file():
            self.skipTest("no release/contract.schema.json in this checkout")
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        checks = schema["properties"]["acceptance"]["properties"]["checks"]
        required = [
            clause["contains"]["properties"]["id"]["const"]
            for clause in checks["allOf"]
        ]
        self.assertEqual(
            len(set(required)),
            len(required),
            "release/contract.schema.json requires the same check id twice",
        )
        self.assertEqual(
            len(required),
            checks["minItems"],
            "minItems (%d) and the required-id list (%d) disagree; the count and "
            "the names must describe the same matrix"
            % (checks["minItems"], len(required)),
        )
        for name in ("contract.json", "contract.example.json"):
            path = REPO_ROOT / "release" / name
            with self.subTest(contract=name):
                if not path.is_file():
                    self.skipTest("no release/%s in this checkout" % name)
                document = json.loads(path.read_text(encoding="utf-8"))
                declared = [check["id"] for check in document["acceptance"]["checks"]]
                unguarded = sorted(set(declared) - set(required))
                self.assertEqual(
                    [],
                    unguarded,
                    "release/%s declares check(s) %s that release/contract.schema.json "
                    "does not require by name; they could be deleted from the "
                    "contract and it would still validate" % (name, unguarded),
                )
                phantom = sorted(set(required) - set(declared))
                self.assertEqual(
                    [],
                    phantom,
                    "release/contract.schema.json requires check id(s) %s that "
                    "release/%s does not declare; the schema would reject a "
                    "contract that matches the published tree" % (phantom, name),
                )


class TestSelfContainment(SiteFixture):
    def test_pages_reference_no_external_origin(self):
        """Every page but the two sign-in pages reaches nothing.

        Those two are allowed exactly the identity provider and Graph, listed in
        AUTH_ORIGINS, because OAuth is a conversation and there is no way to have
        one silently. The allowance is per ORIGIN and per PAGE: a lesson that
        started calling login.microsoftonline.com still fails here, and so would
        a sign-in page that reached anywhere else.
        """
        for doc in self.documents:
            url = served_path(doc.path)
            is_auth = url in AUTH_PAGES
            allowed = {CANONICAL_HOST} | (AUTH_ORIGINS if is_auth else frozenset())
            with self.subTest(page=str(doc.path.relative_to(REPO_ROOT))):
                violations = scan_self_containment(doc.text, allowed)
                if is_auth:
                    # The scanner reports a runtime call by PRIMITIVE as well as
                    # by origin, and a sign-in page necessarily makes one. The
                    # origin allowance above is what bounds where it may go; this
                    # drops only the primitive report, and only on these two
                    # pages, so any OTHER violation on them still fails.
                    violations = [v for v in violations
                                  if "runtime network call" not in v]
                self.assertEqual(
                    [], violations, "self-containment violations:\n  " + "\n  ".join(violations)
                )

    def test_the_only_script_src_is_the_analytics_loader(self):
        """All JavaScript is inline except the one reviewed loader tag."""
        for doc in self.documents:
            for tag, attr, value, line in doc.urls:
                if tag != "script" or attr != "src":
                    continue
                with self.subTest(page=str(doc.path.relative_to(REPO_ROOT)), line=line):
                    self.assertRegex(value, r"^(?:\.\./)*analytics\.js$",
                                     "<script src=%r> is forbidden; only the analytics loader "
                                     "may be an external script" % value)

    def test_pages_have_no_base_tag(self):
        for doc in self.documents:
            with self.subTest(page=str(doc.path.relative_to(REPO_ROOT))):
                self.assertFalse(
                    doc.has_base,
                    "<base> rewrites every relative URL and breaks subpath serving",
                )

    def test_scanner_detects_planted_violations(self):
        """The invariant checker must not be silently inert."""
        planted = {
            "remote script": '<script src="https://cdn.example.com/a.js"></script>',
            "remote stylesheet": '<link rel="stylesheet" href="https://cdn.example.com/a.css">',
            "remote @import": '<style>@import url("https://cdn.example.com/a.css");</style>',
            "remote css url()": "<style>body{background:url(https://cdn.example.com/i.png)}</style>",
            "protocol relative": '<img src="//cdn.example.com/i.png">',
            "preconnect": '<link rel="preconnect" href="https://fonts.gstatic.com">',
            "fetch call": "<script>fetch('/x')</script>",
            "XHR": "<script>new XMLHttpRequest()</script>",
            "websocket": "<script>new WebSocket('wss://x.example')</script>",
            "base tag": '<base href="/">',
            "remote svg use": '<svg><use href="https://icons.example.com/s.svg#i"/></svg>',
            "remote og:image": '<meta property="og:image" content="https://cdn.example.org/c.png">',
        }
        for label, fragment in sorted(planted.items()):
            with self.subTest(planted=label):
                found = scan_self_containment(
                    "<!doctype html><html><head>%s</head><body></body></html>" % fragment,
                    {CANONICAL_HOST},
                )
                self.assertTrue(found, "scanner failed to detect a planted %s" % label)

    def test_scanner_accepts_a_clean_document(self):
        clean = (
            "<!doctype html><html><head>"
            '<link rel="canonical" href="%s/">'
            "<style>body{background:url(data:image/png;base64,AAAA)}</style>"
            "</head><body><a href=\"./market-structure/\">go</a>"
            "<script>var x=1;</script></body></html>" % CANONICAL_ORIGIN
        )
        self.assertEqual([], scan_self_containment(clean, {CANONICAL_HOST}))


class TestAnalytics(SiteFixture):
    """Google Analytics 4: one reviewed exception, bounded on every side.

    The loader is a first-party file, every ordinary page references it in one
    exact form, it is the only file that names a Google URL, the sign-in pages
    never load it, the main CSP gains exactly the Google origins and the
    sign-in CSP gains none, and the one event fires when a reader MARKS a
    lesson -- never on page load and never on unmarking.
    """

    def loader_text(self):
        return (SITE_ROOT / ANALYTICS_LOADER.lstrip("/")).read_text(encoding="utf-8")

    def test_loader_is_configured_and_es5(self):
        text = self.loader_text()
        self.assertIn("var GA_ID = '%s';" % ANALYTICS_MEASUREMENT_ID, text)
        self.assertIn("var STORAGE_KEY = '%s';" % ANALYTICS_STORAGE_KEY, text)
        self.assertIn("var BANNER_SCOPE = 'europe';", text)
        self.assertNotIn("__GA_ID__", text)
        self.assertNotIn("__STORAGE_KEY__", text)
        for label, pattern in (("arrow function", r"=>"), ("let", r"\blet\s"),
                               ("const", r"\bconst\s"), ("template literal", r"`"),
                               ("eval", r"\beval\s*\("), ("Function constructor", r"new\s+Function\b")):
            with self.subTest(construct=label):
                self.assertIsNone(re.search(pattern, text), "analytics.js must stay ES5: %s" % label)

    def test_loader_names_only_the_gtag_url(self):
        text = self.loader_text()
        urls = re.findall(r"https?://[^\s'\"<>)]+", text)
        self.assertEqual([ANALYTICS_GTAG_URL + "?id="], urls,
                         "analytics.js may name Google's loader and nothing else")
        self.assertIsNone(re.search(r"\bfetch\s*\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource", text))
        self.assertIn("allow_google_signals: false", text)
        self.assertIn("allow_ad_personalization_signals: false", text)
        self.assertIn("gpcOn() || choice === 'denied'", text, "GPC and a decline must stop it")

    def test_every_ordinary_page_loads_the_loader_once(self):
        for doc in self.documents:
            url = served_path(doc.path)
            if url in AUTH_PAGES:
                continue
            with self.subTest(page=url):
                tags = ANALYTICS_TAG_RE.findall(doc.text)
                self.assertEqual(1, len(tags), "expected exactly one analytics loader tag")
                head = HEAD_RE.search(doc.text)
                self.assertTrue(head and ANALYTICS_TAG_RE.search(head.group(1)),
                                "the loader belongs in <head>")
                depth = len([part for part in url.split("/") if part])
                self.assertEqual("../" * depth, tags[0], "the loader path must reach the site root")

    def test_no_page_names_a_google_origin(self):
        """Only analytics.js talks to Google; a page never does, directly."""
        for doc in self.documents:
            with self.subTest(page=served_path(doc.path)):
                for needle in ("googletagmanager", "google-analytics", "analytics.google.com"):
                    self.assertNotIn(needle, doc.text)

    def test_sign_in_pages_never_load_analytics(self):
        """An OAuth callback URL can carry an authorization code; analytics
        records the page URL. So neither sign-in page may load it -- not by
        tag, not by name, not by calling the API it would define."""
        by_url = {served_path(doc.path): doc for doc in self.documents}
        for url in AUTH_PAGES:
            with self.subTest(page=url):
                text = by_url[url].text
                for needle in ("analytics.js", "siteAnalytics", "googletagmanager",
                               "google-analytics", "gtag("):
                    self.assertNotIn(needle, text)
        # The pages are rendered by chrome.head(); the page kinds it excludes
        # must be exactly the two the sign-in pages use.
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from mathpath import chrome
        self.assertEqual(frozenset({"auth", "progress"}), chrome.NO_ANALYTICS_PAGE_KINDS)
        for url, kind in (("/oauth2/spa/callback/", "auth"), ("/progress/", "progress")):
            self.assertIn('data-page-kind="%s"' % kind, by_url[url].text)

    def caddy_policies(self):
        text = (REPO_ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
        policies = re.findall(r'Content-Security-Policy "([^"]+)"', text)
        self.assertEqual(2, len(policies), "expected the main policy and the @signin policy")
        signin = re.search(r"@signin path ([^\n]+)", text)
        self.assertIsNotNone(signin)
        return policies[0], policies[1], signin.group(1).split()

    @staticmethod
    def directives(policy):
        out = {}
        for part in policy.split(";"):
            words = part.split()
            if words:
                out[words[0]] = words[1:]
        return out

    def test_main_csp_gains_exactly_the_google_origins(self):
        main, _signin, _paths = self.caddy_policies()
        found = self.directives(main)
        before = {
            "default-src": ["'none'"], "base-uri": ["'none'"], "form-action": ["'none'"],
            "frame-ancestors": ["'none'"], "img-src": ["'self'", "data:"],
            "style-src": ["'self'", "'unsafe-inline'"], "script-src": ["'self'", "'unsafe-inline'"],
            "font-src": ["'self'"], "connect-src": ["'self'"], "media-src": ["'self'"],
        }
        expected = {k: v + list(ANALYTICS_CSP_ORIGINS.get(k, ())) for k, v in before.items()}
        self.assertEqual(expected, found)
        self.assertNotIn("'unsafe-eval'", main)

    def test_signin_csp_carries_no_google_origin(self):
        _main, signin, paths = self.caddy_policies()
        self.assertEqual(["/oauth2/spa/callback/*", "/progress/*"], paths,
                         "the sign-in policy must keep covering both sign-in routes")
        for needle in ("google", "googletagmanager"):
            self.assertNotIn(needle, signin)
        self.assertEqual(
            ["'self'", "https://login.microsoftonline.com", "https://graph.microsoft.com"],
            self.directives(signin)["connect-src"])

    def test_consent_key_collides_with_no_other_storage_key(self):
        """The consent choice must not be read or overwritten as progress, and
        the OneDrive sync must never carry it."""
        keys = set()
        for doc in self.documents:
            keys.update(m.group(2) for m in STORAGE_LITERAL_KEY_RE.finditer(doc.text))
            keys.update(re.findall(r"""var\s+[A-Z_]*KEY\s*=\s*['"]([^'"]+)['"]""", doc.text))
        self.assertIn("learn-progress", keys, "the key scan must see the progress key")
        self.assertNotIn(ANALYTICS_STORAGE_KEY, keys)
        progress_page = (SITE_ROOT / "progress" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn(ANALYTICS_STORAGE_KEY, progress_page)

    def test_lesson_complete_fires_on_marking_only(self):
        """Run the shipped LESSON_JS with a stub DOM: nothing on load, one event
        with the three slugs on marking, nothing on unmarking."""
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from mathpath import progress
        script = progress.PROGRESS_JS + progress.LESSON_JS % {
            "id": json.dumps("logic-and-proof/propositions-and-truth-values"),
            "subject": json.dumps("discrete-math")}
        harness = """
var store = {}, events = [], handler = null;
var el = { classList: { toggle: function () {} }, setAttribute: function () {},
           addEventListener: function (n, f) { if (n === 'click') handler = f; }, textContent: '' };
global.window = global; global.localStorage = {
  getItem: function (k) { return store.hasOwnProperty(k) ? store[k] : null; },
  setItem: function (k, v) { store[k] = String(v); } };
global.document = { getElementById: function () { return el; } };
global.siteAnalytics = { event: function (n, p) { events.push([n, p]); } };
%s
var onLoad = events.length;
handler(); var afterMark = events.slice();
handler(); var afterUnmark = events.length;
console.log(JSON.stringify({onLoad: onLoad, afterMark: afterMark, afterUnmark: afterUnmark}));
""" % script
        out = subprocess.run([node, "-e", harness], capture_output=True, text=True, check=True)
        result = json.loads(out.stdout)
        self.assertEqual(0, result["onLoad"], "nothing may be sent on page load")
        self.assertEqual([["lesson_complete", {"subject": "discrete-math", "course": "logic-and-proof",
                                               "lesson": "propositions-and-truth-values"}]],
                         result["afterMark"])
        self.assertEqual(1, result["afterUnmark"], "unmarking sends nothing")

    def test_trading_lessons_name_their_subject(self):
        for doc in self.documents:
            url = served_path(doc.path)
            if url not in LESSON_PAGES or not url.startswith(tuple(h for _t, h, _s in COURSES)):
                continue
            with self.subTest(page=url):
                self.assertIn('var subject = "trading";', doc.text)


class TestPrivacyPage(SiteFixture):
    """/privacy/ says what the analytics collects, and every footer reaches it.

    The page is the disclosure the analytics exception (TestAnalytics) depends
    on, so its load-bearing statements are pinned here: what is counted, the
    cookies and their lifetime, Europe asked first, Global Privacy Control,
    no ads, retention, Google as processor, progress staying in the browser,
    the OneDrive sign-in being separate, the choice control, the JavaScript-off
    sentence and the placeholder contact that David must still supply.
    """

    def page(self):
        return (SITE_ROOT / source_of(PRIVACY_PAGE)).read_text(encoding="utf-8")

    def test_page_states_what_is_collected_and_what_is_not(self):
        text = html.unescape(re.sub(r"\s+", " ", self.page()))
        for needle in (
            "Google Analytics 4", ANALYTICS_MEASUREMENT_ID, "country and city",
            "device type and browser type", "how a visitor arrived", "lesson_complete",
            "_ga</code>", "_ga_%s" % ANALYTICS_MEASUREMENT_ID[2:], "up to 2 years",
            "the EEA, the UK and Switzerland", "Global Privacy Control",
            "No advertising", "Google signals are off", "ad personalisation is off",
            "does not store full IP addresses", "14 months", "processor",
            'href="https://policies.google.com/privacy"',
            'href="https://tools.google.com/dlpage/gaoptout"',
            "Analytics does not receive them", "optional and separate from analytics",
            "Analytics does not run on the Progress page or on the sign-in page",
            "With JavaScript off, analytics never runs",
            "hello@hireanai.net", "Last updated 2026-12-23",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_choice_control_is_wired_to_the_loader(self):
        text = self.page()
        for element in ('id="analyticsChoice"', 'id="analyticsChoiceState"',
                        'id="analyticsAccept"', 'id="analyticsDecline"'):
            self.assertIn(element, text)
        self.assertRegex(text, r'id="analyticsChoice"[^>]*\shidden>',
                         "the control is hidden until its script runs")
        for call in ("api.choice()", "api.setChoice(value)", "choose('granted')", "choose('denied')",
                     "DOMContentLoaded"):
            self.assertIn(call, text)
        self.assertNotRegex(text, r"\son[a-z]+\s*=", "no inline event handler attributes")
        self.assertNotRegex(text, r"<[a-z][^>]*\sstyle\s*=", "no inline style attributes")

    def test_every_footer_links_to_the_privacy_page(self):
        for doc in self.documents:
            url = served_path(doc.path)
            footer = footer_markup(doc.text)
            if not footer:
                continue
            depth = len([part for part in url.split("/") if part])
            with self.subTest(page=url):
                self.assertIn('<p class="footer-privacy"><a href="%sprivacy/">Privacy</a></p>'
                              % ("../" * depth), footer)


class TestSubpathSafety(SiteFixture):
    def test_no_absolute_asset_paths(self):
        for doc in self.documents:
            for tag, attr, value, line in doc.urls:
                if not value.startswith("/") or value.startswith("//"):
                    continue
                with self.subTest(page=str(doc.path.relative_to(REPO_ROOT)), line=line):
                    self.fail(
                        "root-relative URL <%s %s=%r> at line %d: use a document-relative "
                        "path so the page keeps working under any prefix"
                        % (tag, attr, value, line)
                    )

    def test_relative_links_resolve_to_real_files(self):
        for doc in self.documents:
            page = str(doc.path.relative_to(REPO_ROOT))
            for tag, attr, value, line in doc.urls:
                if not is_internal_relative(value):
                    continue
                target = value.split("#", 1)[0].split("?", 1)[0]
                if not target:
                    continue
                with self.subTest(page=page, url=value, line=line):
                    resolved = (doc.path.parent / target).resolve()
                    self.assertTrue(
                        str(resolved).startswith(str(SITE_ROOT)),
                        "link escapes the document root: %r -> %s" % (value, resolved),
                    )
                    if target.endswith("/") or resolved.is_dir():
                        resolved = resolved / "index.html"
                    self.assertTrue(
                        resolved.is_file(),
                        "<%s %s=%r> at line %d resolves to %s, which does not exist"
                        % (tag, attr, value, line, resolved),
                    )

    def test_in_page_anchors_resolve(self):
        for doc in self.documents:
            page = str(doc.path.relative_to(REPO_ROOT))
            for tag, attr, value, line in doc.urls:
                if not value.startswith("#") or value == "#":
                    continue
                fragment = urllib.parse.unquote(value[1:])
                with self.subTest(page=page, anchor=value, line=line):
                    self.assertIn(
                        fragment,
                        doc.ids,
                        "<%s %s=%r> at line %d points at an id that does not exist on the page"
                        % (tag, attr, value, line),
                    )


class TestPageMetadata(SiteFixture):
    def test_pages_declare_title_description_and_canonical(self):
        for doc in self.documents:
            page = str(doc.path.relative_to(REPO_ROOT))
            with self.subTest(page=page):
                self.assertTrue((doc.title or "").strip(), "missing a non-empty <title>")
                self.assertTrue(
                    (doc.description or "").strip(), 'missing <meta name="description">'
                )
                self.assertTrue(doc.canonical, 'missing <link rel="canonical">')
                self.assertTrue(
                    (doc.lang or "").strip(), "missing a lang attribute on <html>"
                )

    def test_canonical_matches_the_published_url(self):
        for doc in self.documents:
            page = str(doc.path.relative_to(REPO_ROOT))
            with self.subTest(page=page):
                expected = CANONICAL_ORIGIN + served_path(doc.path)
                self.assertEqual(
                    expected,
                    doc.canonical,
                    "canonical URL disagrees with where the file is published; "
                    "one of the two is wrong",
                )

    def test_canonical_never_claims_the_apex(self):
        """geterdone.io is a separate live site this platform does not control."""
        for doc in self.documents:
            page = str(doc.path.relative_to(REPO_ROOT))
            with self.subTest(page=page):
                host = urllib.parse.urlsplit(doc.canonical or "").hostname or ""
                self.assertEqual(
                    CANONICAL_HOST,
                    host,
                    "canonical host must be %s, got %r" % (CANONICAL_HOST, host),
                )


class TestContent(SiteFixture):
    def test_course_pages_retain_the_disclaimer(self):
        """Every course page teaches trading with synthetic data and must say so.

        That is all eight course homes as well as all 118 lessons: a course home
        is not an exempt landing page, it sells the same material.

        BOTH halves of the notice are asserted. "Educational use only" alone was
        the whole check once, which a page could satisfy while dropping the part
        a reader actually relies on -- that the charts are synthetic and are not
        signals. All 126 course pages carry the full sentence today, so it is
        pinned here rather than left to review.

        Two kinds of page are excluded, and both BY NAME, never by URL shape:

          * the two shared-chrome pages. They are not trading material -- the
            same frame is meant to hold a mathematics path next -- so a trading
            disclaimer is not theirs to carry, and a subject-specific notice on a
            subject-agnostic page is what TestSharedChromeIsSubjectAgnostic
            forbids;
          * the declared REAL_DATA_PAGES. The synthetic sentence would be FALSE
            on them, and they are held to the strictly larger requirement in
            TestRealDataPages instead: the real-data notice, phrase by phrase,
            the as-of date in the body, and a ban on claiming to be synthetic.

        Checked two ways on purpose: every DECLARED course page must be present (a
        lesson that vanished cannot pass by not being iterated), and every
        PUBLISHED page that is neither chrome nor a declared real-data page must
        carry the disclaimer (a page added without touching REQUIRED_PAGES is
        still covered).
        """
        by_url = {served_path(doc.path): doc for doc in self.documents}
        missing = sorted(set(COURSE_PAGES) - set(by_url))
        self.assertEqual(
            [],
            missing,
            "declared course pages are not published: %s" % missing,
        )
        course_pages = [
            (url, doc)
            for url, doc in sorted(by_url.items())
            if url not in SHARED_CHROME_PAGES and url not in REAL_DATA_PAGES
            and url not in AUTH_PAGES
        ]
        self.assertTrue(course_pages, "no course page found under %s" % SITE_ROOT)
        self.assertEqual(
            1685,
            len(course_pages),
            "one hundred and eighty course homes and 1505 lessons carry a material "
            "disclaimer; found %d pages, so a page has been added or removed "
            "without being declared" % len(course_pages),
        )
        for url, doc in course_pages:
            page = str(doc.path.relative_to(REPO_ROOT))
            # Which path a page belongs to is decided by its OWNING COURSE HOME,
            # never by its URL shape. Both paths publish their courses at the top
            # level, so the first segment carries no subject information at all.
            owners = [home for home in COURSE_HOMES if url.startswith(home)]
            with self.subTest(page=page):
                self.assertEqual(
                    1, len(owners),
                    "a course page belongs to exactly one course home, %s matched %s"
                    % (url, owners),
                )
                path_page = PATH_OF_COURSE[owners[0]]
                label, pattern = PATH_MATERIAL_DISCLAIMER[path_page]
                self.assertRegex(
                    doc.text,
                    DISCLAIMER_RE,
                    "course page lost its educational-use disclaimer",
                )
                self.assertRegex(
                    doc.text,
                    pattern,
                    "course page on the %s path lost %s. What a course page "
                    "promises its reader depends on the subject: a trading "
                    "lesson must say its charts are synthetic, and a mathematics "
                    "lesson must say a worked example is not a proof. Carrying "
                    "the other path's sentence is worse than carrying none, "
                    "because it is a sentence the reader trusts."
                    % (path_page, label),
                )
                # ...and it must NOT carry the other path's promise, which would
                # be a false statement about this material.
                for other_page, (other_label, other_pattern) in sorted(
                    PATH_MATERIAL_DISCLAIMER.items()
                ):
                    if other_page == path_page:
                        continue
                    self.assertNotRegex(
                        doc.text,
                        other_pattern,
                        "a page on the %s path carries %s, which belongs to %s "
                        "and is not true here"
                        % (path_page, other_label, other_page),
                    )

    def test_no_secret_like_strings(self):
        for path in sorted(p for p in SITE_ROOT.rglob("*") if p.is_file()):
            text = read_text_or_none(path)
            if text is None:
                continue
            for label, pattern in SECRET_PATTERNS:
                match = pattern.search(text)
                with self.subTest(file=str(path.relative_to(REPO_ROOT)), kind=label):
                    if match:
                        self.fail(
                            "possible %s at offset %d: %r"
                            % (label, match.start(), match.group(0)[:40])
                        )

    def test_secret_scanner_detects_planted_secrets(self):
        planted = [
            "AKIA" + "A" * 16,
            "ghp_" + "b" * 36,
            'api_key = "abcdefghijklmnop"',
            "-----BEGIN RSA PRIVATE KEY-----",
            "postgres://user:hunter2@db.example/app",
        ]
        for sample in planted:
            with self.subTest(sample=sample[:24]):
                self.assertTrue(
                    any(pattern.search(sample) for _, pattern in SECRET_PATTERNS),
                    "secret scanner missed a planted credential",
                )

    def test_secret_scanner_tolerates_ordinary_prose(self):
        benign = "DESIGN TOKENS - copied verbatim from the lesson page. Token colors: #36d6e7."
        for label, pattern in SECRET_PATTERNS:
            with self.subTest(kind=label):
                self.assertIsNone(pattern.search(benign))


class TestRealDataPages(SiteFixture):
    """The dated capstone: real data, and a notice that is TRUE about real data.

    Every other page in this library teaches with synthetic series and says so.
    These two analyse a real listed security over a real, closed window, so the
    synthetic sentence would be a false statement on them -- and the sentence a
    reader trusts is exactly the one that must never be false.

    The exemption from that sentence is therefore paired with a LARGER
    obligation, asserted here:

      * the real-data notice, phrase by phrase -- real market data, not
        investment advice, not a trade signal, and the point-in-time framing;
      * the as-of date, in the page BODY, because the analysis ages and a reader
        arriving months later must read it as history rather than as a view of
        today;
      * a ban on carrying the synthetic sentence at all, so a page cannot hold
        both notices and let a reader pick.

    And the set itself is guarded: it may name only published pages, it may
    never name course material, and a page in it that carries NEITHER notice
    fails. An exemption that could be pointed at a lesson would be a hole in the
    disclaimer, not an exception to it.
    """

    def real_data_documents(self):
        by_url = {served_path(doc.path): doc for doc in self.documents}
        pages = []
        for url in REAL_DATA_PAGES:
            doc = by_url.get(url)
            self.assertIsNotNone(
                doc,
                "%s is declared in REAL_DATA_PAGES but is not published. The "
                "exemption may only name pages that exist: an exemption for a "
                "page nobody can open is a rule with nothing behind it." % url,
            )
            pages.append((url, doc))
        return pages

    # -- the set is declared, published, and never course material -----------

    def test_the_exemption_names_only_published_non_course_pages(self):
        self.assertTrue(REAL_DATA_PAGES, "the declared set must not be empty")
        self.assertEqual(
            len(set(REAL_DATA_PAGES)),
            len(REAL_DATA_PAGES),
            "the same page is declared twice",
        )
        for url in REAL_DATA_PAGES:
            with self.subTest(url=url):
                self.assertIn(
                    url,
                    REQUIRED_PAGES,
                    "a real-data page is a published page like any other",
                )
                self.assertNotIn(
                    url,
                    COURSE_PAGES,
                    "%s is course material AND exempt from the course "
                    "disclaimer, which is the loophole this set exists not to "
                    "be" % url,
                )
                self.assertNotIn(
                    url, LESSON_PAGES, "a real-data page is not a lesson"
                )
                self.assertNotIn(
                    url, COURSE_HOMES, "a real-data page is not a course home"
                )
                self.assertNotIn(
                    url,
                    SHARED_CHROME_PAGES,
                    "chrome is subject-agnostic; a dated analysis of one "
                    "security is the opposite of that",
                )
                self.assertTrue(
                    url.startswith(PATH_PAGE),
                    "the capstone belongs to the path as a whole and is "
                    "published beneath %s, got %s" % (PATH_PAGE, url),
                )
        for _title, home, slugs in ALL_COURSES:
            with self.subTest(course=home):
                self.assertNotIn(
                    home,
                    REAL_DATA_PAGES,
                    "a course home may never be exempted from the "
                    "synthetic-examples disclaimer",
                )
                for slug in slugs:
                    self.assertNotIn(
                        lesson_url(home, slug),
                        REAL_DATA_PAGES,
                        "a lesson may never be exempted from the "
                        "synthetic-examples disclaimer",
                    )

    # -- what those pages must say ------------------------------------------

    def test_real_data_pages_carry_the_real_data_disclaimer(self):
        for url, doc in self.real_data_documents():
            with self.subTest(page=url):
                missing = missing_real_data_phrases(doc.text)
                self.assertEqual(
                    [],
                    missing,
                    "%s is exempt from the synthetic-examples disclaimer because "
                    "its data is real, and it does not carry what it owes "
                    "instead. Missing: %s. The notice has to state that the data "
                    "is real market data, that this is not investment advice, "
                    "that it is not a trade signal, that it is a point-in-time "
                    "view rather than a live one, and it has to name the as-of "
                    "date in the body." % (url, ", ".join(missing)),
                )

    def test_real_data_pages_state_the_as_of_date_above_the_analysis(self):
        """The date is in the BODY, not only in <title>.

        The analysis is a snapshot of one weekend. A date that lives only in the
        tab is invisible to the reader who scrolled, and this is the page where
        a reader mistaking a snapshot for a current view is the whole risk.
        """
        for url, doc in self.real_data_documents():
            with self.subTest(page=url):
                copy = body_text(doc.text)
                self.assertRegex(
                    copy,
                    AS_OF_DATE_RE,
                    "%s does not state its as-of date (%s) in the page body. A "
                    "dated analysis that is undated where a reader reads is a "
                    "page that ages into a false present-tense claim."
                    % (url, CAPSTONE_AS_OF),
                )
                title = doc.title or ""
                self.assertNotEqual(
                    "",
                    body_text(doc.text).replace(title, "").strip(),
                    "%s has no body copy at all" % url,
                )

    def test_real_data_pages_never_claim_their_charts_are_synthetic(self):
        """The exemption is a ban, not a choice between two notices."""
        for url, doc in self.real_data_documents():
            with self.subTest(page=url):
                self.assertNotRegex(
                    doc.text,
                    SYNTHETIC_DISCLAIMER_RE,
                    "%s carries the synthetic-examples disclaimer. It analyses "
                    "real market data, so that sentence is false there, and a "
                    "page carrying both notices lets a reader believe whichever "
                    "one they saw first." % url,
                )

    # -- the exemption cannot be used as a loophole -------------------------

    def test_a_real_data_page_carrying_neither_disclaimer_fails(self):
        """The scanner must reject the page the exemption would otherwise shelter.

        This is the whole risk of a declared exception: the page stops being
        checked for the sentence it is exempt from, and nothing checks it for the
        sentence it owes instead. Planted documents, so the guard is proven
        against the defect itself rather than against whatever happens to be on
        disk today.
        """
        neither = (
            "<!doctype html><html><head><title>IREN, %s</title></head>"
            "<body><h1>IREN</h1><p>Fifty sessions, read end to end.</p>"
            "</body></html>" % CAPSTONE_AS_OF
        )
        self.assertNotEqual(
            [],
            missing_real_data_phrases(neither),
            "a real-data page with NEITHER disclaimer must fail. The exemption "
            "removes one obligation and adds a larger one; a page that satisfies "
            "no obligation at all is the loophole.",
        )
        self.assertIn(
            "the as-of date %r in the page body" % CAPSTONE_AS_OF,
            missing_real_data_phrases(neither),
            "a date that appears only in <title> is not a dated page",
        )

        synthetic_only = (
            "<!doctype html><html><head><title>IREN</title></head><body>"
            "<p>Educational use only &mdash; charts are synthetic examples, not "
            "trade signals.</p></body></html>"
        )
        self.assertNotEqual(
            [],
            missing_real_data_phrases(synthetic_only),
            "carrying the course disclaimer does not satisfy the real-data one; "
            "on real data that sentence is the false claim, not the fix",
        )
        self.assertTrue(
            SYNTHETIC_DISCLAIMER_RE.search(synthetic_only),
            "the synthetic scanner must match the sentence it pins",
        )

        complete = (
            "<!doctype html><html><head><title>IREN</title></head><body>"
            "<p class=\"risk\">This page analyses real market data. It is "
            "educational analysis, not personalized investment advice, not a "
            "trade signal, and not a guarantee of any outcome. Point-in-time "
            "analysis as of Sunday, %s.</p></body></html>" % CAPSTONE_AS_OF
        )
        self.assertEqual(
            [],
            missing_real_data_phrases(complete),
            "the notice the pages are required to carry must PASS, or the "
            "requirement is unwritable",
        )
        self.assertIsNone(
            SYNTHETIC_DISCLAIMER_RE.search(complete),
            "a correct real-data notice is not the synthetic one",
        )

    def test_the_real_data_scanners_are_not_inert(self):
        """Each phrase is load-bearing: drop any one and the page must fail."""
        template = (
            "<!doctype html><html><head><title>x</title></head><body><p>"
            "%s</p></body></html>"
        )
        full = (
            "This page analyses real market data. It is educational analysis, "
            "not personalized investment advice, not a trade signal, and not a "
            "guarantee of any outcome. Point-in-time analysis as of %s."
            % CAPSTONE_AS_OF
        )
        self.assertEqual([], missing_real_data_phrases(template % full))
        for label, phrase in (
            ("real market data", "real market data"),
            ("not investment advice", "not personalized investment advice"),
            ("not a trade signal", "not a trade signal"),
            ("point-in-time framing", "Point-in-time"),
            ("as-of date", CAPSTONE_AS_OF),
        ):
            with self.subTest(dropped=label):
                self.assertNotEqual(
                    [],
                    missing_real_data_phrases(template % full.replace(phrase, "")),
                    "dropping %r still passed; that phrase is not actually "
                    "required" % phrase,
                )
        # The shorter form of the advice phrase is the same promise and passes.
        self.assertEqual(
            [],
            missing_real_data_phrases(
                template % full.replace("not personalized investment advice",
                                        "not investment advice")
            ),
        )
        # ...and so is the plainer form of the point-in-time framing.
        self.assertEqual(
            [],
            missing_real_data_phrases(
                template % full.replace("Point-in-time analysis as of",
                                        "Not a current view. Analysis as of")
            ),
        )
        # A page with no <body> is read whole rather than silently passing.
        self.assertIn(
            "the as-of date %r in the page body" % CAPSTONE_AS_OF,
            missing_real_data_phrases("<p>real market data</p>"),
        )


class TestPublishedAssets(SiteFixture):
    """The non-HTML things the document root publishes.

    It is checked as what it is. A JSON schema has no <title>, no
    <meta name="description">, no rel=canonical and no disclaimer, and inventing
    them would be worse than declaring the file's real type: the fix for "this
    check cannot apply to that file" is a check that fits the file, never a
    weakened check that fits both.
    """

    def test_declared_assets_exist_at_their_published_paths(self):
        for url, relative in sorted(NON_HTML_ASSETS.items()):
            with self.subTest(url=url):
                target = SITE_ROOT / relative
                self.assertTrue(
                    target.is_file(),
                    "%s must be served from %s, but that file does not exist" % (url, target),
                )
                self.assertEqual(
                    url,
                    served_path(target),
                    "the asset is published at a different URL than it declares",
                )

    def test_declared_json_assets_parse(self):
        """A corrupt export schema is a broken handoff between two lessons.

        Course 2's lesson 14 exports trade-journal-v1 and lesson 15 imports it;
        course 3's lesson 16 exports options-trade-plan-v1. Each file is the
        exchange shape those lessons refer a reader to. Shipping one
        unparseable would 200 happily and still be broken, so parse it here.
        """
        for url, relative in sorted(NON_HTML_ASSETS.items()):
            if not url.endswith(".json"):
                continue
            with self.subTest(url=url):
                target = SITE_ROOT / relative
                try:
                    document = json.loads(target.read_text(encoding="utf-8"))
                except (ValueError, OSError) as exc:
                    self.fail("%s does not parse as JSON: %s" % (url, exc))
                self.assertIsInstance(
                    document, dict, "%s must be a JSON object" % url
                )
                self.assertTrue(document, "%s is an empty JSON document" % url)


class TestThemeKey(SiteFixture):
    """One library, one theme key.

    Course 1 shipped "marketStructureTheme", course 2 shipped "market-lab-theme",
    course 3 arrived carrying "options-course-theme", course 4 arrived with
    "technical-indicators-theme" and course 5 with "vof-theme". Each worked
    perfectly inside its own course and broke the moment they shared an origin:
    the reader's explicit light/dark choice silently reset at the course
    boundary, on a site whose whole point is that a reader walks from course 1
    through course 5. The site now uses "learn-theme" everywhere, and
    "everywhere" is the invariant -- the NEXT course package to quietly invent
    its own key must fail here rather than at a reader's expense.
    """

    @staticmethod
    def storage_keys(text):
        """Every localStorage key the document actually uses, literal or named.

        Prose is deliberately not evidence: only a real getItem/setItem/
        removeItem call site counts, so a comment explaining the migration (as
        site/index.html carries) is not a use. An identifier key is resolved
        through its own `var NAME = "..."` declaration; one that cannot be
        resolved statically (a function parameter in a generic storage helper)
        is skipped rather than guessed at.
        """
        keys = {m.group(2) for m in STORAGE_LITERAL_KEY_RE.finditer(text)}
        for match in STORAGE_IDENT_KEY_RE.finditer(text):
            declaration = re.search(
                r"""(?:var|let|const)\s+%s\s*=\s*(['"])([^'"\n]*)\1"""
                % re.escape(match.group(1)),
                text,
            )
            if declaration:
                keys.add(declaration.group(2))
        return keys

    @classmethod
    def theme_keys(cls, text):
        return {key for key in cls.storage_keys(text) if THEMEISH_KEY_RE.search(key)}

    def test_every_page_reads_the_shared_theme_key_before_paint(self):
        """The read must be in <head>, not merely somewhere in the document.

        "Before paint" is a claim about POSITION. A page that reads the key from
        a script at the end of <body> satisfies "reads the key" and still paints
        the wrong theme first and snaps -- the exact defect course 1 shipped
        with. Asserting against the whole document could never catch it, so
        assert against the head.
        """
        for doc in self.documents:
            with self.subTest(page=str(doc.path.relative_to(REPO_ROOT))):
                head = HEAD_RE.search(doc.text)
                self.assertIsNotNone(
                    head, "page has no <head> to place the pre-paint script in"
                )
                self.assertRegex(
                    head.group(1),
                    PREPAINT_THEME_READ_RE,
                    "page does not read localStorage[%r] inside <head>; every "
                    "page applies the stored theme before first paint, or the "
                    "reader's choice flashes away on this page alone"
                    % THEME_STORAGE_KEY,
                )

    def test_no_page_stores_the_theme_under_any_other_key(self):
        for doc in self.documents:
            with self.subTest(page=str(doc.path.relative_to(REPO_ROOT))):
                self.assertEqual(
                    {THEME_STORAGE_KEY},
                    self.theme_keys(doc.text),
                    "this page's theme storage key(s) are not exactly %r. Two "
                    "courses with two keys is the bug this test exists to make "
                    "impossible; the retired keys are %s."
                    % (THEME_STORAGE_KEY, ", ".join(repr(k) for k in RETIRED_THEME_KEYS)),
                )

    def test_the_whole_library_shares_one_theme_key(self):
        used = set()
        for doc in self.documents:
            used |= self.theme_keys(doc.text)
        self.assertEqual(
            {THEME_STORAGE_KEY},
            used,
            "the library uses %d theme storage keys (%s); it must use exactly one"
            % (len(used), ", ".join(sorted(repr(k) for k in used))),
        )

    def test_theme_key_scanner_is_not_inert(self):
        """A planted second key is caught; a comment about one is not."""
        for retired in RETIRED_THEME_KEYS:
            with self.subTest(planted=retired):
                self.assertEqual(
                    {retired},
                    self.theme_keys(
                        "<script>var t = localStorage.getItem('%s');</script>" % retired
                    ),
                )
                self.assertEqual(
                    {retired},
                    self.theme_keys(
                        '<script>var KEY = "%s"; localStorage.setItem(KEY, next);</script>'
                        % retired
                    ),
                )
                self.assertEqual(
                    {THEME_STORAGE_KEY},
                    self.theme_keys(
                        "<script>/* the retired key %s could not survive two "
                        "courses */ var t = localStorage.getItem('%s');"
                        "</script>" % (retired, THEME_STORAGE_KEY)
                    ),
                    "naming a retired key in a comment is documentation, not a "
                    "use: site/index.html explains the migration in prose and "
                    "must keep passing",
                )


class TestLessonChain(SiteFixture):
    """Each course's prev/next pager walks that course, in course order.

    The pager is the only way a reader moves through a lesson sequence without
    going back to the course home, so a missing or misdirected link strands
    them. The expected order is COURSES above -- the syllabus -- so a course
    reordered in one place and not the other fails here instead of teaching the
    lessons in the wrong sequence.
    """

    def pager(self, doc, direction):
        return [href for rel, href, _line in doc.pager if rel == direction]

    def resolve(self, url, href):
        return urllib.parse.urljoin(url, href)

    def test_prev_next_links_form_a_complete_chain_per_course(self):
        by_url = {served_path(doc.path): doc for doc in self.documents}
        for title, home, slugs in ALL_COURSES:
            urls = [lesson_url(home, slug) for slug in slugs]
            for index, url in enumerate(urls):
                doc = by_url.get(url)
                with self.subTest(course=title, lesson=url):
                    self.assertIsNotNone(doc, "%s is not published" % url)
                    previous = self.pager(doc, "prev")
                    following = self.pager(doc, "next")

                    if index == 0:
                        # Nothing precedes lesson 01. A pager link back to the
                        # course home is allowed; a link to another lesson is
                        # not, because it would enter the chain out of order.
                        for href in previous:
                            self.assertEqual(
                                home,
                                self.resolve(url, href),
                                "lesson 01 of %s links back to %r; the only thing "
                                "before the first lesson is the course home"
                                % (title, href),
                            )
                    else:
                        self.assertEqual(
                            1,
                            len(previous),
                            'expected exactly one <a rel="prev">, got %d' % len(previous),
                        )
                        self.assertEqual(
                            urls[index - 1],
                            self.resolve(url, previous[0]),
                            "prev must point at lesson %02d of %s"
                            % (index, title),
                        )

                    if index == len(urls) - 1:
                        # Nothing follows the last lesson but the course home.
                        for href in following:
                            self.assertEqual(
                                home,
                                self.resolve(url, href),
                                "the last lesson of %s links forward to %r; the "
                                "only thing after it is the course home"
                                % (title, href),
                            )
                    else:
                        self.assertEqual(
                            1,
                            len(following),
                            'expected exactly one <a rel="next">, got %d' % len(following),
                        )
                        self.assertEqual(
                            urls[index + 1],
                            self.resolve(url, following[0]),
                            "next must point at lesson %02d of %s"
                            % (index + 2, title),
                        )

    def test_every_course_home_links_to_every_one_of_its_lessons(self):
        """The home is the other way in; a lesson it omits is unreachable."""
        by_url = {served_path(doc.path): doc for doc in self.documents}
        for title, home, slugs in ALL_COURSES:
            doc = by_url.get(home)
            with self.subTest(course=title):
                self.assertIsNotNone(doc, "%s is not published" % home)
                linked = {
                    urllib.parse.urljoin(home, value.split("#", 1)[0])
                    for tag, attr, value, _line in doc.urls
                    if tag == "a" and attr == "href" and is_internal_relative(value)
                }
                missing = [
                    lesson_url(home, slug)
                    for slug in slugs
                    if lesson_url(home, slug) not in linked
                ]
                self.assertEqual(
                    [], missing, "%s does not link to %s" % (home, missing)
                )


# ---------------------------------------------------------------------------
# The library is subject-agnostic
# ---------------------------------------------------------------------------
# The site is a LIBRARY OF PATHS that currently holds one path. Mathematics,
# computer science and philosophy are planned, and they will reuse this frame
# unchanged. So two pages -- the site index and the path page -- are shared
# chrome, and the checks below state the properties that must survive a subject
# the site does not have yet.

COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
SCRIPT_OR_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.S | re.I)
TAG_RE = re.compile(r"<[^>]+>")
ANCHOR_RE = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.S | re.I)
ELEMENT_RE_CACHE = {}

# A risk / disclaimer notice, marked as such by its class. It is excluded from
# the chrome sweep on purpose: a notice is attached to the COURSES a page shows,
# not to the frame around them. A path of trading courses owes its reader a
# trading risk notice; a mathematics path will carry a different one or none,
# and neither fact says anything about whether the frame assumes a subject.
NOTICE_ELEMENT_RE = re.compile(
    r"""<(p|div|section|aside)\b[^>]*class="[^"]*\brisk\b[^"]*"[^>]*>.*?</\1>""",
    re.S | re.I,
)


def elements(markup, tag):
    """The outer markup of every non-nested <tag>...</tag> in the document."""
    pattern = ELEMENT_RE_CACHE.get(tag)
    if pattern is None:
        pattern = ELEMENT_RE_CACHE[tag] = re.compile(
            r"<%s\b[^>]*>.*?</%s>" % (tag, tag), re.S | re.I
        )
    return pattern.findall(markup)


def visible_text(markup):
    """Readable copy: no comments, no script or style, no tags, entities resolved.

    Comments are dropped deliberately. A comment that DOCUMENTS one of the rules
    below ("never write 'the path' here") is documentation, not copy, and the
    build must not punish a page for explaining its own convention -- the same
    reasoning TestThemeKey applies to storage call sites versus prose.
    """
    markup = COMMENT_RE.sub(" ", markup)
    markup = SCRIPT_OR_STYLE_RE.sub(" ", markup)
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", markup))).strip()


def anchor_texts(markup):
    """The readable text of every <a> in the document."""
    return [visible_text(body) for _attrs, body in ANCHOR_RE.findall(markup)]


def footer_markup(text):
    return "\n".join(elements(text, "footer"))


def chrome_frame(text):
    """The masthead and the footer, minus any subject-scoped notice.

    That is the part of a shared page which will be byte-identical on the next
    path added to this library: brand, primary navigation, the licence and
    identity lines. If a subject leaks anywhere, it leaks here first.
    """
    frame = "\n".join(elements(text, "header") + elements(text, "footer"))
    return visible_text(NOTICE_ELEMENT_RE.sub(" ", frame))


def metadata_text(doc):
    """<title> plus every <meta content> the page declares, as one string."""
    values = [doc.title or "", doc.description or ""]
    for match in re.finditer(r"<meta\b[^>]*>", doc.text, re.I):
        content = re.search(r'content="([^"]*)"', match.group(0))
        if content:
            values.append(html.unescape(content.group(1)))
    return " ".join(values)


# Vocabulary that only makes sense if the subject is TRADING. The list is short
# and made of JARGON on purpose, and the two exclusions matter as much as the
# entries:
#
#   * The subject's NAME is not here. "trading", "trade", "market" and "course"
#     are absent, because the trading path is called Trading, its courses are
#     called "Options Trading" and "Trade Setup and Execution", and chrome that
#     names the subject of the path it is currently showing is displaying its
#     DATA, not assuming a subject. Banning the word would make the correct page
#     unwritable.
#   * Ordinary English that trading happens to reuse is not here either
#     ("position", "value", "risk", "signal", "chart"), because a mathematics or
#     computer-science path will legitimately use every one of them in the same
#     frame.
#
# What remains is vocabulary with no meaning outside speculation on markets:
# instruments, order handling, chart-reading technique, and the promise a
# trading site makes and a learning library must not. If one of these appears in
# the frame, that frame cannot be reused for the next subject as it stands.
#
# The SCOPE is the frame, not the page, and that is a deliberate line too. Both
# chrome pages DISPLAY trading data -- a path card, a course list, course titles
# ("Backtesting and Trading Systems" is a course NAME, and "backtest" is on the
# list below) -- and displaying a subject's catalog is the job. What must not
# assume a subject is the masthead, the navigation and the footer, which the
# next path inherits unchanged. So chrome_frame() sweeps exactly those, minus
# any notice marked class="risk".
TRADING_VOCABULARY = (
    "candlestick",
    "ticker",
    "broker",
    "portfolio",
    "stop-loss",
    "position sizing",
    "backtest",
    "trade signal",
)

# Copy that announces something a reader cannot open yet. The trading path is
# COMPLETE -- all eight courses are published -- so none of this may appear in
# the visible copy or the metadata of any page. It is deliberately a list of
# announcement phrases rather than the bare word "available": "available now" is
# correct copy and appears on every course entry of the path page.
#
# Comments are not copy (visible_text drops them), so the several pages that
# explain in a comment why they no longer style an unavailable course keep
# passing -- the same line this file draws for the theme key and the singular
# path phrase.
UNAVAILABLE_COPY_RE = re.compile(
    r"(?i)\b(not yet available|coming soon|still to come|upcoming"
    r"|announced,? (?:but )?not yet published)\b"
)

# An availability CLAIM: how many courses of a path a reader can open. This site
# writes it two ways, and both are read below by availability_claims():
#
#   * in a sentence or a chip -- "7 of 8 courses available", "Available 7 of 8";
#   * as the path page's progress meter, role="progressbar" with aria-valuenow
#     and aria-valuemax, where the numbers are attributes rather than copy and no
#     text sweep would ever see them.
#
# A bare "N of M" is deliberately NOT a claim: "Course 7 of 8" is the POSITION
# every course home is required to state, and banning that shape would make the
# correct page unwritable.
AVAILABILITY_SENTENCE_RE = re.compile(
    r"(?i)(?:available\D{0,12}?)?\b(\d+)\s+of\s+(\d+)\s+courses?(?:\s+available)?\b"
)
AVAILABLE_WORD_RE = re.compile(r"(?i)\bavailable\b")
PROGRESSBAR_RE = re.compile(r"(?i)<[^>]*\brole=\"progressbar\"[^>]*>")
ARIA_NUMBER_RE = re.compile(r"(?i)\baria-value(now|max)=\"(\d+)\"")


def availability_claims(doc):
    """[(quoted claim, courses available, courses on the path)] on one page.

    Both shapes, normalized to one tuple, so the test that reads them does not
    have to know which shape it came from.
    """
    claims = []
    copy = visible_text(doc.text) + " " + metadata_text(doc)
    for match in AVAILABILITY_SENTENCE_RE.finditer(copy):
        window = copy[max(0, match.start() - 40):match.end() + 40]
        if AVAILABLE_WORD_RE.search(window):
            claims.append((match.group(0).strip(), int(match.group(1)), int(match.group(2))))
    for tag in PROGRESSBAR_RE.finditer(doc.text):
        numbers = dict(
            (name.lower(), int(value)) for name, value in ARIA_NUMBER_RE.findall(tag.group(0))
        )
        if "now" in numbers and "max" in numbers:
            claims.append((tag.group(0).strip(), numbers["now"], numbers["max"]))
    return claims

# IA phrases only: graph paths and filesystem paths are domain terminology.
LIBRARY_TAXONOMY_RE = re.compile(
    r"(?i)\blearning paths?\b|\bbrowse paths\b|\bthe path\b|"
    r"\bpath is an ordered sequence\b"
)


class TestSharedChromeIsSubjectAgnostic(SiteFixture):
    """The frame must not assume the subject is trading.

    The site index and the path page are the two pages a second subject will
    reuse: the index lists every path, and the path page is the template the
    mathematics path will be written from. Course and lesson pages are exempt --
    they ARE the trading material, and a lesson that avoided trading vocabulary
    would be a broken lesson.
    """

    def chrome_documents(self):
        by_url = {served_path(doc.path): doc for doc in self.documents}
        pages = []
        for url in SHARED_CHROME_PAGES:
            doc = by_url.get(url)
            self.assertIsNotNone(doc, "%s is not published" % url)
            pages.append((url, doc))
        return pages

    def test_shared_chrome_frame_uses_no_trading_vocabulary(self):
        for url, doc in self.chrome_documents():
            frame = chrome_frame(doc.text).lower()
            for word in TRADING_VOCABULARY:
                with self.subTest(page=url, word=word):
                    self.assertNotIn(
                        word,
                        frame,
                        "the masthead/footer frame of %s uses trading vocabulary "
                        "(%r). This frame is reused verbatim by the next path in "
                        "the library -- mathematics, computer science -- so it "
                        "must describe a LIBRARY, not a subject. Subject-specific "
                        "wording belongs on the course and lesson pages, or "
                        "inside a notice marked class=\"risk\", which is scoped to "
                        "the courses the page lists and is not swept here."
                        % (url, word),
                    )

    def test_site_index_metadata_names_no_subject_vocabulary(self):
        """The index is the front door of the whole library, not of one path.

        Its <title> and <meta> copy are what a search engine and a link preview
        show for the SITE. A path page's own title and description name the
        subject it presents, which is correct and is why only the index's
        metadata is swept here.
        """
        by_url = {served_path(doc.path): doc for doc in self.documents}
        doc = by_url.get(SITE_INDEX)
        self.assertIsNotNone(doc, "the site index is not published")
        metadata = metadata_text(doc).lower()
        for word in TRADING_VOCABULARY:
            with self.subTest(word=word):
                self.assertNotIn(
                    word, metadata, "the site index's metadata assumes a subject"
                )

    def test_site_index_copy_uses_subject_taxonomy(self):
        by_url = {served_path(doc.path): doc for doc in self.documents}
        doc = by_url.get(SITE_INDEX)
        self.assertIsNotNone(doc, "the site index is not published")
        copy = visible_text(doc.text) + " " + metadata_text(doc)
        self.assertEqual([], LIBRARY_TAXONOMY_RE.findall(copy),
                         "the library must describe subjects without required course order")

    def test_chrome_scanners_are_not_inert(self):
        """The two scanners above must detect what they forbid, and only that."""
        planted = (
            '<header><nav><a href="./">Candlestick basics</a></nav></header>'
            "<footer><p>Ask your broker.</p></footer>"
        )
        frame = chrome_frame(planted).lower()
        self.assertIn("candlestick", frame)
        self.assertIn("broker", frame)

        scoped = (
            "<footer>"
            '<p class="risk">Trading carries the risk of losing money; check with '
            "your broker.</p>"
            "<p>&copy; 2026 dmedellin</p>"
            "</footer>"
        )
        self.assertNotIn(
            "broker",
            chrome_frame(scoped).lower(),
            "a notice marked class=risk is scoped to the courses it describes",
        )

        self.assertFalse(LIBRARY_TAXONOMY_RE.search(
            visible_text("<!-- learning paths --> <p>Browse subjects.</p>")))
        for rejected in ("Browse paths", "Every path is an ordered sequence.", "Open the path"):
            self.assertTrue(LIBRARY_TAXONOMY_RE.search(rejected), rejected)
        for domain in ("Shortest paths", "A filesystem path", "Sequences and Series"):
            self.assertFalse(LIBRARY_TAXONOMY_RE.search(domain), domain)


class TestFooterSiteIdentity(SiteFixture):
    """Every footer names this site, and names it at the right host.

    geterdone.io is a SEPARATE live site that this project does not control;
    learn.geterdone.io is the library. A footer link to the apex sends the reader
    off this property from every page in the library at once, and it is the kind
    of defect that survives forever because a link that 200s never looks broken.
    The canonical tag is already pinned to the same host (see
    TestPageMetadata.test_canonical_never_claims_the_apex); this closes the other
    half, the visible link a reader can click. The rule is about WHERE a footer
    link points: a footer that names no host at all is not this test's business,
    and test_footer_scanner_is_not_inert keeps the check honest instead.
    """

    def footer_links(self, doc):
        links = []
        for attrs, _body in ANCHOR_RE.findall(footer_markup(doc.text)):
            match = re.search(r'href="([^"]*)"', attrs)
            if match:
                links.append(html.unescape(match.group(1)).strip())
        return links

    def test_no_footer_links_to_another_geterdone_host(self):
        for doc in self.documents:
            page = str(doc.path.relative_to(REPO_ROOT))
            for href in self.footer_links(doc):
                host = (urllib.parse.urlsplit(href).hostname or "").lower()
                if not host or not (
                    host == "geterdone.io" or host.endswith(".geterdone.io")
                ):
                    continue
                with self.subTest(page=page, href=href):
                    self.assertEqual(
                        CANONICAL_HOST,
                        host,
                        "the footer links to %s. This library lives at %s; %s is a "
                        "different site this project does not control, so a footer "
                        "on every page pointing there walks the reader off the "
                        "library." % (href, CANONICAL_ORIGIN, host),
                    )

    def test_footer_scanner_is_not_inert(self):
        """A guard that cannot fail is worse than no guard: it reads as coverage.

        The rule above is about WHERE a footer link points, not about whether one
        exists -- some lessons carry no site link at all, and that is a different
        question. So the scanner is handed the defect it exists to catch, the
        correct link it must accept, and a footer-shaped near miss.
        """
        planted = (
            "<html><body><main>"
            '<p><a href="https://geterdone.io">apex, outside the footer</a></p>'
            "</main><footer>"
            '<p><a href="https://geterdone.io">geterdone.io</a></p>'
            "</footer></body></html>"
        )

        class _Doc:
            text = planted

        hosts = [
            (urllib.parse.urlsplit(href).hostname or "").lower()
            for href in self.footer_links(_Doc)
        ]
        self.assertEqual(
            ["geterdone.io"],
            hosts,
            "the scanner must read the FOOTER's links, and only the footer's",
        )
        good = "<footer><p><a href=\"%s\">%s</a></p></footer>" % (
            CANONICAL_ORIGIN,
            CANONICAL_HOST,
        )

        class _Good:
            text = good

        self.assertEqual(
            [CANONICAL_HOST],
            [
                (urllib.parse.urlsplit(href).hostname or "").lower()
                for href in self.footer_links(_Good)
            ],
        )


class TestCourseContext(SiteFixture):
    """Course homes name their subject and offer optional sibling navigation."""

    def course_pager(self, doc, direction):
        return [href for rel, href, _line in doc.pager if rel == direction]

    def test_every_course_home_declares_subject_and_page_kind(self):
        by_url = {served_path(doc.path): doc for doc in self.documents}
        checked = 0
        for subject, page, courses, _total, _upcoming in PATHS:
            for title, home, _slugs in courses:
                checked += 1
                doc = by_url.get(home)
                with self.subTest(subject=subject, course=title):
                    self.assertIsNotNone(doc, "%s is not published" % home)
                    breadcrumb = re.search(r'<nav\b[^>]*class="crumbs"[^>]*>(.*?)</nav>', doc.text, re.S)
                    self.assertIsNotNone(breadcrumb, home + " lacks its breadcrumb")
                    copy = visible_text(breadcrumb.group(1))
                    self.assertIn("Learn library", copy)
                    # the name as PATHS writes it: str.title() would turn
                    # "Patterns of Enterprise..." into "Patterns Of ..."
                    self.assertIn(subject, copy)
                    self.assertIn(title, copy)
                    self.assertIn('<span data-ui="page-kind">Course</span>', doc.text)
                    self.assertNotRegex(copy, r"(?i)\bcourse\s+\d|\bpath\b")
        self.assertEqual(180, checked, "every published course must be checked")

    def test_course_pager_points_at_the_adjacent_course_homes(self):
        by_url = {served_path(doc.path): doc for doc in self.documents}
        for subject, _page, courses, _total, _upcoming in PATHS:
            self._check_course_pager(by_url, subject, courses)

    def _check_course_pager(self, by_url, subject, courses):
        homes = [home for _title, home, _slugs in courses]
        for index, (title, home, _slugs) in enumerate(courses):
            doc = by_url.get(home)
            with self.subTest(path=subject, course=title):
                self.assertIsNotNone(doc, "%s is not published" % home)
                previous = self.course_pager(doc, "prev")
                following = self.course_pager(doc, "next")

                if index == 0:
                    self.assertEqual(
                        [],
                        previous,
                        "the first displayed course has no previous sibling link",
                    )
                else:
                    self.assertEqual(
                        1,
                        len(previous),
                        'expected exactly one <a rel="prev"> on %s, got %d'
                        % (home, len(previous)),
                    )
                    self.assertEqual(
                        homes[index - 1],
                        urllib.parse.urljoin(home, previous[0]),
                        "prev must point at the preceding displayed course home",
                    )

                if index == len(homes) - 1:
                    self.assertEqual(
                        [],
                        following,
                        "the final displayed course has no following sibling; "
                        "its subject return link carries no rel=next",
                    )
                else:
                    self.assertEqual(
                        1,
                        len(following),
                        'expected exactly one <a rel="next"> on %s, got %d'
                        % (home, len(following)),
                    )
                    self.assertEqual(
                        homes[index + 1],
                        urllib.parse.urljoin(home, following[0]),
                        "next must point at the following displayed course home",
                    )

    def test_course_pager_targets_are_published_pages(self):
        """The href has to resolve to a real page, not merely to the right string."""
        by_url = {served_path(doc.path): doc for doc in self.documents}
        for title, home, _slugs in ALL_COURSES:
            doc = by_url.get(home)
            if doc is None:
                continue  # reported above
            for direction in ("prev", "next"):
                for href in self.course_pager(doc, direction):
                    target = urllib.parse.urljoin(home, href)
                    with self.subTest(course=title, rel=direction, href=href):
                        self.assertIn(
                            target,
                            REQUIRED_PAGES,
                            "the course pager points at %s, which the site does "
                            "not publish" % target,
                        )
                        self.assertTrue(
                            (SITE_ROOT / REQUIRED_PAGES[target]).is_file(),
                            "%s is declared but missing on disk" % target,
                        )


class TestPathPage(SiteFixture):
    """Subject catalogs preserve complete links and a stable display order."""

    def path_document(self, page):
        by_url = {served_path(doc.path): doc for doc in self.documents}
        doc = by_url.get(page)
        self.assertIsNotNone(doc, "%s is not published" % page)
        return doc

    def test_every_path_page_links_to_every_one_of_its_course_homes(self):
        for subject, page, courses, _total, _upcoming in PATHS:
            doc = self.path_document(page)
            linked = {
                urllib.parse.urljoin(page, value.split("#", 1)[0])
                for tag, attr, value, _line in doc.urls
                if tag == "a" and attr == "href" and is_internal_relative(value)
            }
            missing = [home for _title, home, _slugs in courses if home not in linked]
            with self.subTest(path=subject):
                self.assertEqual(
                    [], missing, "%s does not link to %s" % (page, missing)
                )

    def test_the_site_index_links_to_every_path_page(self):
        """The index is how a reader reaches a path at all."""
        by_url = {served_path(doc.path): doc for doc in self.documents}
        doc = by_url.get(SITE_INDEX)
        self.assertIsNotNone(doc, "the site index is not published")
        linked = {
            urllib.parse.urljoin(SITE_INDEX, value.split("#", 1)[0])
            for tag, attr, value, _line in doc.urls
            if tag == "a" and attr == "href" and is_internal_relative(value)
        }
        for page in PATH_PAGES:
            with self.subTest(path=page):
                self.assertIn(
                    page,
                    linked,
                    "the site index does not link to %s; a path nothing links to "
                    "is a path nobody can open" % page,
                )

    def test_subject_catalog_preserves_authored_display_order(self):
        from test_course_ui import Elements, words

        def descendants(node):
            yield node
            for child in node['children']:
                yield from descendants(child)

        for subject, page, courses, total, upcoming in PATHS:
            doc = Elements(self.path_document(page).text)
            catalogs = doc.find(**{'data-ui': 'course-list'})
            with self.subTest(path=subject):
                self.assertEqual(1, len(catalogs), 'catalog region must be unique')
                cards = [n for n in descendants(catalogs[0]) if 'data-course' in n['attrs']]
                self.assertEqual(total, len(cards), 'catalog must contain every course exactly once')
                expected = [home.strip('/') for _title, home, _lessons in courses]
                self.assertEqual(expected, [n['attrs']['data-course'] for n in cards],
                                 'catalog cards must preserve authored display order')
                for card, (title, home, _lessons) in zip(cards, courses):
                    nodes = list(descendants(card))
                    headings = [n for n in nodes if n['tag'] in ('strong', 'h3')]
                    self.assertTrue(headings, 'catalog card needs a visible course heading')
                    self.assertEqual(title, words(headings[0]), 'catalog card title must name its course')
                    links = [urllib.parse.urljoin(page, n['attrs']['href']) for n in nodes
                             if n['tag'] == 'a' and 'href' in n['attrs']]
                    self.assertEqual([home], links, 'catalog card must link to its own course')

    def test_every_course_on_the_path_page_is_a_link(self):
        """No entry on the path page is inert any more.

        The page used to carry two kinds of entry, and the unlinked kind was
        correct while a course had no page behind it. All eight are published, so
        an entry a reader cannot open is now simply a broken listing. This is the
        positive form of the retired upcoming checks: instead of asserting that
        an announced course is NOT a link, it asserts that every course IS one.
        """
        for subject, page, courses, _total, _upcoming in PATHS:
            doc = self.path_document(page)
            links = [text for text in anchor_texts(doc.text) if text]
            joined = " | ".join(links)
            for title, home, _slugs in courses:
                with self.subTest(path=subject, course=title):
                    self.assertIn(
                        title,
                        joined,
                        "%s lists %r without linking it. Every course on the path "
                        "is published; the entry must open %s." % (page, title, home),
                    )


class TestPathIsComplete(SiteFixture):
    """The trading path is finished, and the whole library has to read that way.

    This suite replaces the pair that guarded the opposite state. While courses
    were still being written, the invariant was that an announced course must be
    listed, marked unavailable, and never rendered as a link -- and with
    UPCOMING_COURSES now empty those checks would iterate over nothing and pass
    forever, which is exactly the "guard that cannot fail" this file refuses to
    keep. The invariant has an inverse, and it is the one that matters now: no
    page may still say a course is coming, and no availability count may read as
    a fraction of the path.

    Both halves are swept across EVERY published page, not only the path page.
    The claim "7 of 8 courses available" lived on the site index, the progress
    meter on the path page, and the forward half of course 7's pager, and a
    reader who finishes course 8 can arrive at any of them.
    """

    def test_no_page_describes_a_course_as_unavailable(self):
        for doc in self.documents:
            page = str(doc.path.relative_to(REPO_ROOT))
            copy = visible_text(doc.text) + " " + metadata_text(doc)
            found = sorted({m.group(0).lower() for m in UNAVAILABLE_COPY_RE.finditer(copy)})
            with self.subTest(page=page):
                self.assertEqual(
                    [],
                    found,
                    "this page still announces something as unavailable (%s). All "
                    "eight courses on the trading path are published; nothing is "
                    "upcoming, and copy that says otherwise is now simply wrong. "
                    "Comments are not copy (see visible_text), so a note "
                    "explaining that the state was retired keeps passing."
                    % ", ".join(found),
                )

    def test_every_availability_count_reads_as_complete(self):
        """An availability claim has to name the WHOLE path, everywhere it appears.

        This scanner checks availability claims. Course identity and taxonomy
        are checked separately; a scanner must not silently take on another rule.
        """
        for doc in self.documents:
            page = str(doc.path.relative_to(REPO_ROOT))
            for claim, available, total in availability_claims(doc):
                with self.subTest(page=page, claim=claim):
                    self.assertEqual(
                        total,
                        available,
                        "%r claims only %d of %d courses can be opened. Every "
                        "course on the path is published, so an availability "
                        "count that is not the whole path is out of date."
                        % (claim, available, total),
                    )

    def test_completion_scanners_are_not_inert(self):
        """Both scanners must catch the copy they forbid, and only that."""
        self.assertTrue(
            UNAVAILABLE_COPY_RE.search("Course 8 &mdash; not yet available"),
            "the unavailable-copy scanner must match the phrase it retired",
        )
        self.assertTrue(UNAVAILABLE_COPY_RE.search("7 available &middot; 1 upcoming"))
        self.assertIsNone(
            UNAVAILABLE_COPY_RE.search(
                "Every course on the path is published and available now."
            ),
            "correct copy must keep passing",
        )
        self.assertIsNone(
            UNAVAILABLE_COPY_RE.search(
                visible_text("<p><!-- the retired 'not yet available' state --></p>")
            ),
            "documenting the retired state in a comment is not committing it",
        )
        class _Doc:
            def __init__(self, text):
                self.text = text
                self.title = ""
                self.description = ""

        claims = availability_claims(_Doc("<p>7 of 8 courses available</p>"))
        self.assertEqual([("7 of 8 courses available", 7, 8)], claims)
        self.assertEqual(
            [],
            availability_claims(_Doc("<p>Course 7 of 8</p>")),
            "an ordinal is not an availability claim; the taxonomy guard rejects it separately",
        )
        meter = availability_claims(
            _Doc('<div role="progressbar" aria-valuemin="0" aria-valuemax="8" '
                 'aria-valuenow="7"></div>')
        )
        self.assertEqual([(7, 8)], [(have, total) for _c, have, total in meter],
                         "the progress meter's aria numbers must be swept too")
        self.assertEqual(
            [("8 of 8 courses available", 8, 8)],
            availability_claims(_Doc("<p>8 of 8 courses available</p>")),
            "the finished claim is found and simply passes the equality check",
        )


class TestGeneratedPathIsCurrent(unittest.TestCase):
    """The GENERATED pages are DERIVED. Nothing may edit them by hand.

    Two of the three paths are generated: content/discrete_math/ and
    content/algebra/ hold them as data and scripts/build_paths.py renders them.
    Two things can therefore drift and both are silent:

      * a page edited directly on disk, which the next build reverts without
        telling anyone;
      * this file's MATH_COURSES and ALGEBRA_COURSES, each a copy of a
        declaration living in a content package, which nothing else compares
        against it.

    Both are checked here, for every generated path rather than for a named one,
    so a fourth path is covered the moment it is added to GENERATED. The build
    script's --check mode re-renders every page in memory and reports any that
    differ, so a hand edit fails the suite rather than surviving until someone
    rebuilds.
    """

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO_ROOT / "content"))
        try:
            from algebra import PATH as ALGEBRA
            from discrete_math import PATH as DISCRETE
            from philosophy import PATH as PHILOSOPHY
            from english import PATH as ENGLISH
            from differential_equations import PATH as DIFFERENTIAL_EQUATIONS
            from capital import PATH as CAPITAL
            from phenomenology import PATH as PHENOMENOLOGY
            from reading import PATH as READING
            from code_complete import PATH as CODE_COMPLETE
            from enterprise_patterns import PATH as ENTERPRISE_PATTERNS
            from intro_algorithms import PATH as INTRO_ALGORITHMS
            from domain_driven_design import PATH as DOMAIN_DRIVEN_DESIGN
            from design_patterns import PATH as DESIGN_PATTERNS
            from accelerate import PATH as ACCELERATE
            from wealth_of_nations import PATH as WEALTH_OF_NATIONS
            from leviathan import PATH as LEVIATHAN
        except ImportError as exc:  # pragma: no cover - a missing package is a failure
            raise unittest.SkipTest("cannot import a content package: %s" % exc)
        # (declared courses, declared path page, the content package's PATH)
        cls.generated = (
            ("discrete mathematics", MATH_COURSES, MATH_PATH_PAGE, DISCRETE),
            ("algebra", ALGEBRA_COURSES, ALGEBRA_PATH_PAGE, ALGEBRA),
            ("philosophy", PHIL_COURSES, PHIL_PATH_PAGE, PHILOSOPHY),
            ("english", ENG_COURSES, ENG_PATH_PAGE, ENGLISH),
            ("differential equations", DE_COURSES, DE_PATH_PAGE,
             DIFFERENTIAL_EQUATIONS),
            ("capital", CAP_COURSES, CAP_PATH_PAGE, CAPITAL),
            ("phenomenology", PHEN_COURSES, PHEN_PATH_PAGE, PHENOMENOLOGY),
            ("reading faster", READ_COURSES, READ_PATH_PAGE, READING),
            ("code complete", CC_COURSES, CC_PATH_PAGE, CODE_COMPLETE),
            ("enterprise patterns", EAA_COURSES, EAA_PATH_PAGE, ENTERPRISE_PATTERNS),
            ("intro algorithms", ITA_COURSES, ITA_PATH_PAGE, INTRO_ALGORITHMS),
            ("domain-driven design", DDD_COURSES, DDD_PATH_PAGE, DOMAIN_DRIVEN_DESIGN),
            ("design patterns", GOF_COURSES, GOF_PATH_PAGE, DESIGN_PATTERNS),
            ("accelerate", ACC_COURSES, ACC_PATH_PAGE, ACCELERATE),
            ("wealth of nations", WON_COURSES, WON_PATH_PAGE, WEALTH_OF_NATIONS),
            ("leviathan", LEV_COURSES, LEV_PATH_PAGE, LEVIATHAN),
        )

    def test_declared_slugs_match_the_content_package(self):
        """The tuples above and the content packages must name the same courses."""
        for subject, declared, _page, path in self.generated:
            with self.subTest(path=subject):
                from_content = tuple(
                    (course["title"], "/%s/" % course["slug"],
                     tuple(lesson["slug"] for lesson in course["lessons"]))
                    for course in path["courses"]
                )
                self.assertEqual(
                    declared,
                    from_content,
                    "the %s course tuple in this file disagrees with its content "
                    "package. This file declares the URL space and the content "
                    "package builds it; when they differ, one of them describes "
                    "pages that do not exist." % subject,
                )

    def test_the_path_page_slug_matches(self):
        for subject, _declared, page, path in self.generated:
            with self.subTest(path=subject):
                self.assertEqual(
                    page,
                    "/paths/%s/" % path["slug"],
                    "the declared %s path page and its content package's slug "
                    "disagree" % subject,
                )

    def test_every_generated_path_states_its_own_material_clause(self):
        """A path may not ship another subject's disclaimer.

        The licence line in the shared footer ends with a clause naming the
        intellectual hazard of the subject. That clause was a module constant
        while one path was generated, which made it FALSE the moment a second
        subject rendered through the same chrome. It is now required per path,
        and required to be distinct: two paths sharing a clause means one of
        them is telling its reader about the other one's hazard.
        """
        clauses = {}
        for subject, _declared, page, path in self.generated:
            with self.subTest(path=subject):
                clause = path.get("material")
                self.assertTrue(
                    clause,
                    "the %s path states no material clause, so its footer would "
                    "carry no hazard notice at all" % subject,
                )
                self.assertNotIn(
                    clause, clauses,
                    "the %s path repeats the material clause already used by the "
                    "%s path" % (subject, clauses.get(clause)),
                )
                clauses[clause] = subject
                label, pattern = PATH_MATERIAL_DISCLAIMER[page]
                self.assertRegex(
                    clause, pattern,
                    "the %s path's material clause is not the one this file "
                    "sweeps its pages for (%s)" % (subject, label),
                )

    def test_no_generated_page_has_been_edited_by_hand(self):
        """Re-render every page and compare with what is published.

        A hand edit to a generated page is not a small liberty: it is reverted by
        the next build, so the change appears to work and then vanishes. Failing
        here is the only way that gets noticed.
        """
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        try:
            from build_paths import pages
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest("cannot import the build script: %s" % exc)

        stale = []
        for relative, markup, _expect in pages():
            target = SITE_ROOT / relative
            if not target.is_file():
                stale.append("%s (missing)" % relative)
            elif target.read_text(encoding="utf-8") != markup:
                stale.append(relative)
        self.assertEqual(
            [],
            stale,
            "%d published page(s) differ from what the content package renders. "
            "Either the content changed and the site was not rebuilt, or a "
            "generated page was edited by hand and the next build will revert it. "
            "Run: python3 scripts/build_paths.py" % len(stale),
        )


class TestReelsPage(unittest.TestCase):
    """/reels/ lists every published short, loads nothing, and every door into it resolves.

    The feed is the one page that plays media in sequence, so it is the one
    most tempted to carry a src= or poster= in its markup -- either would be a
    request on load, and the page would break the self-containment invariant
    while looking finished. The media URLs belong in the inline script, which
    builds a <video> only once the reader has tapped.
    """

    @classmethod
    def setUpClass(cls):
        target = SITE_ROOT / source_of(REELS_PAGE)
        if not target.is_file():
            raise unittest.SkipTest("no reels page at %s" % target)
        cls.text = target.read_text(encoding="utf-8")
        published = REPO_ROOT / "video" / "published.json"
        cls.published = (json.loads(published.read_text(encoding="utf-8")).get("lessons", {})
                         if published.is_file() else {})

    def reel_ids(self):
        return re.findall(r'<article class="reel" id="([^"]+)">', self.text)

    def test_markup_requests_nothing(self):
        # The analytics loader every ordinary page carries is the one reviewed
        # <script src> (AGENTS.md section 2, TestAnalytics); it fetches no media.
        # Exactly one is removed here, so any other src= still fails.
        markup, loaders = ANALYTICS_TAG_RE.subn("", self.text)
        self.assertEqual(1, loaders)
        for pattern in (r"<video\b", r"<source\b", r"<track\b", r"<img\b",
                        r"\ssrc\s*=", r"\sposter\s*=", r"\ssrcset\s*="):
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, markup, re.I),
                                  "the reels page carries %s in its markup, which the browser "
                                  "fetches on load" % pattern)

    def test_every_published_short_is_listed_once(self):
        expected = sorted("%s--%s" % tuple(key.split("/"))
                          for key, entry in self.published.items() if "short" in entry)
        ids = self.reel_ids()
        self.assertEqual(len(ids), len(set(ids)), "a reel is listed twice")
        self.assertEqual(expected, sorted(ids))

    def test_each_reel_links_to_its_lesson(self):
        for rid, href in re.findall(
                r'<article class="reel" id="([^"]+)">.*?<a class="btn primary" href="([^"]+)">',
                self.text):
            course, lesson = rid.split("--")
            with self.subTest(reel=rid):
                self.assertEqual("../%s/%s/" % (course, lesson), href)
                self.assertIn(lesson_url("/%s/" % course, lesson), REQUIRED_PAGES)

    def test_each_lesson_with_a_short_links_to_its_reel(self):
        ids = set(self.reel_ids())
        for key, entry in sorted(self.published.items()):
            if "short" not in entry:
                continue
            course, lesson = key.split("/")
            page = SITE_ROOT / course / lesson / "index.html"
            with self.subTest(lesson=key):
                self.assertTrue(page.is_file(), "%s has a video but no page" % key)
                href = "../../reels/#%s--%s" % (course, lesson)
                self.assertIn('href="%s"' % href, page.read_text(encoding="utf-8"))
                self.assertIn("%s--%s" % (course, lesson), ids)

    def test_the_library_links_to_the_feed(self):
        index = (SITE_ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="./reels/"', index)


class TestTradingVideos(unittest.TestCase):
    """The hand-written Trading pages take the same video strip as generated ones.

    scripts/add_progress_marks.py inserts it between markers while a lesson is
    in video/published.json and removes it when it is not. The committed
    video/published.json lists no Trading lesson yet, so the patcher itself is
    exercised on in-memory page text with an invented entry, never by writing
    a fake entry anywhere.
    """

    ENTRY = {"short": {"seconds": 26.0, "chapters": []},
             "long": {"seconds": 231.4, "chapters": [{"t": 0, "title": "A"}, {"t": 30, "title": "B"}]}}
    KEY = "market-structure/market-structure"

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import add_progress_marks
        cls.apm = add_progress_marks
        cls.lesson = SITE_ROOT / "market-structure" / "market-structure" / "index.html"
        cls.course = SITE_ROOT / "market-structure" / "index.html"
        if not cls.lesson.is_file():
            raise unittest.SkipTest("no trading pages")
        cls.published = json.loads((REPO_ROOT / "video" / "published.json").read_text(encoding="utf-8")).get("lessons", {})

    def plain(self, path):
        """The page with every video region removed."""
        a = self.apm
        text = path.read_text(encoding="utf-8")
        text = a.ensure_video_css(text, None)
        text = a.ensure_video_strip(text, self.KEY, None)
        return a.ensure_video_script(text, self.KEY, None)

    def with_video(self, text):
        a = self.apm
        text = a.ensure_video_css(text, a.video.CSS)
        text = a.ensure_video_strip(text, self.KEY, self.ENTRY)
        return a.ensure_video_script(text, self.KEY, self.ENTRY)

    def test_strip_is_idempotent_and_removable(self):
        base = self.plain(self.lesson)
        once = self.with_video(base)
        self.assertNotEqual(base, once)
        self.assertEqual(once, self.with_video(once), "a second run changed the page")
        self.assertEqual(base, self.apm.ensure_video_script(self.apm.ensure_video_strip(
            self.apm.ensure_video_css(once, None), self.KEY, None), self.KEY, None),
            "removal did not restore the unpatched text")

    def test_strip_sits_under_the_hero_with_the_reels_link(self):
        once = self.with_video(self.plain(self.lesson))
        self.assertLess(once.index('data-ui="hero"'), once.index("<!-- video-strip:begin -->"))
        self.assertLess(once.index("<!-- video-strip:end -->"), once.index('id="basics"'))
        self.assertIn('href="../../reels/#market-structure--market-structure"', once)
        self.assertIn('data-video="short"', once)
        self.assertIn('data-video="long"', once)

    def test_css_lands_in_the_first_style_block_not_the_noscript_one(self):
        once = self.with_video(self.plain(self.lesson))
        self.assertLess(once.index("/* video-marks:begin */"), once.index("</style>"))
        self.assertLess(once.index("/* video-marks:end */"), once.index("</style>"))
        self.assertIn("\\25B6", self.apm.TRADING_LIST_CSS)

    def test_the_markup_requests_nothing_until_a_click(self):
        once = self.with_video(self.plain(self.lesson))
        start = once.index("<!-- video-strip:begin -->")
        strip = once[start:once.index("<!-- video-strip:end -->")]
        for pattern in (r"<video\b", r"<source\b", r"<track\b", r"\ssrc\s*=", r"\sposter\s*=", r"\ssrcset\s*="):
            self.assertIsNone(re.search(pattern, strip, re.I), pattern)
        # The player is built by the inline script on a click, same origin.
        self.assertIn('"base": "../../video/market-structure/market-structure/"', once)
        self.assertNotIn("http", strip)

    def test_course_card_carries_the_marker_only_for_published_lessons(self):
        text = self.course.read_text(encoding="utf-8")
        for card in re.finditer(r'<article class="lesson-card"([^>]*)>', text):
            key = re.search(r'data-lesson="([^"]+)"', card.group(1)).group(1)
            with self.subTest(lesson=key):
                self.assertEqual(key in self.published, 'data-video="yes"' in card.group(1))
        self.assertEqual(any(k.startswith("market-structure/") for k in self.published),
                         "/* video-marks:begin */" in text)

    def test_published_state_matches_every_trading_lesson_page(self):
        for course in self.apm.trading_inventory():
            for lesson in course["lessons"]:
                key = "%s/%s" % (course["slug"], lesson["slug"])
                page = (SITE_ROOT / course["slug"] / lesson["slug"] / "index.html").read_text(encoding="utf-8")
                with self.subTest(lesson=key):
                    self.assertEqual(key in self.published, "<!-- video-strip:begin -->" in page,
                                     "run scripts/add_progress_marks.py after publishing")
                    self.assertEqual(key in self.published, "<script data-video-marks>" in page)

    def test_reels_feed_lists_a_published_trading_short_in_catalog_order(self):
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import build_paths
        from mathpath import reels
        import catalog
        published = {self.KEY: self.ENTRY, "algebra-foundations/absolute-value": self.ENTRY,
                     "market-structure/ranges-breakouts-liquidity": {"long": self.ENTRY["long"]}}
        listed = reels.reels(list(build_paths.GENERATED_PATHS) + [build_paths.trading_path()],
                             catalog.SUBJECTS, published)
        self.assertEqual([item[1] for item in listed],
                         ["algebra-foundations/absolute-value", self.KEY],
                         "Trading follows the catalog position; a long-only lesson has no reel")
        rid, key, subject, course, title = listed[1]
        self.assertEqual((rid, subject, course, title),
                         ("market-structure--market-structure", "Trading", "Market Structure", "Market Structure Lab"))
        card = reels._reel(*listed[1])
        self.assertIn('href="../market-structure/market-structure/"', card)
        self.assertIn("Trading &middot; Market Structure", card)


class TestLessonDataMatchesTheRenderer(unittest.TestCase):
    """The lesson dicts must have the shape the renderer draws.

    render.py lays concepts into a `grid-3` and the method steps into a
    `grid-4`. Those counts are in the CSS, not in the data, so a lesson that
    supplies two concepts or five steps still renders -- lopsidedly, with a hole
    in the row, on one page out of hundreds. Nothing else in this file would
    notice, because the markup is valid either way.

    Missing keys fail loudly at build time and need no test. These are the
    failures that are quiet.
    """

    # These were all EXACT once, on the reasoning that "the CSS draws a fixed
    # number of cards". That reasoning was wrong: .grid-3 and .grid-4 are
    # repeat(auto-fit, minmax(...)), so they take whatever they are given -- five
    # step cards sit in one row at 1280px and 3+2 at 820px, and FOUR cards
    # already leave a 3+1 orphan at 820px, so five is not a new failure mode.
    #
    # What is pinned is therefore the SHAPE a reader learns -- three ideas, four
    # method steps, three mistakes -- with a little room where a lesson earned
    # it. The quiz shows one question at a time behind a Next button, so a fourth
    # question costs nothing at all and is simply more practice.
    #
    # `key` is a range because it is a <div> with white-space: pre: it grows, and
    # a few lessons legitimately want six lines (the five special products, with
    # a blank line separating the squares from the cubes). The upper bounds guard
    # against a hero block long enough to push the opening paragraph off screen.
    EXACT = {"concepts": 3, "mistakes": 3}
    RANGES = {"steps": (4, 5), "quiz": (3, 4), "key": (3, 8), "body": (7, 18)}

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO_ROOT / "content"))
        try:
            from algebra import PATH as ALGEBRA
            from discrete_math import PATH as DISCRETE
            from philosophy import PATH as PHILOSOPHY
            from english import PATH as ENGLISH
            from differential_equations import PATH as DIFFERENTIAL_EQUATIONS
            from capital import PATH as CAPITAL
            from phenomenology import PATH as PHENOMENOLOGY
            from reading import PATH as READING
            from code_complete import PATH as CODE_COMPLETE
            from enterprise_patterns import PATH as ENTERPRISE_PATTERNS
            from intro_algorithms import PATH as INTRO_ALGORITHMS
            from domain_driven_design import PATH as DOMAIN_DRIVEN_DESIGN
            from design_patterns import PATH as DESIGN_PATTERNS
            from accelerate import PATH as ACCELERATE
            from wealth_of_nations import PATH as WEALTH_OF_NATIONS
            from leviathan import PATH as LEVIATHAN
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest("cannot import a content package: %s" % exc)
        cls.lessons = []
        for path in (DISCRETE, ALGEBRA, PHILOSOPHY, ENGLISH, DIFFERENTIAL_EQUATIONS,
                     CAPITAL, PHENOMENOLOGY, READING, CODE_COMPLETE,
                     ENTERPRISE_PATTERNS, INTRO_ALGORITHMS,
                     DOMAIN_DRIVEN_DESIGN, DESIGN_PATTERNS, ACCELERATE,
                     WEALTH_OF_NATIONS,
                     LEVIATHAN):
            for course in path["courses"]:
                for lesson in course["lessons"]:
                    cls.lessons.append(("%s/%s" % (course["slug"], lesson["slug"]), lesson))

    def test_counts_the_layout_depends_on(self):
        for where, lesson in self.lessons:
            for field, want in self.EXACT.items():
                with self.subTest(lesson=where, field=field):
                    self.assertEqual(
                        want, len(lesson[field]),
                        "%s has %d %s; the layout draws exactly %d"
                        % (where, len(lesson[field]), field, want),
                    )
            for field, (lo, hi) in self.RANGES.items():
                with self.subTest(lesson=where, field=field):
                    self.assertTrue(
                        lo <= len(lesson[field]) <= hi,
                        "%s has %d %s, outside %d-%d"
                        % (where, len(lesson[field]), field, lo, hi),
                    )

    def test_every_quiz_question_is_answerable(self):
        """Four choices, and a correct index that points at one of them."""
        for where, lesson in self.lessons:
            for i, q in enumerate(lesson["quiz"]):
                with self.subTest(lesson=where, question=i):
                    self.assertEqual(4, len(q["a"]), "%s quiz %d: not four choices" % (where, i))
                    self.assertTrue(
                        0 <= q["c"] < len(q["a"]),
                        "%s quiz %d: correct index %r is out of range" % (where, i, q["c"]),
                    )
                    self.assertTrue(
                        q["why"].strip(),
                        "%s quiz %d: no explanation. An unexplained answer teaches "
                        "the reader to guess again." % (where, i),
                    )
                    self.assertEqual(
                        len(set(q["a"])), len(q["a"]),
                        "%s quiz %d: two choices are identical" % (where, i),
                    )

    def test_fields_that_reach_metadata_stay_plain(self):
        """A lesson title becomes <title> and og:title.

        Those are not markup: a `x` math run there is six visible characters in
        a browser tab and in every link preview. Headings inside the page may
        use the shorthand -- render.esc_inline escapes first and then applies it
        -- but a title that also leaves the page may not.
        """
        for where, lesson in self.lessons:
            for field in ("title", "module"):
                with self.subTest(lesson=where, field=field):
                    self.assertNotIn(
                        "`", lesson[field],
                        "%s %s contains the math shorthand, but this field "
                        "reaches <title> and og:title as plain text"
                        % (where, field),
                    )

    def test_escaped_fields_carry_no_html(self):
        """Fields the renderer escapes must not contain entities or markup.

        `esc()` turns `&mdash;` into the six visible characters `&mdash;`. This
        is the single most likely authoring mistake on this path, because every
        neighbouring field wants the entity.
        """
        import re
        suspicious = re.compile(r"&[a-z]+;|&#\d+;|<[a-z/][^>]*>")
        for where, lesson in self.lessons:
            fields = [("title", lesson["title"]), ("module", lesson["module"]),
                      ("one_line", lesson["one_line"]), ("key_label", lesson["key_label"]),
                      ("read_title", lesson["read_title"]),
                      ("steps_title", lesson["steps_title"]),
                      ("quiz_title", lesson["quiz_title"]),
                      ("worked.title", lesson["worked"]["title"]),
                      ("standard[0]", lesson["standard"][0])]
            fields += [("key[%d]" % i, k) for i, k in enumerate(lesson["key"])]
            fields += [("worked.lines[%d]" % i, k) for i, k in enumerate(lesson["worked"]["lines"])]
            fields += [("concepts[%d].title" % i, t) for i, (t, _b) in enumerate(lesson["concepts"])]
            fields += [("steps[%d].title" % i, t) for i, (t, _b) in enumerate(lesson["steps"])]
            fields += [("mistakes[%d].title" % i, t) for i, (t, _b) in enumerate(lesson["mistakes"])]
            for kind, payload in lesson["body"]:
                if kind == "h3":
                    fields.append(("body h3", payload))
                elif kind == "math":
                    fields += [("body math", line) for line in payload]
            for name, value in fields:
                with self.subTest(lesson=where, field=name):
                    hit = suspicious.search(value)
                    self.assertIsNone(
                        hit,
                        "%s %s contains %r, which this field shows literally "
                        "because the renderer escapes it" % (where, name, hit.group(0) if hit else ""),
                    )


    # The body block kinds render._block draws; anything else raises at build.
    # "lab" is the optional placement marker (render.lab_position), drawn as
    # nothing and allowed once per lesson.
    BODY_KINDS = {"p", "h3", "math", "code", "ul", "ol", "def", "thm", "example", "proof", "lab"}

    def test_body_blocks_are_kinds_the_renderer_draws(self):
        """Every generated Subject, so a newly wired one is covered without
        an edit here. A `code` block must fit render.code_block_problems: at
        most 30 lines of at most 80 characters, no tab, no character reference
        (a code line is shown exactly as written)."""
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from build_paths import GENERATED_PATHS
        from mathpath import render
        for path in GENERATED_PATHS:
            for course in path["courses"]:
                for lesson in course["lessons"]:
                    for i, (kind, payload) in enumerate(lesson["body"]):
                        where = "%s/%s body[%d]" % (course["slug"], lesson["slug"], i)
                        with self.subTest(block=where):
                            self.assertIn(kind, self.BODY_KINDS)
                            if kind == "code":
                                self.assertEqual([], render.code_block_problems(payload), where)

    def test_the_code_block_limits_are_not_inert(self):
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from mathpath import render
        self.assertEqual((30, 80), (render.CODE_MAX_LINES, render.CODE_MAX_WIDTH))
        self.assertEqual([], render.code_block_problems(["int x = 0;"] * 30 + []))
        self.assertEqual([], render.code_block_problems(["x" * 80, "", "if (a && b) {", "x = a&b;"]))
        self.assertEqual([], render.code_block_problems({"lines": ["x;", "y;"], "marked": [2]}))
        for bad in ("x = 1;", ["x;"] * 31, ["x" * 81], ["\tx;"], ["a &amp;&amp; b"], [], ["x", 1],
                    {"lines": ["x;"], "marked": [2]}, {"lines": ["x;"], "flagged": [1]}):
            with self.subTest(bad=str(bad)[:30]):
                self.assertTrue(render.code_block_problems(bad))

class TestCourseFieldsCarryNoHtml(unittest.TestCase):
    """The course home escapes some course fields too, and nothing checked them.

    An outcome title written as `Say <em>record</em> both ways` reached a course
    home as six visible characters of markup, and Listen read the tag aloud.
    Every generated Subject is checked, not only the two the lesson-shape
    tests import.
    """

    def test_escaped_course_fields_carry_no_html(self):
        import re
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        sys.path.insert(0, str(REPO_ROOT / "content"))
        from build_paths import GENERATED_PATHS
        suspicious = re.compile(r"&[a-z]+;|&#\d+;|<[a-z/][^>]*>")
        for path in GENERATED_PATHS:
            for course in path["courses"]:
                fields = [("title", course["title"]), ("level", course["level"]),
                          ("assumes_long", course["assumes_long"])]
                fields += [("outcomes[%d].title" % i, t) for i, (t, _b) in enumerate(course["outcomes"])]
                for name, value in fields:
                    with self.subTest(course=course["slug"], field=name):
                        hit = suspicious.search(value)
                        self.assertIsNone(
                            hit, "%s %s contains %r, which the course home shows literally"
                            % (course["slug"], name, hit.group(0) if hit else ""))


class TestEveryLabBuilds(unittest.TestCase):
    """Every (lab, mode) a lesson asks for must actually produce a lab.

    A lesson names its widget by key and mode. Two things can go wrong quietly:
    a key that no longer exists, and a mode a lab does not handle and silently
    treats as its default. The first fails the build loudly; the second does
    not -- it ships a lesson on completing the square whose lab is showing the
    quadratic formula, and no markup assertion anywhere would notice.

    So each pair is built here, and each is required to differ from the lab's
    fallback. That is a weaker claim than "the mode is correct", which no test
    can make, but it is exactly the claim that catches a mode being ignored.
    """

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO_ROOT / "content"))
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        try:
            from mathpath import labs
            from algebra import PATH as ALGEBRA
            from discrete_math import PATH as DISCRETE
            from philosophy import PATH as PHILOSOPHY
            from english import PATH as ENGLISH
            from differential_equations import PATH as DIFFERENTIAL_EQUATIONS
            from capital import PATH as CAPITAL
            from phenomenology import PATH as PHENOMENOLOGY
            from reading import PATH as READING
            from code_complete import PATH as CODE_COMPLETE
            from enterprise_patterns import PATH as ENTERPRISE_PATTERNS
            from intro_algorithms import PATH as INTRO_ALGORITHMS
            from domain_driven_design import PATH as DOMAIN_DRIVEN_DESIGN
            from design_patterns import PATH as DESIGN_PATTERNS
            from accelerate import PATH as ACCELERATE
            from wealth_of_nations import PATH as WEALTH_OF_NATIONS
            from leviathan import PATH as LEVIATHAN
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest("cannot import the lab kit: %s" % exc)
        cls.labs = labs
        cls.used = []
        for path in (DISCRETE, ALGEBRA, PHILOSOPHY, ENGLISH, DIFFERENTIAL_EQUATIONS,
                     CAPITAL, PHENOMENOLOGY, READING, CODE_COMPLETE,
                     ENTERPRISE_PATTERNS, INTRO_ALGORITHMS,
                     DOMAIN_DRIVEN_DESIGN, DESIGN_PATTERNS, ACCELERATE,
                     WEALTH_OF_NATIONS,
                     LEVIATHAN):
            for course in path["courses"]:
                for lesson in course["lessons"]:
                    key, cfg = lesson["lab"]
                    cls.used.append((path["slug"], course["slug"], lesson["slug"], key, cfg))

    def test_every_lesson_names_a_lab_that_exists(self):
        unknown = sorted({key for _p, _c, _l, key, _cfg in self.used
                          if key not in self.labs.REGISTRY})
        self.assertEqual(
            [], unknown,
            "lesson(s) name a lab that is not in the registry: %s. Known labs: %s"
            % (", ".join(unknown), ", ".join(sorted(self.labs.REGISTRY))),
        )

    def test_every_lab_builds_and_assigns_redraw(self):
        for slug, course, lesson, key, cfg in self.used:
            with self.subTest(lesson="%s/%s" % (course, lesson)):
                lab = self.labs.build(key, cfg)
                self.assertTrue(lab.markup.strip(), "%s produced no markup" % key)
                self.assertTrue(lab.script.strip(), "%s produced no script" % key)
                self.assertIn(
                    "window.redrawLab", lab.script,
                    "%s never assigns window.redrawLab, so scripts/labcheck.js "
                    "cannot redraw it and a broken control would go unnoticed" % key,
                )

    def _every_mode(self):
        """(key, mode, lab) for every mode of every registered kit.

        Iterating the REGISTRY rather than the lessons is deliberate: a kit is
        written before its course is, so the modes that most need checking are
        exactly the ones no lesson names yet. A kit that declares no MODES
        tuple is skipped; a mode that refuses an incomplete cfg is behaving
        correctly and is skipped too.
        """
        import importlib
        for key in sorted(self.labs.REGISTRY):
            module = importlib.import_module(self.labs.REGISTRY[key].__module__)
            for mode in getattr(module, "MODES", ()) or ():
                try:
                    yield key, mode, self.labs.build(key, {"mode": mode})
                except Exception:          # needs a preset or a view: correct
                    continue

    def test_lab_headings_carry_no_html(self):
        """A lab's own headings are escaped, so an entity there ships as text.

        render.py passes `lab.title` and `lab.subtitle` through `esc()` and
        `lab.panel_title` through `esc_inline()`, which escapes first. Writing
        `&minus;` in one of them therefore shows the reader the six characters
        `&minus;` in the heading above the widget -- and because these fields
        are nearly always arithmetic notation, it reads as a broken lab rather
        than a broken page.

        There is a sibling guard for the LESSON fields the renderer escapes.
        There was none for the lab's own, which is why twelve of these shipped
        across four kits before anyone looked at a rendered page.
        """
        import re
        suspicious = re.compile(r"&[a-z]+;|&#\d+;|<[a-z/][^>]*>")
        for key, mode, lab in self._every_mode():
            for name, value in (("title", lab.title), ("subtitle", lab.subtitle),
                                ("panel_title", lab.panel_title)):
                with self.subTest(lab=key, mode=mode, field=name):
                    hit = suspicious.search(value or "")
                    self.assertIsNone(
                        hit,
                        "%s:%s %s contains %r, which this field shows literally "
                        "because the renderer escapes it" % (key, mode, name,
                                                             hit.group(0) if hit else ""),
                    )

    def test_no_lab_duplicates_an_element_id(self):
        """Two elements with one id resolve differently here and in a browser.

        `document.getElementById` returns the FIRST match in document order.
        The shim in scripts/labcheck.js stores ids in a Map, so the LAST
        registration wins. A duplicated id can therefore resolve to the right
        element under labcheck and the wrong one for every reader, which is a
        gap labcheck cannot close by getting better -- it is what this check is
        for.

        Both instances found this way were silent: a slider sharing its id with
        the svg above it read `undefined` and computed NaN, and two KPI rows
        sharing theirs with sliders had innerHTML written onto a range input
        and never updated.
        """
        import re
        pattern = re.compile(r'\bid="([A-Za-z0-9_\-]+)"')
        for key, mode, lab in self._every_mode():
            with self.subTest(lab=key, mode=mode):
                ids = pattern.findall((lab.markup or "") + (lab.controls or ""))
                dupes = sorted({i for i in ids if ids.count(i) > 1})
                self.assertEqual(
                    [], dupes,
                    "%s:%s declares %s twice; a browser resolves getElementById "
                    "to the first, labcheck's shim to the last"
                    % (key, mode, ", ".join(dupes)),
                )

    def test_no_lab_reaches_through_parent_element(self):
        """A lab must find an element by its own id, not by walking the tree.

        This is the specific defect that shipped once: a lab hid a control with
        `input.parentElement.hidden = true`, the markup later gained a wrapper,
        and the lesson rendered a dead panel that every markup assertion passed.
        Giving the wrapper an id costs one attribute and cannot break that way.

        There WAS a broader test here -- every id a lab reads must appear in its
        own markup -- and it was removed because it could not tell a bug from the
        normal shape of these labs. One lab function serves up to ten modes and
        looks its elements up conditionally:

            var inA1 = (MODE === 'binomial') ? null : document.getElementById('sqA1');

        A static scan sees a read of `sqA1` and markup that, in binomial mode,
        does not declare it, and reports 28 lessons broken. Every one was a false
        positive. The real question -- does this lab ever dereference null? -- is
        a question about EXECUTION, and scripts/labcheck.js answers it properly by
        running all 229 generated pages in a DOM and failing on the throw. A
        static approximation of a dynamic property was worse than no test,
        because it would have been silenced rather than believed.
        """
        import re
        walk = re.compile(r"\.parentElement\b|\.parentNode\b")
        for slug, course, lesson, key, cfg in self.used:
            with self.subTest(lesson="%s/%s" % (course, lesson)):
                lab = self.labs.build(key, cfg)
                hit = walk.search(lab.script)
                self.assertIsNone(
                    hit,
                    "lab %r walks the DOM with %s instead of reading an id it "
                    "declares; give the element an id" % (key, hit.group(0) if hit else ""),
                )

    def test_labs_use_only_classes_the_stylesheet_defines(self):
        """A lab styled by a class that does not exist renders unstyled.

        Nothing else here would notice: the markup is valid, the page builds,
        the lab runs and paints. The reader gets a control panel with no panel.
        There is exactly one stylesheet on this path and it is generated, so
        "does this class exist" is a question with a definite answer.
        """
        import re
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        try:
            from mathpath import theme
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest("cannot import the stylesheet: %s" % exc)
        defined = set(re.findall(r"\.([a-zA-Z][\w-]*)", theme.stylesheet()))
        # Classes the RENDERER wraps a lab in, rather than the lab itself.
        frame = {"card", "lab-main", "side-panel", "practice", "choice-grid",
                 "feedback", "score", "practice-head", "small-copy", "math", "mathblock"}
        seen = set()
        for _slug, _course, _lesson, key, cfg in self.used:
            if (key, cfg.get("mode")) in seen:
                continue
            seen.add((key, cfg.get("mode")))
            lab = self.labs.build(key, cfg)
            used = set()
            for chunk in (lab.markup, lab.controls):
                for value in re.findall(r'class="([^"]+)"', chunk):
                    used |= set(value.split())
            unknown = sorted(c for c in used if c not in defined and c not in frame)
            with self.subTest(lab=key, mode=cfg.get("mode")):
                self.assertEqual(
                    [], unknown,
                    "lab %r uses CSS class(es) %s that scripts/mathpath/theme.py "
                    "does not define, so that element ships unstyled"
                    % (key, ", ".join(unknown)),
                )

    def test_a_mode_is_not_silently_ignored(self):
        """Distinct modes of one lab must produce distinct labs."""
        by_key = {}
        for _s, _c, _l, key, cfg in self.used:
            by_key.setdefault(key, {})[cfg.get("mode")] = cfg
        for key, modes in sorted(by_key.items()):
            if len(modes) < 2:
                continue
            built = {}
            for mode, cfg in modes.items():
                lab = self.labs.build(key, cfg)
                built.setdefault(lab.markup + lab.controls + lab.script, []).append(mode)
            collisions = [ms for ms in built.values() if len(ms) > 1]
            self.assertEqual(
                [], collisions,
                "lab %r renders identically for modes %s, so at least one of "
                "those lessons is showing a widget for a different lesson"
                % (key, collisions),
            )


# ---------------------------------------------------------------------------
# The pinned cross-course conventions
# ---------------------------------------------------------------------------
# Eight courses, authored at eight different times, now share one origin. The
# review before course 3 landed found all of them drifting in the same three
# places, course 4's source package arrived drifting in all three again -- a
# light block with no accent tokens and no prefers-color-scheme path, and a
# fourth theme key -- and course 5's arrived with a shape of its own again: a
# <button id="themeBtn"> whose label was swapped between two glyphs from
# script, no setupTheme(), the theme applied AFTER paint so the page flashed,
# and a fifth theme key. Every variant looked correct inside its own course:
#
#   * three incompatible pager families, so "the next lesson link" was a
#     different component on each course;
#   * light palette token values that differ by a digit or two per page, so the
#     page ground shifts as a reader walks the library;
#   * a theme-toggle button whose accessible name was rewritten from JavaScript
#     to describe the NEXT state on some pages and the CURRENT state on others,
#     which is two different meanings for one control.
#
# None of that fails a single-course review and all of it is visible to a
# reader crossing a course boundary. So it is pinned below, character for
# character, and the NEXT course package to invent its own variant fails here
# -- as every package so far has, which is why nothing here is relaxed to
# accommodate one.

# The light palette is checked on rendered backgrounds, including tinted
# panels and page glows. A bare --bg contrast calculation is insufficient.
# A page declares only the tokens it uses; shared values remain pinned.
LIGHT_PALETTE = {
    "--bg": "#edf4f8",
    "--bg-2": "#f9fbfd",
    "--panel": "rgba(255, 255, 255, 0.94)",
    "--panel-solid": "#ffffff",
    "--panel-2": "#f3f8fb",
    "--panel-3": "#eaf2f7",
    "--text": "#102433",
    "--muted": "#4f6373",
    "--line": "rgba(24, 62, 88, 0.13)",
    "--line-strong": "rgba(24, 62, 88, 0.24)",
    "--cyan": "#0b6875",
    "--cyan-2": "#0b6d79",
    "--green": "#0d6e48",
    "--red": "#b9242e",
    "--amber": "#8a5a06",
    "--purple": "#6b46d6",
    "--blue": "#1d5fd0",
    "--on-accent": "#ffffff",
    "--shadow": "0 22px 55px rgba(39, 77, 101, 0.14)",
}

# Light has TWO paths, and both must carry the same values: the explicit toggle
# ([data-theme="light"]) and the system preference, for the reader who never
# touches the toggle. A component-level `[data-theme="light"] .foo {…}` rule
# reaches only the first of them, which is precisely how the two paths drift
# apart -- so components read tokens and nothing else.
LIGHT_TOGGLE_SELECTOR = '[data-theme="light"]'
LIGHT_MEDIA_PRELUDE = "@media (prefers-color-scheme: light)"
LIGHT_MEDIA_SELECTOR = ':root:not([data-theme="dark"])'

STYLE_BLOCK_RE = re.compile(r"<style[^>]*>(.*?)</style>", re.S | re.I)
CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
CSS_VARIABLE_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;{}]+);")

# The lesson pager, verbatim. Class names are exactly lesson-nav /
# lesson-link prev / lesson-link next; the retired families below are the ones
# the courses shipped separately and must never come back.
LESSON_NAV_MARKUP = '<nav class="lesson-nav" data-ui="lesson-navigation" aria-label="Course and lesson links">'
LESSON_NAV_RE = re.compile(r"<nav class=\"lesson-nav\"[^>]*>(.*?)</nav>", re.S)
PAGER_ANCHOR_RE = re.compile(r"<a\s+([^>]*?)>(.*?)</a>", re.S)
ATTRIBUTE_RE = re.compile(r"([A-Za-z_:][-\w:.]*)\s*=\s*\"([^\"]*)\"")
# Document links display the kind and literal destination title. Adjacency
# metadata preserves existing URLs without prescribing a curriculum order.
PAGER_BODY_RE = re.compile(
    r"\A\s*<span>([^<]+)</span>\s*<strong>(.+?)</strong>\s*\Z", re.S
)
RETIRED_PAGER_MARKUP = (
    "lesson-pager", "pager-link",
    'class="prev"', 'class="next"', 'class="dir"', 'class="name"',
)

# The theme toggle, verbatim. The label is STATIC and direction-neutral, so it
# is accurate in both states; a label rewritten per state has to pick between
# describing the current theme and the next one, and the courses picked
# differently. type="button" keeps it out of any form submission.
THEME_TOGGLE_MARKUP = (
    '<button class="icon-btn" id="themeToggle" type="button" '
    'aria-label="Toggle light and dark theme" title="Toggle theme">'
)
# An accessible name written from script, with the value expression captured.
# Only a THEME label is a violation: a lesson widget that labels itself from
# script is ordinary, but the theme toggle's name must not depend on state.
SCRIPTED_LABEL_RE = re.compile(
    r"""(?:setAttribute\s*\(\s*(['"])aria-label\1\s*,|\.\s*ariaLabel\s*=)([^;\n]*)"""
)


def stylesheet(text):
    """Every <style> block of one document, CSS comments removed.

    Comments are stripped so the prose that DOCUMENTS these conventions (the
    header comment on each page explains the two light paths and quotes the
    component-override anti-pattern) is never mistaken for a rule.
    """
    return "\n".join(
        CSS_COMMENT_RE.sub(" ", block) for block in STYLE_BLOCK_RE.findall(text)
    )


def css_rules(css):
    """(enclosing at-rule preludes, selector, declarations) for every rule."""
    rules = []
    stack = []
    buffer = []
    for char in css:
        if char == "{":
            stack.append(re.sub(r"\s+", " ", "".join(buffer)).strip())
            buffer = []
        elif char == "}":
            if stack:
                rules.append((tuple(stack[:-1]), stack.pop(), "".join(buffer)))
            buffer = []
        else:
            buffer.append(char)
    return rules


def css_variables(declarations):
    return {
        name: re.sub(r"\s+", " ", value).strip()
        for name, value in CSS_VARIABLE_RE.findall(declarations)
    }


def light_paths(text):
    """{"toggle": [...], "media": [...]} -- the custom properties each path sets."""
    paths = {"toggle": [], "media": []}
    for context, selector, declarations in css_rules(stylesheet(text)):
        if not context and selector == LIGHT_TOGGLE_SELECTOR:
            paths["toggle"].append(css_variables(declarations))
        elif (context == (LIGHT_MEDIA_PRELUDE,)
              and selector == LIGHT_MEDIA_SELECTOR):
            paths["media"].append(css_variables(declarations))
    return paths


def light_component_overrides(text):
    """Selectors that scope a component to the toggle path only."""
    return [
        selector
        for _context, selector, _declarations in css_rules(stylesheet(text))
        if LIGHT_TOGGLE_SELECTOR in selector and selector != LIGHT_TOGGLE_SELECTOR
    ]


def pager_anchors(text):
    """[(attributes, inner markup)] of one page's lesson pager, in document order."""
    anchors = []
    for inner in LESSON_NAV_RE.findall(text):
        for attributes, body in PAGER_ANCHOR_RE.findall(inner):
            anchors.append((dict(ATTRIBUTE_RE.findall(attributes)), body))
    return anchors


class TestPinnedConventions(SiteFixture):
    """One library, one pager, one light palette, one theme toggle.

    Every assertion here is about a convention that CROSSES course boundaries.
    A course is free to have its own lessons, its own charts and its own
    layout; it is not free to have its own version of the navigation control, of
    the light theme, or of the theme toggle, because a reader walks from one
    course into the next and those three are what they carry with them.

    These fail loudly on purpose. A future course that reintroduces its own
    variant should fail here, in a suite that names the pinned form, rather than
    pass review because the variant looks fine inside its own course.
    """

    def pages(self):
        return [(str(doc.path.relative_to(REPO_ROOT)), doc) for doc in self.documents]

    # -- the light palette --------------------------------------------------

    def test_every_page_declares_both_light_paths(self):
        """A page with one light path is a page that is light for half its readers.

        The toggle path serves the reader who chose light; the media path serves
        the reader who never touched the toggle and whose OS is light. Course 3
        arrived with the toggle path only -- no
        @media (prefers-color-scheme: light) block at all -- which reads as
        "light mode is broken" to everyone in the second group.
        """
        for page, doc in self.pages():
            with self.subTest(page=page):
                paths = light_paths(doc.text)
                self.assertEqual(
                    1,
                    len(paths["toggle"]),
                    "expected exactly one `%s { … }` block, found %d"
                    % (LIGHT_TOGGLE_SELECTOR, len(paths["toggle"])),
                )
                self.assertEqual(
                    1,
                    len(paths["media"]),
                    "expected exactly one `%s { %s { … } }` block, found %d"
                    % (LIGHT_MEDIA_PRELUDE, LIGHT_MEDIA_SELECTOR, len(paths["media"])),
                )

    def test_both_light_paths_declare_identical_values(self):
        """The two paths are one palette written twice; they may not disagree."""
        for page, doc in self.pages():
            paths = light_paths(doc.text)
            if not (paths["toggle"] and paths["media"]):
                continue  # reported by test_every_page_declares_both_light_paths
            toggle, media = paths["toggle"][0], paths["media"][0]
            for token in sorted(set(toggle) | set(media)):
                with self.subTest(page=page, token=token):
                    self.assertEqual(
                        toggle.get(token),
                        media.get(token),
                        "%s differs between the toggle path and the system-preference "
                        "path; the two are the same palette and must be "
                        "value-identical" % token,
                    )

    def test_light_palette_values_are_the_pinned_ones(self):
        """The palette is pinned, and the pinned values are contrast-checked.

        A page declares only the tokens it uses, so a missing token is fine. A
        token declared with its own slightly different value is not: those are
        the "improvements" that put four different --muted values in one library
        and drop a heading below 4.5:1 on one page of it.
        """
        for page, doc in self.pages():
            for label, blocks in sorted(light_paths(doc.text).items()):
                for declarations in blocks:
                    for token, value in sorted(declarations.items()):
                        if token not in LIGHT_PALETTE:
                            continue
                        with self.subTest(page=page, path=label, token=token):
                            self.assertEqual(
                                LIGHT_PALETTE[token],
                                value,
                                "%s is pinned; do not re-tune it per page" % token,
                            )

    def test_light_palette_is_identical_across_every_page_that_declares_it(self):
        """Same token, same value, library-wide -- including page-local tokens.

        LIGHT_PALETTE pins the shared tokens. A course that adds one of its own
        (a chart grid line, a code surface) is still bound by this: the second
        page to declare that token must declare the same value, or the library
        has two light themes wearing one name.
        """
        values = {}
        for page, doc in self.pages():
            for blocks in light_paths(doc.text).values():
                for declarations in blocks:
                    for token, value in declarations.items():
                        values.setdefault(token, {}).setdefault(value, []).append(page)
        for token, seen in sorted(values.items()):
            with self.subTest(token=token):
                self.assertEqual(
                    1,
                    len(seen),
                    "%s has %d different light values across the library: %s"
                    % (
                        token,
                        len(seen),
                        "; ".join(
                            "%s on %d page(s) (e.g. %s)" % (value, len(pages), pages[0])
                            for value, pages in sorted(seen.items())
                        ),
                    ),
                )

    def test_no_component_is_scoped_to_the_toggle_path_alone(self):
        """`[data-theme="light"] .foo` is how the two light paths drift apart.

        Such a rule applies when the reader clicked the toggle and NOT when
        their OS is light, so that reader gets the light ground with dark-theme
        ink on that component alone. Components read tokens; only the palette
        blocks name a theme.
        """
        for page, doc in self.pages():
            with self.subTest(page=page):
                self.assertEqual(
                    [],
                    light_component_overrides(doc.text),
                    "component-level light override(s); move the value into the "
                    "palette tokens both light paths declare",
                )

    # -- the lesson pager ---------------------------------------------------

    def test_every_lesson_carries_the_pinned_pager_markup(self):
        by_url = {served_path(doc.path): doc for doc in self.documents}
        for url in sorted(LESSON_PAGES):
            doc = by_url.get(url)
            with self.subTest(lesson=url):
                self.assertIsNotNone(doc, "%s is not published" % url)
                self.assertEqual(
                    1,
                    doc.text.count(LESSON_NAV_MARKUP),
                    "expected exactly one pager opening tag, verbatim:\n  %s"
                    % LESSON_NAV_MARKUP,
                )

    def test_pager_anchors_use_the_pinned_class_names(self):
        """Exactly lesson-link prev / lesson-link next, and nothing else."""
        by_url = {served_path(doc.path): doc for doc in self.documents}
        for title, home, slugs in ALL_COURSES:
            urls = [lesson_url(home, slug) for slug in slugs]
            for index, url in enumerate(urls):
                doc = by_url.get(url)
                if doc is None:
                    continue  # reported by TestPublishedLayout
                anchors = pager_anchors(doc.text)
                first, last = index == 0, index == len(urls) - 1
                expected = ([] if first else ["lesson-link prev"]) + ["lesson-link next"]
                with self.subTest(course=title, lesson=url):
                    self.assertEqual(
                        expected,
                        [attrs.get("class") for attrs, _body in anchors],
                        "the pager's anchors must be exactly %s, in that order. "
                        "The first lesson omits the prev anchor entirely rather "
                        "than shipping a disabled one." % expected,
                    )
                for attrs, body in anchors:
                    with self.subTest(course=title, lesson=url, anchor=attrs.get("class")):
                        self.assertEqual(
                            set(),
                            set(attrs) - {"class", "href", "rel"},
                            "a pager anchor carries only class, href and rel",
                        )
                        self.assertRegex(
                            body,
                            PAGER_BODY_RE,
                            "a pager anchor is <span>kind</span> then "
                            "<strong>label</strong>; no other elements",
                        )
                        kind, label = PAGER_BODY_RE.match(body).groups()
                        terminal = attrs.get("href") == "../"
                        self.assertEqual("Course" if terminal else "Lesson", kind,
                                         "neutral taxonomic document kind")
                        target = by_url[urllib.parse.urljoin(url, attrs["href"])]
                        from test_course_ui import Elements, words
                        heading = Elements(target.text).find("title")
                        self.assertEqual(1, len(heading))
                        self.assertEqual(words(heading[0]).split(" | " + kind + " | ")[0], html.unescape(label),
                                         "neutral literal document title; no pager ordinal")

    def test_pager_rel_asserts_only_true_document_relationships(self):
        """rel=prev/next inside a course; no rel on the link out of one.

        The last lesson's forward link points at the COURSE HOME, which is not
        the next document in the sequence, so rel="next" there asserts a
        relationship that is not true.
        """
        by_url = {served_path(doc.path): doc for doc in self.documents}
        for title, home, slugs in ALL_COURSES:
            urls = [lesson_url(home, slug) for slug in slugs]
            for index, url in enumerate(urls):
                doc = by_url.get(url)
                if doc is None:
                    continue
                for attrs, _body in pager_anchors(doc.text):
                    direction = (attrs.get("class") or "").split()[-1]
                    terminal = direction == "next" and index == len(urls) - 1
                    with self.subTest(course=title, lesson=url, anchor=direction):
                        if terminal:
                            self.assertNotIn(
                                "rel",
                                attrs,
                                "the last lesson's forward link goes to the course "
                                "home (%s); it must carry no rel attribute" % home,
                            )
                            self.assertEqual(
                                "../", attrs.get("href"), "it points at the course home"
                            )
                        else:
                            self.assertEqual(
                                direction,
                                attrs.get("rel"),
                                'a pager anchor inside the sequence declares rel="%s"'
                                % direction,
                            )

    def test_no_page_ships_a_retired_pager_variant(self):
        """The three families that shipped separately must not come back."""
        for page, doc in self.pages():
            for markup in RETIRED_PAGER_MARKUP:
                with self.subTest(page=page, retired=markup):
                    self.assertNotIn(
                        markup,
                        doc.text,
                        "retired pager markup %r; the pinned pager is %s with "
                        "lesson-link prev / lesson-link next anchors"
                        % (markup, LESSON_NAV_MARKUP),
                    )

    # -- the theme toggle ---------------------------------------------------

    def test_every_page_ships_the_pinned_theme_toggle(self):
        for page, doc in self.pages():
            with self.subTest(page=page):
                self.assertEqual(
                    1,
                    doc.text.count(THEME_TOGGLE_MARKUP),
                    "expected exactly one theme toggle, verbatim:\n  %s"
                    % THEME_TOGGLE_MARKUP,
                )

    def test_pinned_convention_scanners_are_not_inert(self):
        """Each scanner above must actually detect the variant it forbids.

        A guard that cannot fail is worse than no guard: it reads as coverage.
        Every helper is handed the defect it exists to catch, and one benign
        near-miss, so a regex that quietly stops matching is caught here.
        """
        drifted = (
            "<style>[data-theme=\"light\"] { --bg: #eef4f8; }"
            "@media (prefers-color-scheme: light) {"
            " :root:not([data-theme=\"dark\"]) { --bg: #edf4f8; } }</style>"
        )
        paths = light_paths(drifted)
        self.assertEqual([{"--bg": "#eef4f8"}], paths["toggle"])
        self.assertEqual([{"--bg": "#edf4f8"}], paths["media"])

        self.assertEqual(
            ['[data-theme="light"] .rule-output'],
            light_component_overrides(
                '<style>[data-theme="light"] .rule-output { color: #111; }</style>'
            ),
            "a component scoped to the toggle path alone must be reported",
        )
        self.assertEqual(
            [],
            light_component_overrides(
                "<style>/* never write [data-theme=\"light\"] .foo {…} */"
                '[data-theme="light"] { --bg: #edf4f8; }</style>'
            ),
            "documenting the anti-pattern in a comment is not committing it",
        )

        anchors = pager_anchors(
            '<nav class="lesson-nav" aria-label="Course and lesson links">'
            '<a class="lesson-link prev" href="../a/" rel="prev">'
            "<span>Lesson</span><strong>A</strong></a>"
            '<a class="lesson-link next" href="../">'
            "<span>Course</span><strong>Course home</strong></a></nav>"
        )
        self.assertEqual(
            ["lesson-link prev", "lesson-link next"],
            [attrs["class"] for attrs, _body in anchors],
        )
        self.assertNotIn("rel", anchors[1][0], "the terminal link carries no rel")
        for _attrs, body in anchors:
            self.assertRegex(body, PAGER_BODY_RE)

        themed = 'x.setAttribute("aria-label", light ? "Switch to the dark theme" : "y");'
        match = SCRIPTED_LABEL_RE.search(themed)
        self.assertIsNotNone(match, "a scripted aria-label must be found")
        self.assertRegex(match.group(2), THEMEISH_KEY_RE)
        other = 'chart.setAttribute("aria-label", "Payoff at expiration");'
        match = SCRIPTED_LABEL_RE.search(other)
        self.assertIsNotNone(match)
        self.assertNotRegex(
            match.group(2),
            THEMEISH_KEY_RE,
            "labelling a lesson widget from script is ordinary and must not fail",
        )

    def test_no_page_rewrites_the_toggle_label_from_script(self):
        """A static label is accurate in both states; a scripted one is a fork.

        "Switch to the dark theme" and "Toggle light and dark theme" are two
        different contracts with a screen reader, and pages that rewrote the
        label chose differently -- some named the next state, some the current
        one. The pinned label is direction-neutral, so nothing has to be
        rewritten and nothing can disagree.
        """
        for page, doc in self.pages():
            scripted = [
                match.group(0).strip()
                for match in SCRIPTED_LABEL_RE.finditer(doc.text)
                if THEMEISH_KEY_RE.search(match.group(2) or "")
            ]
            with self.subTest(page=page):
                self.assertEqual(
                    [],
                    scripted,
                    "the theme control's accessible name is written from script. "
                    "The pinned toggle carries a static, direction-neutral "
                    "aria-label plus title and needs no runtime rewrite.",
                )


def is_internal_relative(value):
    if not value or value.startswith(("#", "//")):
        return False
    scheme = urllib.parse.urlsplit(value).scheme.lower()
    return scheme == ""


def read_text_or_none(path):
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestDataAssetsCannotBecomeLoads(unittest.TestCase):
    """The CI scanner lets a published .json DATA asset carry absolute URLs.

    That is only safe while no page can turn such a string into a request. A
    citation in a dataset loads nothing; a citation handed to fetch() is a
    third-party request. This test is the compensating control for that
    carve-out: if any page ever gains a network primitive, the exemption stops
    being safe and this fails first.
    """

    def test_no_page_can_perform_a_network_request(self):
        primitives = re.compile(
            r"(?:\bnew\s+(?:WebSocket|XMLHttpRequest|EventSource)\s*\()"
            r"|(?:(?<![\w.])fetch\s*\()"
            r"|(?:\.(?:sendBeacon|importScripts)\s*\()"
            r"|(?:\bimportScripts\s*\()"
        )
        offenders = []
        for path in sorted(SITE_ROOT.rglob("*.html")):
            # The sign-in pages fetch the token endpoint and Graph. They are the
            # only two, they are named in AUTH_PAGES, and everything else in this
            # sweep still applies to them.
            if served_path(path) in AUTH_PAGES:
                continue
            text = path.read_text(encoding="utf-8")
            for match in primitives.finditer(text):
                start = text.rfind("\n", 0, match.start()) + 1
                line = text[start:text.find("\n", match.start())]
                if line.lstrip().startswith(("*", "//", "<!--")):
                    continue
                offenders.append("%s: %s" % (served_path(path), match.group(0)))
        self.assertEqual(
            [],
            offenders,
            "a page gained a network primitive: %s. Published .json assets are "
            "allowed to contain absolute URLs as data precisely because nothing "
            "can request them; that stops being true here." % offenders,
        )


# The sign-in feature shipped once with no way in.
#
# /progress/ and its Microsoft sign-in were built, published, tested and served
# 200 -- and were unreachable in practice. The only link into them was one
# sentence of body copy under a lesson's completion button reading "Carry it to
# another device", which names a benefit rather than an action; the site index
# did not mention them at all. Every invariant in this file passed, because
# every invariant asked whether the pages EXISTED and none asked whether a
# reader could FIND them. A published page nobody can reach is not a feature.
#
# So the rule is tied to the capability, not to a hand-kept list of URLs: if a
# page can RECORD a completion mark, it must offer a way to the page that SYNCS
# them. Add a path, and its lessons inherit this the day they are generated.
#
# The site index is named separately for the reason the bug was reported: it is
# where a reader looks first, and it is not a lesson.
SIGNIN_HREF = "/progress/"
SIGNIN_LINK_ID = "signinLink"
PROGRESS_TOGGLE_ID = "progressToggle"


class TestTheWayIntoSignIn(SiteFixture):
    """Whatever can record a mark must be able to reach what syncs it."""

    def pages_that_must_offer_it(self):
        """The site index, plus every page carrying a completion toggle."""
        for document in self.documents:
            url = served_path(document.path)
            if url == SITE_INDEX or PROGRESS_TOGGLE_ID in document.ids:
                yield url, document

    def test_the_pages_that_must_offer_sign_in_exist(self):
        """Guard the guard: an empty sweep must not read as a pass."""
        found = [url for url, _doc in self.pages_that_must_offer_it()]
        self.assertIn(SITE_INDEX, found, "the site index was not swept")
        self.assertGreater(
            len(found), 100,
            "only %d page(s) claim a completion toggle; this sweep is meant to "
            "cover the whole generated library, so either the toggle's id "
            "changed or the pages stopped carrying it" % len(found),
        )

    def test_every_such_page_links_to_progress(self):
        missing = []
        for url, document in self.pages_that_must_offer_it():
            targets = {
                urllib.parse.urljoin(url, value)
                for tag, attr, value, _line in document.urls
                if tag == "a" and attr == "href"
            }
            if SIGNIN_HREF not in targets:
                missing.append(url)
        self.assertEqual(
            [], sorted(missing),
            "these pages can record a completion mark but offer no link to %s, "
            "so the marks they take can never leave the browser that took "
            "them: %s" % (SIGNIN_HREF, sorted(missing)),
        )

    def test_the_link_is_in_the_masthead_and_not_only_in_body_copy(self):
        """A sentence inside an article is not a way in; the masthead is.

        This is the exact defect that shipped: a real link to /progress/
        existed on every lesson, so the test above would have passed while the
        feature stayed invisible. What makes it findable is that it sits in
        the persistent chrome, in the same place on every page.
        """
        missing = []
        for url, document in self.pages_that_must_offer_it():
            if SIGNIN_LINK_ID not in document.ids:
                missing.append(url)
        self.assertEqual(
            [], sorted(missing),
            'these pages have no masthead sign-in control (id="%s"). A link '
            "buried in body copy is why this feature shipped unreachable: %s"
            % (SIGNIN_LINK_ID, sorted(missing)),
        )

    def test_the_masthead_control_resolves_to_progress_from_every_depth(self):
        """The href is relative, so its depth is wrong page-type by page-type.

        A lesson sits two levels down and a course home one; the same string
        cannot serve both. Nothing else here would notice -- a wrong relative
        href is valid markup that 404s only when clicked.
        """
        wrong = []
        for url, document in self.pages_that_must_offer_it():
            match = re.search(
                r'<a[^>]*id="%s"[^>]*href="([^"]*)"' % SIGNIN_LINK_ID, document.text
            ) or re.search(
                r'<a[^>]*href="([^"]*)"[^>]*id="%s"' % SIGNIN_LINK_ID, document.text
            )
            if match is None:
                continue  # absence is the previous test's failure, not this one's
            resolved = urllib.parse.urljoin(url, match.group(1))
            if resolved != SIGNIN_HREF:
                wrong.append("%s -> %s (resolves to %s)" % (url, match.group(1), resolved))
        self.assertEqual(
            [], sorted(wrong),
            "the masthead sign-in href does not resolve to %s from these "
            "pages, so clicking it 404s: %s" % (SIGNIN_HREF, sorted(wrong)),
        )

    def test_the_control_shares_its_group_with_the_theme_toggle(self):
        """The masthead is `justify-content: space-between`.

        That layout spreads its CHILDREN, so adding the sign-in as a fourth
        bare child does not put it beside the toggle -- it strands it in the
        middle of the bar, and on a lesson page (which has no nav) it lands
        dead centre. The two right-hand controls must therefore be one child.

        No other invariant here can see this: the markup is valid, the link
        resolves, and the page looks broken only to a person.
        """
        stranded = []
        for url, document in self.pages_that_must_offer_it():
            group = re.search(
                r'<div class="topbar-actions">(.*?)</div>', document.text, re.S
            )
            if group is None:
                stranded.append("%s (no .topbar-actions group)" % url)
                continue
            inner = group.group(1)
            if 'id="%s"' % SIGNIN_LINK_ID not in inner or 'id="themeToggle"' not in inner:
                stranded.append("%s (group does not hold both controls)" % url)
        self.assertEqual(
            [], sorted(stranded),
            "the sign-in control and the theme toggle must sit in one "
            ".topbar-actions child, or space-between spreads them apart: %s"
            % sorted(stranded),
        )


# Two defects that shipped to production together, both visible on /progress/
# and neither catchable by anything already here.
ESCAPED_ENTITY_RE = re.compile(r"&amp;#\d+;")
HIDDEN_RULE_RE = re.compile(r"\[hidden\]\s*\{[^}]*display:\s*none\s*!important")
# A selector that only theme.py writes, so "this page inlines the shared
# stylesheet" is a fact about the page rather than a list to maintain.
HIDDEN_ELEMENT_RE = re.compile(r"<([a-zA-Z][a-zA-Z0-9]*)[^>]*?\shidden(?=[\s/>=])[^>]*>")
CLASS_ATTR_RE = re.compile(r'class="([^"]*)"')
DISPLAY_DECL_RE = re.compile(r"(?<![-a-z])display\s*:")


class TestChromeRendersWhatItMeans(SiteFixture):
    """Markup that reaches the reader as its own source text is a defect."""

    def test_no_page_ships_a_double_escaped_character_entity(self):
        """"&#10003;" escaped once more is the literal text &#10003;.

        topbar() escapes any brand mark that is not already markup, which is
        right for a course number and wrong for an entity. Both sign-in pages
        therefore drew the string "&#10003;" where the logo belongs, in the
        masthead, on the two pages a reader is asked to trust with a sign-in.
        """
        offenders = []
        for doc in self.documents:
            for match in ESCAPED_ENTITY_RE.finditer(doc.text):
                offenders.append("%s: %s" % (served_path(doc.path), match.group(0)))
        self.assertEqual(
            [], sorted(offenders),
            "a character entity was escaped on its way into the page, so the "
            "reader sees its source text instead of the character: %s" % sorted(offenders),
        )

    def test_nothing_hidden_wears_a_class_that_un_hides_it(self):
        """`hidden` is a DEFAULT, and any author rule that sets display beats it.

        The browser's own rule is `[hidden] { display: none }` at UA
        precedence. The shared .btn sets `display: inline-flex`, which outranks
        it -- so `<button class="btn" hidden>` is not hidden at all. That is
        exactly how "Sign out" came to sit beside "Sign in" on a page reading
        "Not signed in": the script set the attribute correctly, and the
        attribute did nothing.

        Checked per element rather than by demanding a stylesheet rule
        everywhere, because a page whose hidden elements wear no
        display-setting class is already correct and should not be made to
        carry a rule it has no use for.
        """
        offenders = []
        for doc in self.documents:
            page = served_path(doc.path)
            # stylesheet() strips CSS comments. That matters here more than
            # anywhere: theme.py's comment EXPLAINING this bug names both
            # "[hidden]" and ".btn", and parsed as a rule it marks .btn settled
            # and switches this test off. It did exactly that until caught.
            css = stylesheet(doc.text)
            if HIDDEN_RULE_RE.search(css):
                continue  # the page settles it once, for every element
            rules = [(selector, body) for _at, selector, body in css_rules(css)]
            # A class the page neutralises itself -- `.results[hidden] { display:
            # none }` -- is handled, and must not be reported as if it were not.
            settled = {
                name
                for selector, body in rules
                if "[hidden]" in selector and DISPLAY_DECL_RE.search(body)
                for name in re.findall(r"\.([A-Za-z0-9_-]+)", selector)
            }
            clean = COMMENT_RE.sub(" ", doc.text)
            for tag in HIDDEN_ELEMENT_RE.finditer(clean):
                classes = CLASS_ATTR_RE.search(tag.group(0))
                for name in (classes.group(1).split() if classes else []):
                    if name in settled:
                        continue
                    for selector, body in rules:
                        # A class name ends at the token boundary: .btn must not
                        # match .btn-row, or the report names the wrong rule.
                        if "[hidden]" in selector:
                            continue
                        if not re.search(r"\.%s(?![\w-])" % re.escape(name), selector):
                            continue
                        if DISPLAY_DECL_RE.search(body):
                            offenders.append(
                                "%s: <%s ... hidden> wears .%s, and `%s` sets display"
                                % (page, tag.group(1), name, selector.strip()[:60])
                            )
        self.assertEqual(
            [], sorted(set(offenders)),
            "these elements are marked hidden but carry a class that sets "
            "display, which outranks the browser's [hidden] rule, so they stay "
            "on screen: %s" % sorted(set(offenders)),
        )


# The trading path's 129 pages are hand-written and have no generator, so the
# completion marks were added to them in place by scripts/add_progress_marks.py.
# What a generated path gets by construction, this path only has for as long as
# nobody edits a page and drops a hook -- so the hooks are checked here against
# the SAME course declaration the rest of this file uses.
DATA_LESSON_RE = re.compile(r'data-lesson="([^"]*)"')
DATA_COURSE_RE = re.compile(r'data-course="([^"]*)"\s+data-lessons="(\d+)"')
LESSON_ID_RE = re.compile(r"var id = \"([^\"]+)\";")


class TestTradingPathCanBeTicked(SiteFixture):
    """Every trading lesson is markable, and the marks add up to the course."""

    def by_url(self):
        return {served_path(doc.path): doc for doc in self.documents}

    def test_every_trading_lesson_carries_a_toggle_for_its_own_id(self):
        """A toggle keyed to the wrong lesson silently ticks a different page.

        The id is written into the page by a patcher that derives it from the
        course home's own links, so a mis-stamped page is exactly the failure
        that leaves no visible trace: the button works, the tick lands on
        another lesson, and /progress/ shows a lesson the reader never opened.
        """
        pages = self.by_url()
        wrong = []
        for _title, home, slugs in COURSES:
            for slug in slugs:
                url = lesson_url(home, slug)
                doc = pages.get(url)
                if doc is None:
                    wrong.append("%s is not published" % url)
                    continue
                if PROGRESS_TOGGLE_ID not in doc.ids:
                    wrong.append("%s has no completion toggle" % url)
                    continue
                found = LESSON_ID_RE.search(doc.text)
                expected = "%s/%s" % (home.strip("/"), slug)
                if found is None:
                    wrong.append("%s has a toggle but no id" % url)
                elif found.group(1) != expected:
                    wrong.append("%s ticks %r, not %r" % (url, found.group(1), expected))
        self.assertEqual([], sorted(wrong), "trading lesson toggles: %s" % sorted(wrong))

    def test_every_trading_course_home_hooks_exactly_its_own_lessons(self):
        pages = self.by_url()
        wrong = []
        for _title, home, slugs in COURSES:
            doc = pages[home]
            found = DATA_LESSON_RE.findall(doc.text)
            expected = ["%s/%s" % (home.strip("/"), slug) for slug in slugs]
            if found != expected:
                wrong.append(
                    "%s hooks %d card(s), expected %d; first difference %r vs %r"
                    % (home, len(found), len(expected),
                       (found or [None])[0], (expected or [None])[0])
                )
            if "courseProgress" not in doc.ids:
                wrong.append("%s has no completion count" % home)
        self.assertEqual([], sorted(wrong), "trading course homes: %s" % sorted(wrong))

    def test_the_trading_path_page_counts_each_course_correctly(self):
        """data-lessons is the denominator a reader sees; a stale one misleads."""
        doc = self.by_url()[PATH_PAGE]
        found = dict(
            (slug, int(total)) for slug, total in DATA_COURSE_RE.findall(doc.text)
        )
        expected = dict((home.strip("/"), len(slugs)) for _t, home, slugs in COURSES)
        self.assertEqual(
            expected, found,
            "the trading path page's per-course lesson counts disagree with the "
            "courses themselves, so a reader would see a total they can never reach",
        )


# Recommendations: what a reader thinks should CHANGE about a lesson, as
# opposed to the completion mark, which says they have finished it.
FEEDBACK_PANEL_ID = "lessonFeedback"
FEEDBACK_LESSON_RE = re.compile(r'<section class="lesson-feedback"[^>]*data-lesson-id="([^"]*)"', re.S)
NOSCRIPT_RE = re.compile(r"<noscript\b.*?</noscript>", re.S | re.I)


class TestEveryLessonTakesFeedback(SiteFixture):
    """The panel exists on every lesson, and is keyed to that lesson."""

    def lesson_pages(self):
        for doc in self.documents:
            if PROGRESS_TOGGLE_ID in doc.ids:
                yield served_path(doc.path), doc

    def test_every_lesson_has_a_panel_keyed_to_itself(self):
        """A panel keyed to the wrong lesson files notes against another page.

        Both families are checked in one sweep -- the 218 generated lessons and
        the 118 hand-patched trading ones -- because a reader cannot tell which
        family they are on and neither should behave differently.
        """
        wrong = []
        for url, doc in self.lesson_pages():
            if FEEDBACK_PANEL_ID not in doc.ids:
                wrong.append("%s has no feedback panel" % url)
                continue
            found = FEEDBACK_LESSON_RE.search(doc.text)
            expected = url.strip("/")
            if found is None:
                wrong.append("%s has a panel with no lesson id" % url)
            elif found.group(1) != expected:
                wrong.append("%s files notes against %r" % (url, found.group(1)))
        self.assertEqual([], sorted(wrong), "lesson feedback panels: %s" % sorted(wrong))

    def test_the_sweep_covers_both_lesson_families(self):
        """Guard the guard: this must not quietly become a check of one path."""
        urls = [url for url, _doc in self.lesson_pages()]
        trading = [u for u in urls if u.startswith("/technical-indicators/")]
        generated = [u for u in urls if u.startswith("/logic-and-proof/")]
        self.assertTrue(trading, "no trading lessons were swept")
        self.assertTrue(generated, "no generated lessons were swept")
        self.assertGreater(len(urls), 300, "only %d lesson(s) swept" % len(urls))

    def test_the_controls_are_styled_with_scripting_ON(self):
        """Rules that live only inside <noscript> style nothing for a reader.

        This is not hypothetical. The patcher that added these controls to the
        trading pages inserted its stylesheet before the LAST </style>, and
        every one of those pages ends with a <noscript><style> that hides the
        theme toggle -- so the completion button and the whole feedback panel
        rendered unstyled for everybody who had JavaScript on, which is
        everybody who can use them. Every other check passed: the markup was
        valid, the ids were right, and the behaviour worked.
        """
        unstyled = []
        for url, doc in self.lesson_pages():
            css = stylesheet(NOSCRIPT_RE.sub(" ", doc.text))
            for selector in (".progress-toggle", ".lesson-feedback", ".fb-item"):
                if selector not in css:
                    unstyled.append("%s: %s is styled only inside <noscript>" % (url, selector))
        self.assertEqual(
            [], sorted(unstyled)[:6],
            "these controls have no styling once <noscript> is discounted, so "
            "they render unstyled for every reader who can actually use them: %s"
            % sorted(unstyled)[:6],
        )


class TestAPathCountsItsOwnCourses(unittest.TestCase):
    """A Subject's tagline states how many courses and lessons it has.

    Those are the first sentences a reader meets, on the library page and on
    the Subject page, and nothing has ever checked them. They are written by
    hand once, when the Subject is scaffolded and before a single lesson
    exists, and they stay written that way -- the two Subjects being authored
    today advertise "nine courses and 109 lessons" and "ten courses and 94
    lessons" while holding a fraction of each. Wire a path one course early
    and the claim ships.

    This reads the counts out of the PATH itself and compares. It only covers
    paths in GENERATED_PATHS, which is the moment the claim becomes public --
    an unwired Subject is free to describe what it is going to be.

    Spelled numbers count: every one of these sentences opens with a word
    rather than a digit, and a digits-only check would have read none of them.
    """

    WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
             "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15}
    CLAIM = re.compile(r"\b(\d+|[A-Za-z]+)\s+(courses?|lessons?)\b")

    def value(self, token):
        return int(token) if token.isdigit() else self.WORDS.get(token.lower())

    def test_the_tagline_and_description_state_the_real_counts(self):
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        try:
            from build_paths import GENERATED_PATHS
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest("cannot import the build script: %s" % exc)

        wrong = []
        for path in GENERATED_PATHS:
            real = {"course": len(path["courses"]),
                    "lesson": sum(len(c["lessons"]) for c in path["courses"])}
            for field in ("tagline", "description"):
                for match in self.CLAIM.finditer(str(path.get(field, ""))):
                    claimed = self.value(match.group(1))
                    if claimed is None:
                        continue
                    kind = "course" if match.group(2).lower().startswith("course") else "lesson"
                    if claimed != real[kind]:
                        wrong.append("%s %s: says %r, has %d %ss"
                                     % (path["slug"], field, match.group(0),
                                        real[kind], kind))
        self.assertEqual([], wrong,
                         "a Subject advertises a count it does not have: %s" % wrong)


class TestNoEntityReachesTextContent(unittest.TestCase):
    """`textContent` does not decode entities, so one written there ships raw.

    A KPI tile on site/caching-and-hit-rates/write-policies read

        5/3 = 1.667&times;

    to every reader, and 43 assignments across eight kits did the same on 19
    published pages. The entity is CORRECT in an `innerHTML` string and in
    markup; it is only wrong on the far side of a `textContent` assignment, and
    those two live side by side in every kit, often on the same line. So this
    splits the line and looks only at the textContent half.

    This is the same class `scripts/mathpath/AGENTS.md` already warns about for
    `topbar()`, which shows that naming a trap is not the same as catching it.
    """

    ENTITY = re.compile(r"&[a-zA-Z][a-zA-Z0-9]*;")

    def test_no_kit_writes_an_entity_through_text_content(self):
        labs = REPO_ROOT / "scripts" / "mathpath" / "labs"
        self.assertTrue(labs.is_dir(), "the lab kits must be where this expects them")
        seen, leaks = 0, []
        for path in sorted(labs.glob("*.py")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if ".textContent" not in line or "=" not in line:
                    continue
                seen += 1
                start = line.index(".textContent")
                stop = line.index("innerHTML") if "innerHTML" in line else len(line)
                if stop <= start:
                    stop = len(line)
                for hit in self.ENTITY.finditer(line[start:stop]):
                    leaks.append("%s:%d writes %s through textContent"
                                 % (path.name, number, hit.group(0)))
        # A scan that matched nothing would pass for the wrong reason.
        self.assertGreater(seen, 200,
                           "found only %d textContent assignments to scan; the kits moved" % seen)
        self.assertEqual([], leaks, "these reach the reader as literal characters: %s" % leaks[:8])


class TestLabcheckSweepsTextareas(unittest.TestCase):
    """scripts/labcheck.js treats a <textarea> as the text box it is.

    The Code Complete kit takes code in <textarea>s filled by script
    (docs/code-complete/PLAN.md section D.0), and readkit already ships them.
    Until labcheck learned them they were never swept with the hostile
    strings, and a preset menu that rewrote only a textarea was not seen to be
    a preset menu, so it escaped the expectations gate. Each fixture below
    fails without the change it pins.
    """

    PAGE = (
        '<!doctype html><html><body>'
        '<select id="coPreset"><option value="a">a</option><option value="b">b</option></select>'
        '<textarea id="coInCode" rows="12"></textarea>'
        '<div class="kpi"><span>Lines</span><strong id="coLines">—</strong></div>'
        '<script>(function () {'
        ' var CODE = {a: "x = 1;", b: "x = 1;\\ny = 2;"};'
        ' var box = document.getElementById("coInCode"), menu = document.getElementById("coPreset");'
        ' function redraw() { %s'
        '   document.getElementById("coLines").textContent = String(box.value.split("\\n").length); }'
        ' menu.addEventListener("change", function () { box.value = CODE[menu.value]; redraw(); });'
        ' box.addEventListener("input", redraw);'
        ' box.value = CODE[menu.value]; window.redrawLab = redraw; redraw();'
        '})();</script></body></html>'
    )

    def run_labcheck(self, guard, selects):
        import shutil
        import subprocess
        import tempfile
        if not shutil.which("node"):
            raise unittest.SkipTest("node is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "site" / "fixture" / "index.html"
            page.parent.mkdir(parents=True)
            page.write_text(self.PAGE % guard, encoding="utf-8")
            manifest = Path(tmp) / "scripts" / "expectations.json"
            manifest.parent.mkdir()
            manifest.write_text(json.dumps({"pages": {"site/fixture/index.html":
                                                      {"kit": "fixture", "selects": selects}}}))
            result = subprocess.run(["node", str(REPO_ROOT / "scripts" / "labcheck.js"),
                                     "--expect", str(manifest)],
                                    capture_output=True, text=True, timeout=120)
        return result.returncode, result.stdout + result.stderr

    PINNED = {"coPreset": {"a": {"coLines": "1"}, "b": {"coLines": "2"}}}

    def test_a_well_behaved_textarea_passes(self):
        code, out = self.run_labcheck("", self.PINNED)
        self.assertEqual(0, code, out)

    def test_a_textarea_is_swept_with_the_hostile_strings(self):
        code, out = self.run_labcheck('if (box.value === "banana") throw new Error("unparsed");',
                                      self.PINNED)
        self.assertEqual(1, code, out)
        self.assertIn('coInCode = "banana": unparsed', out)

    def test_a_menu_that_rewrites_a_textarea_is_a_preset_menu(self):
        # declared under another select's name only: coPreset must be found by
        # what it does, and then it has no expectations
        code, out = self.run_labcheck("", {"coPreset2": {}})
        self.assertEqual(1, code, out)
        self.assertIn("#coPreset rewrites other controls when it changes", out)


class TestCodeCompleteContent(unittest.TestCase):
    """The Code Complete Subject's own content rules (docs/code-complete/PLAN.md
    sections D.4 and E.4 item 2).

    A snippet is one Python constant used by the lesson's `code` block AND by
    its lab preset, so the listing the reader reads and the listing the lab
    counts cannot drift. Nothing else would notice if they did: both render,
    the lab's figures are pinned against the PRESET, and the prose cites line
    numbers in the BLOCK.
    """

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        sys.path.insert(0, str(REPO_ROOT / "content"))
        try:
            import importlib
            import pkgutil
            import code_complete
            from mathpath import render
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest("cannot import the Code Complete package: %s" % exc)
        cls.render = render
        cls.path = code_complete.PATH
        # Each course's named exercise constants: module-level strings named
        # *_EXERCISE in any module of the course's package (E.4 item 2).
        cls.exercises = {}
        for info in pkgutil.iter_modules(code_complete.__path__):
            package = importlib.import_module("code_complete." + info.name)
            course = getattr(package, "COURSE", None)
            if course is None:
                continue
            found = {}
            modules = [package] + [importlib.import_module("code_complete.%s.%s" % (info.name, sub.name))
                                   for sub in pkgutil.iter_modules(package.__path__)]
            for module in modules:
                for name, value in vars(module).items():
                    if name.endswith("_EXERCISE") and isinstance(value, str):
                        found[name] = value
            cls.exercises[course["slug"]] = found

    @classmethod
    def snippet_errors(cls, path, exercises):
        """(errors, presets checked) for every cckit `code` lab of a PATH."""
        errors, checked = [], 0
        for course in path["courses"]:
            allowed_named = exercises.get(course["slug"], {})
            for lesson in course["lessons"]:
                key, cfg = lesson["lab"]
                if key != "cckit" or cfg.get("mode") != "code":
                    continue
                blocks = {"\n".join(cls.render.code_lines(payload))
                          for kind, payload in lesson["body"] if kind == "code"}
                for preset in cfg["presets"]:
                    checked += 1
                    code = preset.get("code", cfg.get("code"))
                    if code not in blocks and code not in allowed_named.values():
                        errors.append("%s/%s preset %r: its code is neither a `code` block on the "
                                      "lesson nor a named *_EXERCISE constant of the course"
                                      % (course["slug"], lesson["slug"], preset.get("id")))
        return errors, checked

    def test_code_complete_presets_use_the_lessons_snippets(self):
        errors, checked = self.snippet_errors(self.path, self.exercises)
        # 36 presets across 17 code labs when wired; an empty sweep must fail.
        self.assertGreater(checked, 30, "found only %d code-lab presets to check" % checked)
        self.assertEqual([], errors, "\n".join(errors))

    def test_the_snippet_check_is_not_inert(self):
        """Change one character of one preset's code and the check must name it."""
        import copy as _copy
        path = _copy.deepcopy(self.path)
        target = None
        for course in path["courses"]:
            for lesson in course["lessons"]:
                key, cfg = lesson["lab"]
                if key == "cckit" and cfg.get("mode") == "code" and target is None:
                    target = (course["slug"], lesson["slug"], cfg["presets"][0])
        self.assertIsNotNone(target)
        course_slug, lesson_slug, preset = target
        preset["code"] = preset.get("code", "") + " "
        errors, _ = self.snippet_errors(path, self.exercises)
        self.assertEqual(1, len(errors), errors)
        self.assertIn("%s/%s preset %r" % (course_slug, lesson_slug, preset.get("id")), errors[0])
        # ...and a named exercise constant of that course is accepted.
        exercises = {course_slug: {"FIXTURE_EXERCISE": preset["code"]}}
        self.assertEqual([], self.snippet_errors(path, exercises)[0])

    def test_cckit_refuses_source_beside_a_panel_intro(self):
        """A panel_intro replaces the intro cfg["source"] is appended to, so the
        pair would publish the panel without its "Figures:" sentence."""
        from mathpath.labs import cckit
        cfg = None
        for course in self.path["courses"]:
            for lesson in course["lessons"]:
                key, lab = lesson["lab"]
                if key == "cckit" and lab.get("mode") in ("defects", "profile", "project") and lab.get("panel_intro"):
                    cfg = dict(lab)
        self.assertIsNotNone(cfg, "no family-3 cckit lab with a panel_intro to test against")
        cckit.cckit_lab(dict(cfg))  # builds as published
        with self.assertRaisesRegex(ValueError, "both 'source' and 'panel_intro'"):
            cckit.cckit_lab(dict(cfg, source="Table 3-1, p. 29"))
        without = dict(cfg, source="Table 3-1, p. 29")
        del without["panel_intro"]
        self.assertIn("Figures: Table 3-1, p. 29.", cckit.cckit_lab(without).panel_intro)


class TestEnterprisePatternsContent(unittest.TestCase):
    """Code Complete's snippet rule, on the Enterprise Application Patterns
    Subject (docs/enterprise-patterns/PLAN.md section H.3): for every cckit lab
    of mode `code` on this path, each preset's code is a `code` block on the
    same lesson or a named *_EXERCISE constant of the course's package, so the
    listing the reader reads and the listing the lab counts cannot drift.
    """

    snippet_errors = TestCodeCompleteContent.__dict__["snippet_errors"]

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        sys.path.insert(0, str(REPO_ROOT / "content"))
        try:
            import importlib
            import pkgutil
            import enterprise_patterns
            from mathpath import render
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest("cannot import the Enterprise Application Patterns package: %s" % exc)
        cls.render = render
        cls.path = enterprise_patterns.PATH
        cls.exercises = {}
        for info in pkgutil.iter_modules(enterprise_patterns.__path__):
            package = importlib.import_module("enterprise_patterns." + info.name)
            course = getattr(package, "COURSE", None)
            if course is None:
                continue
            found = {}
            modules = [package] + [importlib.import_module("enterprise_patterns.%s.%s" % (info.name, sub.name))
                                   for sub in pkgutil.iter_modules(package.__path__)]
            for module in modules:
                for name, value in vars(module).items():
                    if name.endswith("_EXERCISE") and isinstance(value, str):
                        found[name] = value
            cls.exercises[course["slug"]] = found

    def test_enterprise_patterns_presets_use_the_lessons_snippets(self):
        errors, checked = self.snippet_errors(self.path, self.exercises)
        # 29 presets across 14 code labs when wired; an empty sweep must fail.
        self.assertGreater(checked, 25, "found only %d code-lab presets to check" % checked)
        self.assertEqual([], errors, "\n".join(errors))
