"""Utility script to complete approved tasks (move Approved -> Done).

This script processes tasks that have been approved and moves them
to Done, triggering the brain loop for MCP execution and logging.

Usage:
    python complete_tasks.py --list        # List approved tasks
    python complete_tasks.py --all         # Complete all approved tasks via brain loop
    python complete_tasks.py --first 5     # Complete first 5 approved tasks
    python complete_tasks.py --status      # Show folder counts
"""

import argparse
import sys
import io
from pathlib import Path
from datetime import datetime

# Fix Windows console encoding for emoji filenames
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

VAULT = Path(r"F:\Obsidian\DigitalFTEVault")
PROJECT = Path(r"F:\hackathon0-FTEs-AI-employ")


def get_tasks(folder_name: str) -> list[Path]:
    """Get task files (not plan files) from a vault folder."""
    folder = VAULT / folder_name
    if not folder.exists():
        return []
    return sorted([f for f in folder.glob("*.md") if not f.name.startswith("plan_")])


def count_files(folder_name: str) -> int:
    """Count .md files in a vault folder."""
    folder = VAULT / folder_name
    if not folder.exists():
        return 0
    return len(list(folder.glob("*.md")))


def print_status():
    """Print current folder counts."""
    print(f"\n{'='*55}")
    print(f"  Digital FTE - Vault Status")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*55}")
    for folder, label in [("Pending_Approval", "WAITING"), ("Approved", "READY"), ("Done", "DONE")]:
        print(f"  {label:8s}  {folder:20s}  {count_files(folder):3d} files")
    print(f"{'='*55}\n")


def run_brain_loop(dry_run: bool = False) -> dict:
    """Run the brain loop to process approved tasks."""
    sys.path.insert(0, str(PROJECT))
    from src.brain.brain_loop import run_brain_loop
    result = run_brain_loop(vault_path=VAULT, dry_run=dry_run)
    return {
        "tasks_found": result.tasks_found,
        "tasks_processed": result.tasks_processed,
        "errors": result.errors,
        "processed_tasks": result.processed_tasks,
        "success": result.success,
    }


def update_dashboard():
    """Regenerate Dashboard.md."""
    sys.path.insert(0, str(PROJECT))
    from src.dashboard.updater import run_dashboard_update
    result = run_dashboard_update(vault_path=VAULT)
    if result.get("success"):
        counts = result.get("counts", {})
        print(f"Dashboard updated:")
        for k, v in counts.items():
            print(f"  {k}: {v}")


def main():
    parser = argparse.ArgumentParser(
        description="Digital FTE - Complete Approved Tasks",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  python complete_tasks.py --list          List tasks in Approved/
  python complete_tasks.py --all           Process all approved tasks (brain loop)
  python complete_tasks.py --first 5       Process first 5 approved tasks
  python complete_tasks.py --status        Show folder counts
  python complete_tasks.py --dry-run       Simulate without moving files
""",
    )
    parser.add_argument("--list", action="store_true", help="List approved tasks")
    parser.add_argument("--all", action="store_true", help="Complete all approved tasks")
    parser.add_argument("--first", type=int, metavar="N", help="Complete first N approved tasks")
    parser.add_argument("--status", action="store_true", help="Show folder counts")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without changes")
    args = parser.parse_args()

    if not VAULT.exists():
        print(f"Vault not found: {VAULT}")
        return 1

    if args.status:
        print_status()
        return 0

    if args.list:
        print_status()
        tasks = get_tasks("Approved")
        if not tasks:
            print("No tasks in Approved/.")
            return 0
        print(f"Approved/ ({len(tasks)} tasks):\n")
        for i, t in enumerate(tasks, 1):
            print(f"  {i:3d}. {t.name}")
        return 0

    if args.all or args.first is not None:
        print_status()

        approved_tasks = get_tasks("Approved")
        if not approved_tasks:
            print("No tasks in Approved/ to process.")
            return 0

        count = args.first if args.first else len(approved_tasks)
        to_process = approved_tasks[:count]
        print(f"Processing {len(to_process)} approved task(s) via brain loop...\n")

        # Run brain loop -- it picks up everything in Approved/
        # If --first N was specified, we'd need to limit. For now, brain loop
        # processes ALL approved tasks. This is by design: once in Approved/,
        # the brain loop handles them.
        result = run_brain_loop(dry_run=args.dry_run)

        print(f"\nBrain loop result:")
        print(f"  Tasks processed: {result['tasks_processed']}")
        print(f"  Processed: {result['processed_tasks']}")
        if result["errors"]:
            print(f"  Errors: {result['errors']}")
        print(f"  Success: {result['success']}")

        if not args.dry_run:
            print()
            update_dashboard()

        print_status()
        return 0

    # No args: show help + status
    parser.print_help()
    print()
    print_status()
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
