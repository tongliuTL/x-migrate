# Changelog

All notable changes to x-migrate are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/).

---

## [0.3.0] — 2026-12-07

### Added
- `xm extract` now explains a run that captures nothing new (including a re-run of a saved job). If X made the expected call but nothing could be read from it, it says so (rate limit or a changed response); otherwise it lists the GraphQL calls X made on the page, so a renamed endpoint is easy to spot and report.
- Python 3.14 support. CI now runs on Python 3.11, 3.12, 3.13 and 3.14.

### Changed
- Dependencies upgraded and `requirements.lock` regenerated (Playwright 1.65, Typer 0.29, Rich 15, pytest 9.2, pytest-asyncio 1.5). Minimum versions raised: `playwright>=1.55`, `typer>=0.12`, `pytest-asyncio>=0.24`.
- CI and release workflows: `actions/checkout@v7`, `actions/setup-python@v7`, `softprops/action-gh-release@v3`; both install from `requirements.lock`, and the release builds with `python -m build`.
- Shared start-up steps (loading the active job, the login banner, detecting the logged-in handle, scrolling) moved into `session.py`. `follow`, `list-add`, `report` and `extract` use them instead of four copies.
- Member statuses are named constants (`progress.Status`) instead of string literals spread across modules. Stored values are unchanged, so existing progress files still load.
- `xm report --verify` and `xm extract` share one scroll-until-no-new-entries loop (`session.scroll_until_stalled`). Report used a single mouse-wheel scroll per cycle and gave up after 8 empty cycles; it now waits 15, like extract.

### Fixed
- `xm extract` always closes the browser and saves what it captured, even if it crashes or is interrupted with Ctrl-C, and makes that job the active one. A failing save during that cleanup no longer stops the browser from closing or hides the original error. Before, an error mid-scroll lost the captured entries and left Chrome open.
- `xm extract` no longer switches the active job to an empty extraction, which made `xm follow` report "All members already processed!".
- `xm follow --backoff` with an unreadable value (for example `--backoff soon`) now fails with a usage error before a browser opens, instead of a Python traceback.
- `xm report` shows `list_add_failed` entries, so its counts add up to the total.
- An empty profile link (`href="/"`) no longer counts as a detected handle, so `xm follow` asks for the handle (or exits under `--auto`) instead of running as `@`.

### Test Coverage
- 87 tests (up from 71), with no warnings. Two CLI tests now check the `--limit` value they describe and no longer leave an un-awaited coroutine behind.

---

## [0.2.0] — 2026-05-03

### Added
- `xm follow --auto` — skips the interactive login/confirmation prompts entirely. Requires a saved browser session (run once without `--auto` to log in first). Exits with a clear error if no session is found.
- `xm follow --backoff DURATION` — after a rate-limit hit, sleep for the specified duration then resume in the same process. Supported formats: `2h`, `90m`, `3600s`. Combine with `--auto` for fully unattended overnight migration runs.
- Jitter is applied to backoff sleeps (±25% of the requested duration, clamped to ±300 s) to avoid clustering when multiple accounts run on the same schedule.

### Fixed
- `--limit` now acts as a hard cap for the entire invocation across all backoff retry sessions. Previously each retry session selected up to `--limit` new follows, so a run with `--limit 20` could follow far more than 20 accounts if rate-limited mid-run.
- Backoff jitter is now scaled relative to the requested duration (`min(300, duration // 4)` seconds). The previous fixed ±300 s jitter could reduce short values (e.g. `--backoff 45s`) to zero or negative, causing an immediate retry.

### Test Coverage
- 71 tests (up from 53), covering `parse_backoff`, auto mode (prompt-skipping, handle detection, unauthenticated exit), and the backoff retry loop (single rate limit, no rate limit, multiple consecutive rate limits).

---

## [0.1.3] — 2026-03-25

### Changed
- Extracted `_build_user_record()` helper in `extract.py` — both `parse_members_from_response` and `parse_following_from_response` now share a single source of truth for user record construction.
- Removed dead `added_count`/`failed_count` counters in `list_add.py` — they were incremented but never read; `ui.print_summary` handles all reporting.
- Single-pass partition in `report_cmd.py` — `following`/`not_following` split now computes `u.lower()` once per username instead of twice.
- Added `.coverage` and `htmlcov/` to `.gitignore`.
- Removed self-evident comments throughout `extract.py`, `follow.py`, and `list_add.py`.

---

## [0.1.2] — 2026-03-21

### Fixed
- `xm extract` no longer silently drops a full page of results when a single malformed entry is encountered. Previously the try/except wrapped the entire entries loop, so one bad entry aborted all remaining users from that page. Each entry is now handled independently — a malformed entry is skipped, and the rest are still captured.

### Changed
- Removed a redundant session-limit counter in `xm follow` — the `pending[:limit]` slice already enforces the cap, so the secondary check could never trigger.
- Moved `Counter` import to module level in `ui.py` (was deferred inside a function body for no reason).
- Removed several narrating comments that described exactly what the adjacent code already made obvious.

### Test Coverage
- 53 tests, 59% overall coverage (unchanged — all existing tests continue to pass)

---

## [0.1.1] — 2026-03-21

### Fixed
- `xm extract --source list` now navigates to the `/members` tab instead of the list timeline (posts). URLs without `/members` suffix are auto-corrected.
- Extract scrolling: replaced `mouse.wheel` with JS-based scrolling targeting X's primary column container, fixing infinite-scroll loading for large lists.
- Extract response interception: switched from `page.on("response")` to route-based interception (`page.route`) to eliminate `Protocol error (Network.getResponseBody)` errors caused by Chromium discarding response bodies.

### Changed
- `xm report` now reads the local progress file by default (no browser needed). Use `xm report --verify` for the previous behavior of scraping the live following list.

### Test Coverage
- 53 tests (up from 50), 59% overall code coverage

| Module | Stmts | Cover |
|--------|-------|-------|
| config.py | 21 | 100% |
| ui.py | 21 | 100% |
| browser.py | 18 | 89% |
| progress.py | 50 | 86% |
| extract.py | 142 | 75% |
| cli.py | 46 | 52% |
| follow.py | 147 | 50% |
| report_cmd.py | 103 | 40% |
| list_add.py | 82 | 32% |
| **Total** | **630** | **59%** |

---

## [0.1.0] — 2026-03-18

### Added
- `xm` short alias — `xm` works everywhere `x-migrate` does (e.g. `xm follow`, `xm extract`)
- `xm setup` — interactive wizard to create `~/.x-migrate/config.toml`
- `xm extract` — intercepts X GraphQL responses to collect members from a list or following page
- `xm follow` — follows extracted members from destination account with `--limit` and `--dry-run`
- `xm list-add` — adds extracted members to a named X list
- `xm report` — scrapes destination following and compares against extracted members
- Rich TUI: live progress bar, colored status output, summary table
- Unified progress store at `~/.x-migrate/progress/{job-id}.json`
- `active_job` tracking in config — `extract` sets it, other commands read it
- Human-like random delays and rate-limit detection/stop
- 50 tests covering all core logic (no browser required)
