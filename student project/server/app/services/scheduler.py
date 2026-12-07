"""The once-a-night job. A plain asyncio loop: no extra service to install."""
import asyncio
import logging
from datetime import datetime, timedelta

from starlette.concurrency import run_in_threadpool

from .. import config
from ..database import SessionLocal
from . import college_sync

log = logging.getLogger("campus365.sync")


def seconds_until(hour: int, minute: int = 7, now: datetime | None = None) -> float:
    """Seconds until the next hour:minute on the server's clock (a few minutes past the hour, so it is not on the dot)."""
    now = now or datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def nightly_loop() -> None:
    await asyncio.sleep(45)                                          # let the app finish starting, then read each department's timetable once if it has none
    try:
        log.info("First read of department timetables: %s", await run_in_threadpool(college_sync.prime, SessionLocal))
    except Exception:
        log.exception("First read of department timetables failed")
    while True:
        await asyncio.sleep(seconds_until(config.COLLEGE_SYNC_HOUR))
        try:
            results = await run_in_threadpool(college_sync.nightly, SessionLocal)
            log.info("Nightly college sync: %s", results)
        except Exception:                                   # never let one bad night stop the loop
            log.exception("Nightly college sync failed")
        await asyncio.sleep(120)


async def backup_loop() -> None:
    """Every ten minutes: make tonight's backup when it is due (the owner chooses the hour and how many to keep)."""
    from ..routers.owner_system import run_auto_backup
    while True:
        await asyncio.sleep(600)
        try:
            def run():
                with SessionLocal() as db:
                    return run_auto_backup(db)
            await run_in_threadpool(run)
        except Exception:
            log.exception("The automatic backup failed")


async def reminder_loop() -> None:
    """Every minute, tell students about the gym session or meal that starts soon."""
    from . import fitness
    from ..routers import forms
    while True:
        await asyncio.sleep(60)
        for name, job in (("Gym reminders", fitness.remind_due), ("Form reminders", forms.remind_due)):
            try:
                def run(job=job):
                    with SessionLocal() as db:
                        return job(db)
                await run_in_threadpool(run)
            except Exception:
                log.exception("%s failed", name)
