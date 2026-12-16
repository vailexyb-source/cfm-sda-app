"""The scheduler service and one-off runs.

    python -m app.jobs                    # run the scheduler (cfm-scheduler.service)
    python -m app.jobs list               # the jobs and their times
    python -m app.jobs run asset-expiry   # run one job now, e.g. after setting up email

A one-off run does not count as the day's run: the scheduler still runs the job at its
time, and the asset alerts never repeat an announcement anyway.
"""

import argparse
import asyncio
import sys

from app.core.clock import church_today
from app.jobs import scheduler


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.jobs")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("list", help="show the jobs")
    once = sub.add_parser("run", help="run one job now")
    once.add_argument("job", choices=[j.name for j in scheduler.JOBS])
    args = parser.parse_args()

    if args.command == "list":
        for job in scheduler.JOBS:
            print(f"{job.at:%H:%M}  {job.name}")
        return 0
    if args.command == "run":
        print(asyncio.run(scheduler.execute(scheduler.by_name(args.job), church_today())))
        return 0
    try:
        asyncio.run(scheduler.forever())
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
