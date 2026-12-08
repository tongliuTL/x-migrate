"""List-add module for x-migrate.

Adds members from the active job's progress store to an X list
on the destination account.
"""

import asyncio
import random

from x_migrate import browser, progress as progress_store, session, ui
from x_migrate.progress import Status
from x_migrate.follow import human_delay
from rich.live import Live


async def add_to_list(page, username: str, list_name: str) -> bool:
    try:
        await page.goto(f"https://x.com/{username}", wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(random.uniform(1.5, 2.5))
        more_btn = page.locator('[data-testid="userActions"]')
        await more_btn.wait_for(timeout=8000)
        await more_btn.click()
        await asyncio.sleep(0.8)
        list_option = page.get_by_text("Add/remove", exact=False)
        await list_option.first.wait_for(timeout=5000)
        await list_option.first.click()
        await asyncio.sleep(1.2)
        list_item = page.get_by_text(list_name, exact=True)
        await list_item.wait_for(timeout=5000)
        row = list_item.locator("xpath=ancestor::div[@role='menuitem' or @role='option'][1]")
        checked = await row.get_attribute("aria-checked")
        if checked != "true":
            await list_item.click()
            await asyncio.sleep(0.8)
        else:
            print("(already in list)", end=" ", flush=True)
        await page.keyboard.press("Escape")
        return True
    except Exception as e:
        print(f"ERROR: {e}", end=" ", flush=True)
        try:
            await page.keyboard.press("Escape")
        except Exception:
            pass
        return False


async def run_list_add(list_name: str) -> None:
    """Main runner for the list-add workflow.

    Steps:
    1. Load config, get active_job
    2. Load progress from progress store
    3. Get pending list — if empty, print "All members already processed!" and return
    4. Launch browser (dest profile)
    5. Navigate to x.com/home, prompt for login + Enter
    6. Iterate pending members, call add_to_list() for each
    7. Update progress: success → status="added_to_list", failure → status="list_add_failed"
    8. Save progress after each user (for resume safety)
    9. Print summary at end, close browser
    """
    cfg, active_job = session.load_active_job()
    dest_profile = cfg.get("dest_profile", "")

    data = progress_store.load(active_job)
    pending = progress_store.pending(data)

    if not pending:
        print("All members already processed!")
        return

    pw, ctx = await browser.launch_context(dest_profile)
    page = await ctx.new_page()

    try:
        await page.goto("https://x.com/home")

        session.login_banner("adding to list")
        await asyncio.sleep(2)

        total = len(pending)

        print(f"\nAdding {total} members to '{list_name}'...")
        print("Do not interact with the browser while this runs.\n")

        progress = ui.make_progress()
        task_id = progress.add_task("Adding to list...", total=total)

        with Live(progress, console=ui.console, refresh_per_second=4):
            for i, username in enumerate(pending):
                progress.update(task_id, advance=1, description=f"@{username}")

                success = await add_to_list(page, username, list_name)

                status = Status.ADDED_TO_LIST if success else Status.LIST_ADD_FAILED
                data[username]["status"] = status
                ui.console.print(f"  @{username}: {ui.status_style(status)}")

                progress_store.save(active_job, data)

                if i < total - 1:
                    await asyncio.sleep(human_delay())

        ui.print_summary(data, "List Add Session")

    finally:
        await ctx.close()
        await pw.stop()
