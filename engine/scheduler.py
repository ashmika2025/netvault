import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BACKUP_SCRIPT = BASE_DIR / "engine" / "backup.py"


def main():
    parser = argparse.ArgumentParser(description="NetVault Automated Periodic Backup & Drift Monitor")
    parser.add_argument(
        "--interval",
        type=int,
        default=300,
        help="Check interval in seconds (default: 300 = 5 minutes)",
    )
    args = parser.parse_args()

    print(f"=== NetVault Scheduler Started (Interval: {args.interval}s) ===")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"[{now}] Running scheduled backup & drift check...")
            subprocess.run([sys.executable, str(BACKUP_SCRIPT)], cwd=BASE_DIR)
            print(f"Next check in {args.interval} seconds...\n")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n[STOPPED] NetVault Scheduler stopped cleanly by user.")


if __name__ == "__main__":
    main()