import argparse
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler

from backend.rule_engine.rule_engine import run_all_rules

DEFAULT_INTERVAL_MINUTES = 10


def scheduled_rule_engine_job() -> None:
    print("\n========================================")
    print("SCHEDULED RULE ENGINE JOB STARTED")
    print(f"Start Time: {datetime.now()}")
    print("========================================")

    try:
        run_all_rules()

    except Exception as exc:
        print(f"Scheduled job error: {exc}")

    finally:
        print("\n========================================")
        print("SCHEDULED RULE ENGINE JOB FINISHED")
        print(f"Finish Time: {datetime.now()}")
        print("========================================")


def start_scheduler(interval_minutes: int) -> None:
    scheduler = BlockingScheduler()

    scheduler.add_job(
        scheduled_rule_engine_job,
        trigger="interval",
        minutes=interval_minutes,
        id="erpilot_rule_engine_job",
        name="ERPilot Rule Engine Job",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    print("\n========================================")
    print("ERPILOT SCHEDULER STARTED")
    print("========================================")
    print(
        f"Rule Engine will run every "
        f"{interval_minutes} minute(s)."
    )
    print("Press Ctrl + C to stop.")
    print("========================================\n")

    scheduled_rule_engine_job()

    try:
        scheduler.start()

    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown(wait=False)
        print("\nERPilot Scheduler stopped.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="ERPilot Rule Engine Scheduler"
    )

    parser.add_argument(
        "--once",
        action="store_true",
        help="Run the Rule Engine once and exit.",
    )

    parser.add_argument(
        "--minutes",
        type=int,
        default=DEFAULT_INTERVAL_MINUTES,
        help="Scheduler interval in minutes.",
    )

    args = parser.parse_args()

    if args.once:
        print("\nERPilot one-time execution started.")
        scheduled_rule_engine_job()
        print("\nERPilot one-time execution completed.")
        return

    if args.minutes <= 0:
        print("Interval must be greater than zero.")
        return

    start_scheduler(args.minutes)


if __name__ == "__main__":
    main()
