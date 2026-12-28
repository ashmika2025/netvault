import os
import sys
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, quote

import paramiko
import requests
import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
INVENTORY_FILE = BASE_DIR / "engine" / "inventory.yml"
CONFIGS_DIR = BASE_DIR / "configs"

load_dotenv(BASE_DIR / ".env")

ROUTER_USER = os.getenv("ROUTER_USER", "netadmin")
ROUTER_PASS = os.getenv("ROUTER_PASS", "")
GITEA_URL = os.getenv("GITEA_URL", "http://127.0.0.1:3000").rstrip("/")
GITEA_USERNAME = os.getenv("GITEA_USERNAME", "netadmin")
GITEA_TOKEN = os.getenv("GITEA_TOKEN", "")
GITEA_REPO = os.getenv("GITEA_REPO", "network-configs")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()


def run_git(args, check=True):
    result = subprocess.run(
        ["git"] + args,
        cwd=CONFIGS_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and result.returncode != 0:
        safe_err = result.stderr.replace(GITEA_TOKEN, "***") if GITEA_TOKEN else result.stderr
        raise RuntimeError(f"Git error ({' '.join(args)}): {safe_err.strip()}")
    return result


def init_git_repo():
    CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
    if not (CONFIGS_DIR / ".git").exists():
        run_git(["init", "-b", "main"])
        run_git(["config", "user.name", "NetVault Bot"])
        run_git(["config", "user.email", "netvault@local"])

    parsed = urlparse(GITEA_URL)
    scheme = parsed.scheme or "http"
    netloc = parsed.netloc
    user_enc = quote(GITEA_USERNAME, safe="")
    token_enc = quote(GITEA_TOKEN, safe="")
    remote_url = f"{scheme}://{user_enc}:{token_enc}@{netloc}/{GITEA_USERNAME}/{GITEA_REPO}.git"

    remotes = run_git(["remote"]).stdout.split()
    if "origin" in remotes:
        run_git(["remote", "set-url", "origin", remote_url])
    else:
        run_git(["remote", "add", "origin", remote_url])


def clean_config(raw_output):
    lines = raw_output.replace("\r\n", "\n").splitlines()
    cleaned = []
    started = False
    for line in lines:
        if not started:
            if line.startswith("frr ") or line.startswith("hostname "):
                started = True
            else:
                continue
        cleaned.append(line)
    return ("\n".join(cleaned) if cleaned else "\n".join(lines)).strip() + "\n"


def fetch_running_config(router):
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
        _, stdout, stderr = client.exec_command(
            "sudo /usr/bin/vtysh -c 'show running-config'", timeout=15
        )
        exit_code = stdout.channel.recv_exit_status()
        output = stdout.read().decode("utf-8", errors="replace")
        err = stderr.read().decode("utf-8", errors="replace").strip()
        if exit_code != 0:
            raise RuntimeError(f"vtysh failed on {router['name']}: {err}")
        return clean_config(output)
    finally:
        client.close()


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


def main():
    if not GITEA_TOKEN or GITEA_TOKEN == "YOUR_GITEA_TOKEN_HERE":
        print("[ERROR] .env file එකේ GITEA_TOKEN නිවැරදිව set කරලා නැහැ.")
        sys.exit(1)

    with open(INVENTORY_FILE, "r", encoding="utf-8") as f:
        routers = yaml.safe_load(f).get("routers", [])

    if not routers:
        print("[ERROR] engine/inventory.yml එකේ routers list එක හිස්.")
        sys.exit(1)

    init_git_repo()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n=== NetVault Backup Run ({timestamp}) ===")

    failed = []
    for router in routers:
        name = router["name"]
        try:
            cfg = fetch_running_config(router)
            out_file = CONFIGS_DIR / f"{name}.conf"
            out_file.write_text(cfg, encoding="utf-8", newline="\n")
            print(f"  [OK] Pulled config from {name} ({router['host']}:{router['port']})")
        except Exception as exc:
            print(f"  [FAIL] {name}: {exc}")
            failed.append(name)

    has_commits = run_git(["rev-parse", "--verify", "HEAD"], check=False).returncode == 0
    status_lines = [line for line in run_git(["status", "--porcelain"]).stdout.splitlines() if line.strip()]

    if not status_lines:
        print("\n[OK] No config drift detected. All routers match the last snapshot.")
        return

    changed_files = [line[3:].strip() for line in status_lines]
    diff_text = run_git(["diff"]).stdout.strip() if has_commits else ""

    run_git(["add", "."])
    if not has_commits:
        commit_msg = f"Initial baseline backup ({len(changed_files)} routers) - {timestamp}"
    else:
        commit_msg = f"Config drift detected in {', '.join(changed_files)} - {timestamp}"

    run_git(["commit", "-m", commit_msg])
    run_git(["push", "-u", "origin", "main"])

    if not has_commits:
        print(f"\n[BASELINE SAVED] Pushed initial configs to Gitea: {', '.join(changed_files)}")
    else:
        print(f"\n[DRIFT ALERT] Changes detected in: {', '.join(changed_files)}")
        print("--- Line-by-Line Diff ---")
        print(diff_text)
        print("-------------------------")
        print("[OK] Snapshot committed and pushed to Gitea.")
        alert_body = (
            f"NetVault Config Drift Detected ({timestamp})\n"
            f"Changed: {', '.join(changed_files)}\n\n"
            f"{diff_text[:3000]}"
        )
        send_telegram_alert(alert_body)

    if failed:
        print(f"\n[WARN] Failed to reach routers: {', '.join(failed)}")


if __name__ == "__main__":
    main()