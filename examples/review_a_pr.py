"""
Example: run the code-review agent against a unified diff.

Usage:
    python examples/review_a_pr.py fixtures/example_diff.patch

Prints structured review comments grouped by severity. Honest, not padded.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running from the repo root without installing.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from code_review.agent import review_pr  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(f"usage: {sys.argv[0]} <path-to-diff>")
        return 2

    diff_path = Path(sys.argv[1])
    if not diff_path.exists():
        print(f"no such diff file: {diff_path}")
        return 1

    diff_text = diff_path.read_text(encoding="utf-8")

    result = review_pr(
        diff_text=diff_text,
        repo_root=ROOT / "fixtures" / "sample_repo",
        style_guide_path=ROOT / "fixtures" / "sample_repo" / "STYLE.md",
        summary="Add a chunked bulk-insert helper.",
    )

    _print_grouped("MUST FIX", result.must_fix())
    _print_grouped("SHOULD FIX", result.should_fix())
    _print_grouped("NITS", result.nits())

    if not result.comments:
        print("\n[no issues found — either the PR is clean, or the agent failed to parse JSON]")
        print("\nraw response:\n")
        print(result.raw_response[:2000])
    return 0


def _print_grouped(label: str, items: list) -> None:
    if not items:
        return
    print(f"\n=== {label} ({len(items)}) ===")
    for c in items:
        print(f"  [{c.category}] {c.file} L{c.lines}")
        print(f"      {c.comment}")


if __name__ == "__main__":
    raise SystemExit(main())
