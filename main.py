"""CLI entry point for Job Search AI (Phase 1)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from job_agent.db import connect, init_db, update_application
from job_agent.pipeline import run_session
from job_agent.tools.apply import export_tailored_cv


def main() -> None:
    parser = argparse.ArgumentParser(prog="job-search-ai")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run the full pipeline (import → score → tailor → DB)")
    run.add_argument(
        "--max-items",
        type=int,
        default=20,
        help="Maximum jobs to process from inbox this run (default: 20).",
    )
    run.add_argument("--preferences", type=Path, default=None, help="Path to preferences.json")
    run.add_argument("--jobs-inbox", type=Path, default=None, help="Path to jobs_inbox.json")
    run.add_argument("--cv", type=Path, default=None, help="Path to base CV text file")
    run.add_argument("--db", type=Path, default=None, help="Path to SQLite applications DB")
    run.add_argument(
        "--tone",
        default="formal",
        choices=("formal", "startup", "technical"),
        help="Tailoring tone (default: formal).",
    )
    run.add_argument(
        "--preview-chars",
        type=int,
        default=0,
        metavar="N",
        help="Truncate tailored CV preview to N characters (0 = full text).",
    )
    run.set_defaults(handler=_cmd_run)

    args = parser.parse_args()
    args.handler(args)


def _preview_text(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n\n[... preview truncated; full text is in the database ...]"


def _cmd_run(args: argparse.Namespace) -> None:
    try:
        result = run_session(
            preferences_path=args.preferences,
            jobs_inbox_path=args.jobs_inbox,
            cv_path=args.cv,
            db_path=args.db,
            max_items=args.max_items,
            tone=args.tone,
        )
    except (FileNotFoundError, ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        raise SystemExit(1) from e

    print(f"Session {result.session_id}")
    print(f"Inbox: {result.jobs_inbox_path}")
    print(f"Base CV: {result.cv_path}")
    print(f"Database: {result.db_path}")
    print()

    skipped = [o for o in result.outcomes if o.skipped]
    ok = [o for o in result.outcomes if not o.skipped]
    if skipped:
        print("Skipped / errors:")
        for o in skipped:
            sc = f" score={o.match_score}" if o.match_score is not None else ""
            print(f"  — {o.company} | {o.title}{sc}: {o.skip_reason}")
        print()

    if not ok:
        print("No drafts to review (all jobs skipped or inbox empty).")
        return

    conn = connect(result.db_path)
    init_db(conn)

    sent = 0
    kept_draft = 0

    for o in result.drafts_for_approval:
        assert o.db_id is not None and o.tailored_cv is not None
        print("=" * 72)
        print(f"Draft db_id={o.db_id} | {o.company} | {o.title}")
        if o.job_url:
            print(f"URL: {o.job_url}")
        print(f"Match score: {o.match_score}")
        if o.reasons:
            print("Reasons:", "; ".join(o.reasons))
        if o.missing_skills:
            print("Missing skills:", "; ".join(o.missing_skills))
        print("-" * 72)
        print(_preview_text(o.tailored_cv, args.preview_chars))
        print("-" * 72)

        try:
            answer = input(
                "Approve and mark as sent? (exports tailored CV under data/exports/) [y/N]: "
            ).strip().lower()
        except EOFError:
            answer = "n"

        if answer in ("y", "yes"):
            update_application(conn, o.db_id, status="sent")
            out_path = export_tailored_cv(
                session_id=result.session_id,
                app_id=o.db_id,
                company=o.company,
                title=o.title,
                tailored_cv=o.tailored_cv,
            )
            print(f"Marked sent. Exported: {out_path}")
            sent += 1
        else:
            print("Left as draft.")
            kept_draft += 1
        print()

    conn.close()

    print("Summary")
    print(f"  Session: {result.session_id}")
    print(f"  Approved (sent): {sent}")
    print(f"  Still draft: {kept_draft}")
    print(f"  Skipped earlier in pipeline: {len(skipped)}")


if __name__ == "__main__":
    main()
