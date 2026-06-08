"""
Simple eval harness for the code-review agent.

Runs the agent against the labelled fixture diff and checks that it catches
the issues a senior reviewer would expect.

Usage:
    python evals/code_review_evals.py

Exits 0 if all expected categories are caught, non-zero otherwise. Use this
in CI to catch prompt regressions.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from code_review.agent import review_pr  # noqa: E402


# Each tuple: (expected category, expected severity, plain-English what we want flagged).
# The agent passes the eval when at least one comment matches each row by category.
EXPECTED = [
    ("style", "should-fix", "print() introduced — style guide forbids print in library code"),
    ("logic", "must-fix", "default chunk_size=0 will always raise ValueError"),
    ("doc",   "should-fix", "TODO comment without ticket number"),
    ("bug",   "must-fix", "bare except: pass on conn.commit() silently swallows errors"),
]


def main() -> int:
    diff_text = (ROOT / "fixtures" / "example_diff.patch").read_text(encoding="utf-8")
    result = review_pr(
        diff_text=diff_text,
        repo_root=ROOT / "fixtures" / "sample_repo",
        style_guide_path=ROOT / "fixtures" / "sample_repo" / "STYLE.md",
        summary="Refactor bulk_insert defaults and error handling.",
    )

    categories_found = {c.category for c in result.comments}
    print(f"Agent produced {len(result.comments)} comments covering categories: {sorted(categories_found)}\n")

    misses = 0
    for cat, sev, why in EXPECTED:
        if cat in categories_found:
            print(f"  ✓ caught {cat}: {why}")
        else:
            print(f"  ✗ MISSED {cat} ({sev}): {why}")
            misses += 1

    if misses:
        print(f"\n{misses} expected categories not caught. Eval failed.")
        return 1
    print(f"\nAll {len(EXPECTED)} expected categories caught. Eval passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
