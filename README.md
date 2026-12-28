# NetVault — Automated Network Config Backup, Drift Detection & 1-Click Rollback Engine

NetVault is a lightweight NetDevOps automation platform that backs up router running configurations over SSH, tracks line-by-line configuration drift in a self-hosted Git server (Gitea), sends optional Telegram alerts on unauthorized changes, and restores any previous known-good snapshot with a single command.

## Problem Solved
In enterprise, ISP, and campus networks, manual router configuration changes often cause unexpected outages. Without versioned backups and automated drift detection, engineers struggle to identify **what line changed**, **when it changed**, and **how to safely revert** to a working baseline. NetVault solves this using open-source Linux routing, Git version control, and Python SSH automation—running locally in Docker without expensive enterprise hardware.

## System Architecture

```mermaid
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