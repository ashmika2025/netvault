import argparse
import difflib
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import paramiko
import requests
import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
INVENTORY_FILE = BASE_DIR / "engine" / "inventory.yml"
CONFIGS_DIR = BASE_DIR / "configs"
BACKUP_SCRIPT = BASE_DIR / "engine" / "backup.py"

load_dotenv(BASE_DIR / ".env")

ROUTER_USER = os.getenv("ROUTER_USER", "netadmin")
ROUTER_PASS = os.getenv("ROUTER_PASS", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()


def run_git(args):
    result = subprocess.run(
        ["git"] + args,
        cwd=CONFIGS_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(f"Git error ({' '.join(args)}): {result.stderr.strip()}")
    return result.stdout


def load_router(router_name):
    with open(INVENTORY_FILE, "r", encoding="utf-8") as f:
        routers = yaml.safe_load(f).get("routers", [])
    for r in routers:
        if r["name"] == router_name:
            return r
    valid = ", ".join(r["name"] for r in routers)
    raise ValueError(f"Router '{router_name}' not found in inventory.yml. Available: {valid}")


def list_commits(router_name):
    conf_file = f"{router_name}.conf"
    log_output = run_git(
        [
            "log",
            "--pretty=format:%h | %ad | %s",
            "--date=format:%Y-%m-%d %H:%M:%S",
            "--",
            conf_file,
        ]
    ).strip()

    if not log_output:
        print(f"[INFO] No backup commits found for {router_name}.")
        return

    print(f"\n=== Backup History for {router_name} ===")
    print("COMMIT  | TIMESTAMP           | MESSAGE")
    print("-" * 72)
    print(log_output)
    print()


def send_telegram_alert(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(
            url,
            json={"chat_id": TELEGRAM_CHAT_ID, "text": message[:3900]},
            timeout=10,
        )
    except Exception as exc:
        print(f"[WARN] Telegram alert failed: {exc}")


def push_and_apply_config(router, target_config):
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(
            hostname=router["host"],
            port=int(router["port"]),
            username=ROUTER_USER,
            password=ROUTER_PASS,
            timeout=10,
            look_for_keys=False,
            allow_agent=False,
        )

        # Upload target config safely with Unix LF line endings
        stdin, stdout, stderr = client.exec_command("cat > /tmp/netvault_restore.conf", timeout=15)
        stdin.write(target_config.replace("\r\n", "\n"))
        stdin.channel.shutdown_write()
        if stdout.channel.recv_exit_status() != 0:
            err = stderr.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Failed to upload config: {err}")

        # Apply config via vetted least-privilege restore script
        _, stdout, stderr = client.exec_command("sudo /usr/local/bin/netvault-restore", timeout=30)
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
        if exit_code != 0:
            raise RuntimeError(f"Restore failed on {router['name']}: {err or out}")
        return out
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description="NetVault 1-Click Router Config Rollback Engine")
    parser.add_argument("--router", required=True, help="Router name from inventory.yml (e.g. r1-core)")
    parser.add_argument("--list", action="store_true", help="List available backup commits for this router")
    parser.add_argument("--commit", help="Target Git commit hash to restore")
    parser.add_argument("--yes", action="store_true", help="Skip interactive confirmation prompt")
    args = parser.parse_args()

    try:
        router = load_router(args.router)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        sys.exit(1)

    if args.list:
        list_commits(args.router)
        return

    if not args.commit:
        print("[ERROR] --list හෝ --commit <HASH> දෙකෙන් එකක් ලබා දෙන්න.")
        sys.exit(1)

    conf_file = f"{args.router}.conf"
    try:
        target_config = run_git(["show", f"{args.commit}:{conf_file}"])
    except RuntimeError as exc:
        print(f"[ERROR] Commit '{args.commit}' හෝ '{conf_file}' හමු නොවීය.\n{exc}")
        sys.exit(1)

    current_file = CONFIGS_DIR / conf_file
    current_config = current_file.read_text(encoding="utf-8") if current_file.exists() else ""

    diff_lines = list(
        difflib.unified_diff(
            current_config.splitlines(),
            target_config.splitlines(),
            fromfile=f"current/{conf_file}",
            tofile=f"{args.commit}/{conf_file}",
            lineterm="",
        )
    )

    print(f"\n=== Planned Rollback: {args.router} -> {args.commit} ===")
    if diff_lines:
        print("\n".join(diff_lines))
    else:
        print("[INFO] Local snapshot already matches target commit (forcing router re-apply).")

    if not args.yes:
        confirm = input(f"\nApply rollback to {args.router} ({router['host']}:{router['port']})? [y/N]: ").strip().lower()
        if confirm != "y":
            print("[CANCELLED] Rollback aborted by user.")
            return

    print(f"\n[*] Pushing commit {args.commit} to {args.router}...")
    try:
        output = push_and_apply_config(router, target_config)
        print(f"[OK] Config restored and FRR reloaded on {args.router}.")
        if output:
            print(output)
    except Exception as exc:
        print(f"[FAIL] {exc}")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    send_telegram_alert(
        f"NetVault Rollback Completed ({timestamp})\n"
        f"Router: {args.router}\n"
        f"Restored Commit: {args.commit}"
    )

    print("\n[*] Running post-rollback verification backup to sync Gitea...")
    subprocess.run([sys.executable, str(BACKUP_SCRIPT)], cwd=BASE_DIR)


if __name__ == "__main__":
    main()