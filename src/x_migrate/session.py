"""Shared start-up steps for the browser commands (extract, follow, list-add, report)."""

import asyncio
from typing import Callable

from x_migrate import config

# Scrolls X's main timeline column. Used by extract and report --verify so both
# load more entries the same way.
SCROLL_JS = """
    () => {
        const col = document.querySelector('[data-testid="primaryColumn"]');
        if (col) col.scrollIntoView(false);
        window.scrollBy(0, 3000);
    }
"""

PROFILE_LINK = 'a[data-testid="AppTabBar_Profile_Link"]'


def load_active_job() -> tuple[dict, str]:
    """Load the config and return (config, active_job).

    Exits with a friendly message if no extraction has been run yet.
    """
    cfg = config.load()
    active_job = cfg.get("active_job", "")
    if not active_job:
        print("No extraction found. Run 'x-migrate extract' first.")
        raise SystemExit(1)
    return cfg, active_job


async def detect_handle(page, timeout: int = 5000) -> str | None:
    """Return the logged-in @handle from X's sidebar profile link, or None."""
    try:
        href = await page.locator(PROFILE_LINK).get_attribute("href", timeout=timeout)
    except Exception:
        return None
    if not href:
        return None
    handle = href.rstrip("/").rsplit("/", 1)[-1]
    return handle or None


async def scroll_down(page) -> None:
    """Scroll the timeline once to trigger loading of the next page of entries."""
    await page.evaluate(SCROLL_JS)


async def scroll_until_stalled(page, count: Callable[[], int], label: str, max_stall: int = 15) -> None:
    """Scroll until count() stops growing for max_stall cycles in a row.

    Each cycle scrolls twice and waits about 4 seconds, so X has time to load
    the next page. Used by extract and report --verify so both load lists the same way.
    """
    stall_count = 0
    last_count = count()
    while stall_count < max_stall:
        await scroll_down(page)
        await asyncio.sleep(0.5)
        await scroll_down(page)
        await asyncio.sleep(3.5)

        if count() == last_count:
            stall_count += 1
            if stall_count % 3 == 0:
                print(f"  (no new {label} for {stall_count} cycles, still waiting...)")
        else:
            stall_count = 0
            print(f"  Found {count()} {label} so far...")
        last_count = count()


def login_banner(action: str) -> None:
    """Print the 'log in, then press Enter' banner and wait for Enter."""
    print("=" * 60)
    print("A browser window has opened.")
    print("1. Log into your DESTINATION X account if not already.")
    print("   (Next time you run this, login will be saved.)")
    print(f"2. Come back here and press Enter to start {action}.")
    print("=" * 60)
    input("\n>>> Press Enter when ready: ")
