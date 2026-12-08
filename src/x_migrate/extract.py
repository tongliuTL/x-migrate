"""Extract module for x-migrate.

Intercepts GraphQL responses from X to collect list members or following data.
"""

import asyncio
import json
import re

from x_migrate import browser, config as cfg, progress, session


# Usernames: 1-15 alphanumeric or underscore
_VALID_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")

# X GraphQL URLs look like https://x.com/i/api/graphql/<query-id>/<OperationName>?...
_GRAPHQL_OP_RE = re.compile(r"/graphql/[^/]+/([A-Za-z0-9_]+)")


def graphql_operation(url: str) -> str | None:
    """Return the GraphQL operation name in an X API URL, or None."""
    m = _GRAPHQL_OP_RE.search(url)
    return m.group(1) if m else None


def print_no_entries_help(keyword: str, operations: set[str]) -> None:
    """Explain an extraction that captured nothing new: show which GraphQL calls X made."""
    print(f"\nNo new entries captured. x-migrate listens for X's '{keyword}' GraphQL call.")
    if any(op.startswith(keyword) for op in operations):
        print(
            f"X did make the '{keyword}' call, but no entries could be read from it. "
            "It may have been rate-limited (try again later), or X changed the response format. "
            "If it keeps happening, please open an issue at https://github.com/tongliuTL/x-migrate/issues."
        )
        return
    if operations:
        print("GraphQL calls seen on this page:")
        for op in sorted(operations):
            print(f"  {op}")
        print(
            "If X renamed the call, one of these is the new name. Please open an issue at "
            "https://github.com/tongliuTL/x-migrate/issues with this list."
        )
    else:
        print("No GraphQL calls were seen. Check that the page loaded and you are logged in.")

def _validate_x_url(url: str) -> None:
    """Ensure URL is an https://x.com/ URL (not file://, javascript:, etc.)."""
    if not url.startswith("https://x.com/"):
        raise SystemExit("Error: --url must be an https://x.com/ URL.")

def _sanitize_handle(handle: str) -> str:
    """Validate and return a clean X handle (no @, alphanumeric + underscore)."""
    clean = handle.lstrip("@")
    if not _VALID_USERNAME_RE.match(clean):
        raise SystemExit(f"Error: invalid X handle '{handle}'.")
    return clean


def _build_user_record(screen_name: str, core: dict, user_result: dict) -> dict:
    return {
        "username": screen_name,
        "name": core.get("name", ""),
        "id": user_result.get("rest_id", ""),
        "status": "pending",
    }


def parse_members_from_response(data: dict) -> dict:
    """Parse list members. Returns {username: {status, name, id}}."""
    result = {}
    try:
        instructions = (
            data.get("data", {})
                .get("list", {})
                .get("members_timeline", {})
                .get("timeline", {})
                .get("instructions", [])
        )
    except (AttributeError, TypeError):
        return result
    if not isinstance(instructions, list):
        return result
    for instruction in instructions:
        if instruction.get("type") != "TimelineAddEntries":
            continue
        for entry in instruction.get("entries", []):
            try:
                item = entry.get("content", {}).get("itemContent", {})
                if item.get("itemType") != "TimelineUser":
                    continue
                user_result = item.get("user_results", {}).get("result", {})
                core = user_result.get("core", {})
                screen_name = core.get("screen_name")
                if screen_name:
                    result[screen_name] = _build_user_record(screen_name, core, user_result)
            except (KeyError, TypeError, AttributeError):
                pass  # Skip malformed entries without aborting the page
    return result


def parse_following_from_response(data: dict) -> dict:
    """Parse following list. Returns {username: {status, name, id}}."""
    result = {}
    try:
        instructions = (
            data.get("data", {})
                .get("user", {})
                .get("result", {})
                .get("timeline", {})
                .get("timeline", {})
                .get("instructions", [])
        )
    except (AttributeError, TypeError):
        return result
    if not isinstance(instructions, list):
        return result
    for instruction in instructions:
        if instruction.get("type") != "TimelineAddEntries":
            continue
        for entry in instruction.get("entries", []):
            try:
                user_result = (
                    entry.get("content", {})
                         .get("itemContent", {})
                         .get("user_results", {})
                         .get("result", {})
                )
                core = user_result.get("core", {})
                screen_name = core.get("screen_name")
                if screen_name:
                    result[screen_name] = _build_user_record(screen_name, core, user_result)
            except (KeyError, TypeError, AttributeError):
                pass  # Skip malformed entries without aborting the page
    return result


def is_session_expired(url: str) -> bool:
    """Return True if the URL indicates a session expiry / login redirect."""
    return "/login" in url or "/i/flow" in url


async def run_extract(source: str, url: str | None, account: str | None) -> None:
    """Run the extract workflow for a list or following page."""
    if source not in ("list", "following"):
        print(f"Invalid source '{source}'. Must be 'list' or 'following'.")
        raise SystemExit(1)

    if source == "list":
        if not url:
            print("--url is required when --source is 'list'.")
            raise SystemExit(1)
        _validate_x_url(url)
        source_arg = url
        # Ensure we navigate to the members tab, not the list timeline
        nav_url = url.rstrip("/")
        if not nav_url.endswith("/members"):
            nav_url = nav_url + "/members"
    else:
        if not account:
            print("--account is required when --source is 'following'.")
            raise SystemExit(1)
        handle = _sanitize_handle(account)
        source_arg = f"@{handle}"
        nav_url = f"https://x.com/{handle}/following"

    config = cfg.load()
    profile_path = config["source_profile"]

    job = progress.job_id(source_arg)
    captured: dict = progress.load(job)

    pw, ctx = await browser.launch_context(profile_path)
    try:
        await _scroll_and_capture(ctx, source, nav_url, captured)
    except BaseException:
        # Ctrl-C or a crash: keep what was captured so a re-run resumes, but
        # never let a save error hide the original one.
        try:
            _save_job(config, job, captured)
        except Exception as save_error:
            print(f"\nCould not save progress: {save_error}")
        raise
    else:
        _save_job(config, job, captured)
    finally:
        await ctx.close()
        await pw.stop()


def _save_job(config: dict, job: str, captured: dict) -> None:
    """Save captured entries and make this job the active one. Does nothing if empty."""
    if not captured:
        print("Nothing saved; the active job is unchanged.")
        return
    progress.save(job, captured)
    print(f"Progress saved (job: {job}, {len(captured)} entries)")
    config["active_job"] = job
    cfg.save(config)
    print(f"Active job set to: {job}")


async def _scroll_and_capture(ctx, source: str, nav_url: str, captured: dict) -> None:
    """Open nav_url, intercept member responses into captured, scroll until no new entries."""
    page = await ctx.new_page()

    # Route-based interception for reliable response body access
    keyword = "ListMembers" if source == "list" else "Following"
    parser = parse_members_from_response if source == "list" else parse_following_from_response

    async def intercept_route(route):
        try:
            response = await route.fetch()
            body = await response.body()
            await route.fulfill(response=response)
            if response.status != 200:
                return
            data = json.loads(body)
            new_entries = parser(data)
            before = len(captured)
            for username, entry in new_entries.items():
                if username not in captured:
                    captured[username] = entry
            added = len(captured) - before
            if added > 0:
                print(f"  [+{added} users, total: {len(captured)}]")
        except Exception as e:
            try:
                await route.continue_()
            except Exception:
                pass
            print(f"  [intercept error: {e}]")

    await page.route(f"**/graphql/**/{keyword}*", intercept_route)

    operations_seen: set[str] = set()

    def note_operation(request):
        op = graphql_operation(request.url)
        if op:
            operations_seen.add(op)

    found_before = len(captured)

    page.on("request", note_operation)

    await page.goto(nav_url)

    print("=" * 60)
    print("A browser window has opened.")
    print("1. Log into your X account if not already logged in.")
    print("2. Make sure you can see the target page.")
    print("3. Come back here and press Enter to start scrolling.")
    print("=" * 60)
    input("\n>>> Press Enter when ready: ")

    # Re-navigate in case login redirected elsewhere
    print(f"\nNavigating to {nav_url}...")
    await page.goto(nav_url, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    print("Scrolling to load all entries — please don't interact with the browser...")
    await session.scroll_until_stalled(page, lambda: len(captured), "entries")

    print(f"\nDone scrolling. Total entries found: {len(captured)}")

    # Judge this run by what it added: a re-run starts with the saved entries.
    if len(captured) == found_before:
        if is_session_expired(page.url):
            print("\nWARNING: Session may have expired. The page redirected to login.")
            print("Re-run after logging in again.")
        else:
            print_no_entries_help(keyword, operations_seen)
            if found_before:
                print(f"(The {found_before} entries saved earlier are kept.)")
