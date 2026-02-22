"""Utility script to manage task approvals in Digital FTE.

Usage:
    python approve_tasks.py --list             # List pending tasks
    python approve_tasks.py --list --all       # List ALL folders
    python approve_tasks.py --approve 5        # Approve first 5 tasks
    python approve_tasks.py --all              # Approve all pending tasks
    python approve_tasks.py --reject 3         # Reject first 3 tasks (move to Done)
"""

import argparse
import shutil
import sys
import io
from pathlib import Path
from datetime import datetime

# Fix Windows console encoding for emoji filenames
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

VAULT = Path(r"F:\Obsidian\DigitalFTEVault")


def get_tasks(folder_name: str) -> list[Path]:
    """Get task files (not plan files) from a vault folder."""
    folder = VAULT / folder_name
    if not folder.exists():
        return []
    return sorted([f for f in folder.glob("*.md") if not f.name.startswith("plan_")])


def get_plans(folder_name: str) -> list[Path]:
    """Get plan files from a vault folder."""
    folder = VAULT / folder_name
    if not folder.exists():
        return []
    return sorted([f for f in folder.glob("plan_*.md")])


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

    folders = [
        ("Needs_Action", "NEW"),
        ("Pending_Approval", "WAITING"),
        ("Approved", "READY"),
        ("Done", "DONE"),
    ]

    for folder, label in folders:
        total = count_files(folder)
        tasks = len(get_tasks(folder))
        plans = len(get_plans(folder))
        if plans > 0:
            print(f"  {label:8s}  {folder:20s}  {total:3d} files ({tasks} tasks, {plans} plans)")
        else:
            print(f"  {label:8s}  {folder:20s}  {total:3d} files")

    print(f"{'='*55}\n")


def list_tasks(show_all: bool = False):
    """List tasks in Pending_Approval (or all folders)."""
    if show_all:
        for folder in ["Needs_Action", "Pending_Approval", "Approved", "Done"]:
            tasks = get_tasks(folder)
            if tasks:
                print(f"\n{folder}/ ({len(tasks)} tasks):")
                for i, t in enumerate(tasks, 1):
                    print(f"  {i:3d}. {t.name}")
            else:
                print(f"\n{folder}/ (empty)")
    else:
        tasks = get_tasks("Pending_Approval")
        if not tasks:
            print("No tasks in Pending_Approval.")
            return
        print(f"\nPending_Approval/ ({len(tasks)} tasks):\n")
        for i, t in enumerate(tasks, 1):
            print(f"  {i:3d}. {t.name}")


def move_tasks(source_folder: str, dest_folder: str, count: int = 0) -> int:
    """Move task files between folders. Returns number moved."""
    tasks = get_tasks(source_folder)

    if not tasks:
        print(f"No tasks in {source_folder}/.")
        return 0

    to_move = tasks[:count] if count > 0 else tasks
    dest_dir = VAULT / dest_folder
    dest_dir.mkdir(parents=True, exist_ok=True)

    moved = 0
    for t in to_move:
        try:
            dest = dest_dir / t.name
            if dest.exists():
                # Avoid overwrite -- add timestamp suffix
                stem = t.stem
                ts = datetime.now().strftime("%H%M%S")
                dest = dest_dir / f"{stem}_{ts}.md"

            shutil.move(str(t), str(dest))
            print(f"  OK  {t.name}  ->  {dest_folder}/")
            moved += 1
        except Exception as e:
            print(f"  FAIL  {t.name}  -  {e}")

    return moved


def update_dashboard():
    """Regenerate Dashboard.md with current counts."""
    try:
        # Add project root to path for imports
        sys.path.insert(0, str(Path(__file__).parent))
        from src.dashboard.updater import run_dashboard_update
        result = run_dashboard_update(vault_path=VAULT)
        if result.get("success"):
            counts = result.get("counts", {})
            print(f"Dashboard updated:")
            for k, v in counts.items():
                print(f"  {k}: {v}")
        else:
            print(f"Dashboard update failed: {result.get('error')}")
    except Exception as e:
        print(f"Dashboard update error: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Digital FTE - Task Approval Manager",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  python approve_tasks.py --list              List pending tasks
  python approve_tasks.py --list --all        List tasks in all folders
  python approve_tasks.py --approve 5         Approve first 5 tasks
  python approve_tasks.py --all               Approve ALL pending tasks
  python approve_tasks.py --reject 3          Reject first 3 pending tasks
  python approve_tasks.py --status            Show folder counts only
""",
    )
    parser.add_argument("--list", action="store_true", help="List tasks")
    parser.add_argument("--all", action="store_true", help="With --list: show all folders. Alone: approve all tasks")
    parser.add_argument("--approve", type=int, metavar="N", help="Approve first N pending tasks")
    parser.add_argument("--reject", type=int, metavar="N", help="Reject first N pending tasks (move to Done)")
    parser.add_argument("--status", action="store_true", help="Show folder counts")
    args = parser.parse_args()

    if not VAULT.exists():
        print(f"Vault not found: {VAULT}")
        return 1

    # --status: just show counts
    if args.status:
        print_status()
        return 0

    # --list: show tasks
    if args.list:
        print_status()
        list_tasks(show_all=args.all)
        return 0

    # --approve N: approve first N tasks
    if args.approve is not None:
        print_status()
        n = args.approve
        print(f"Approving first {n} tasks from Pending_Approval...\n")
        moved = move_tasks("Pending_Approval", "Approved", count=n)
        print(f"\n{moved} task(s) moved to Approved/")
        print()
        update_dashboard()
        print_status()
        return 0

    # --all (without --list): approve all
    if args.all:
        print_status()
        tasks = get_tasks("Pending_Approval")
        print(f"Approving all {len(tasks)} pending tasks...\n")
        moved = move_tasks("Pending_Approval", "Approved")
        print(f"\n{moved} task(s) moved to Approved/")
        print()
        update_dashboard()
        print_status()
        return 0

    # --reject N: reject first N tasks
    if args.reject is not None:
        print_status()
        n = args.reject
        print(f"Rejecting first {n} tasks from Pending_Approval...\n")
        moved = move_tasks("Pending_Approval", "Done", count=n)
        print(f"\n{moved} task(s) moved to Done/ (rejected)")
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
