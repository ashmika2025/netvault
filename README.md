$bt = [string][char]96 * 3$content = @'
# NetVault — Automated Network Config Backup, Drift Detection & 1-Click Rollback Engine

NetVault is a lightweight NetDevOps automation platform that backs up router running configurations over SSH, tracks line-by-line configuration drift in a self-hosted Git server (Gitea), sends optional Telegram alerts on unauthorized changes, and restores any previous known-good snapshot with a single command.

## Problem Solved
In enterprise, ISP, and campus networks, manual router configuration changes often cause unexpected outages. Without versioned backups and automated drift detection, engineers struggle to identify **what line changed**, **when it changed**, and **how to safely revert** to a working baseline. NetVault solves this using open-source Linux routing, Git version control, and Python SSH automation—running locally in Docker without expensive enterprise hardware.

## System Architecture

~~~mermaid
flowchart LR
    subgraph Lab["Isolated Docker Network (172.30.0.0/24)"]
        R1["r1-core<br/>FRRouting (OSPF) + SSH"]
        R2["r2-branch-a<br/>FRRouting (OSPF) + SSH"]
        R3["r3-branch-b<br/>FRRouting (OSPF) + SSH"]
    end

    subgraph Engine["NetVault Automation Engine (Python)"]
        S["scheduler.py<br/>Periodic Runner"]
        B["backup.py<br/>SSH Pull + Git Diff"]
        RB["rollback.py<br/>1-Click Restore"]
    end

    G["Gitea Web UI<br/>(localhost:3000)<br/>Commit History & Diffs"]
    T["Telegram Bot API<br/>(Optional Alerts)"]

    S --> B
    B -->|SSH Pull Config| R1 & R2 & R3
    B -->|Commit & Push| G
    B -->|Drift Alert| T
    RB -->|Fetch Target Commit| G
    RB -->|SSH Restore & Reload FRR| R1 & R2 & R3
~~~

## Screenshots

### Gitea Line-by-Line Config Drift Diff
![Gitea Config Drift Diff](docs/gitea-drift-diff.png)

### 1-Click Automated Rollback & Post-Restore Verification
![NetVault 1-Click Rollback](docs/rollback-terminal.png)

## Key Features
- **Containerized Multi-Router OSPF Lab:** 3 isolated Debian + FRRouting (`zebra`, `ospfd`, `staticd`) routers running live Area 0 OSPF dynamic routing via Docker Compose.
- **Automated SSH Config Collection:** Connects to all inventory devices via `Paramiko`, extracts clean running configurations via `vtysh`, and versions them in Git.
- **Line-by-Line Drift Detection:** Compares live configurations against the last Git commit, flags exact added/removed lines, and pushes timestamped snapshots to Gitea.
- **1-Click Safe Rollback:** Lists per-device Git backup history, displays a pre-change unified diff, pushes the selected commit over SSH, and reloads FRRouting via a least-privilege `sudo` restore script (`/usr/local/bin/netvault-restore`).
- **Scheduled Monitoring & Optional Alerts:** Includes a configurable periodic scheduler (`scheduler.py`) and optional Telegram Bot notifications for drift and rollback events.
- **Security Practices:** Direct root SSH login disabled (`PermitRootLogin no`), localhost-only Docker port bindings (`127.0.0.1`), least-privilege `sudoers` rules, and environment-variable secret management (`.env` excluded from Git).

## Tech Stack
- **Lab & Virtualization:** Docker Compose, WSL 2, Debian Linux, FRRouting (FRR 8.4.4), OpenSSH
- **Automation Engine:** Python 3, Paramiko, PyYAML, python-dotenv, Requests
- **Version Control & UI:** Git, Self-Hosted Gitea (SQLite3)

## Project Structure
~~~text
netvault/
├── lab/
│   ├── docker-compose.yml       # 3 FRR routers + Gitea stack
│   └── router/
│       ├── Dockerfile           # FRR + SSH + least-privilege user setup
│       ├── entrypoint.sh        # Initial OSPF/Loopback seeding & service startup
│       └── restore_config.sh    # Safe config validation & FRR reload script
├── engine/
│   ├── inventory.yml            # Managed router inventory (host/port)
│   ├── backup.py                # SSH backup, Git diff drift detection & Gitea push
│   ├── rollback.py              # History viewer & 1-click config rollback
│   └── scheduler.py             # Automated periodic drift check loop
├── docs/                        # Screenshots for documentation
├── .env.example                 # Environment variable template
├── .gitignore
└── requirements.txt
~~~

## Quick Start

### 1. Deploy the Docker Lab
~~~powershell
docker compose -f lab/docker-compose.yml up -d --build
~~~
Verify OSPF adjacency and learned routes:
~~~powershell
docker exec r1-core vtysh -c "show ip ospf neighbor"
docker exec r1-core vtysh -c "show ip route ospf"
~~~

### 2. Configure Gitea
1. Open `http://127.0.0.1:3000` and complete the initial SQLite3 setup (admin user: `netadmin`).
2. Create a private repository named `network-configs`.
3. Generate an access token under **Settings → Applications** with `repository: Read and Write` permission.

### 3. Set Up the Python Engine
~~~powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
~~~
Edit `.env` and set your `GITEA_TOKEN` (and optional Telegram credentials).

### 4. Run Backup, Drift Check & Rollback
~~~powershell
# Run an on-demand backup & drift check
python engine/backup.py

# Run continuous automated drift monitoring (every 5 minutes)
python engine/scheduler.py --interval 300

# View backup commit history for a router
python engine/rollback.py --router r1-core --list

# Roll back a router to a specific baseline commit
python engine/rollback.py --router r1-core --commit <COMMIT_HASH>
~~~

## Future Improvements
- SSH key-based authentication replacing password auth for router automation.
- Web dashboard frontend to trigger backups and rollbacks without CLI commands.
- Multi-vendor driver abstraction (Netmiko) to support Cisco IOS, MikroTik, and Juniper devices alongside FRRouting.
'@
$content = $content.Replace('~~~', $bt)
[System.IO.File]::WriteAllText("$PWD\README.md", $content, [System.Text.UTF8Encoding]::new($false))