"""Shared start-up steps for the browser commands (extract, follow, list-add, report)."""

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
    return href.rstrip("/").rsplit("/", 1)[-1]


async def scroll_down(page) -> None:
    """Scroll the timeline once to trigger loading of the next page of entries."""
    await page.evaluate(SCROLL_JS)


def login_banner(action: str) -> None:
    """Print the 'log in, then press Enter' banner and wait for Enter."""
    print("=" * 60)
    print("A browser window has opened.")
    print("1. Log into your DESTINATION X account if not already.")
    print("   (Next time you run this, login will be saved.)")
    print(f"2. Come back here and press Enter to start {action}.")
    print("=" * 60)
    input("\n>>> Press Enter when ready: ")
