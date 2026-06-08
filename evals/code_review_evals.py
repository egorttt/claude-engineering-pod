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


# Each entry describes one issue we expect the agent to surface. Matching is
# liberal on purpose:
#   - `categories` is a SET of acceptable category labels. The agent's taxonomy
#     shifts slightly between runs (e.g. a TODO without a ticket could be
#     'style' or 'doc' depending on which rule the agent cites). Both should
#     count.
#   - `keyword_any` is a list of substrings; at least one must appear in the
#     comment text. This prevents accidental passes where the agent happens
#     to flag something in the right category for an unrelated reason.
EXPECTED = [
    {
        "name": "print() in library code",
        "categories": {"style"},
        "keyword_any": ["print(", "print "],
    },
    {
        "name": "default chunk_size=0 breaks the function",
        "categories": {"logic", "bug"},
        "keyword_any": ["chunk_size", "default"],
    },
    {
        "name": "TODO comment without ticket number",
        "categories": {"doc", "style"},
        "keyword_any": ["todo", "ticket"],
    },
    {
        "name": "bare except swallows commit failures",
        "categories": {"bug"},
        "keyword_any": ["except", "commit", "swallow"],
    },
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
    print(f"Agent produced {len(result.comments)} comments covering categories: "
          f"{sorted(categories_found)}\n")

    misses = 0
    for exp in EXPECTED:
        if _matches(result.comments, exp):
            print(f"  ✓ caught: {exp['name']}")
        else:
            allowed = sorted(exp["categories"])
            print(f"  ✗ MISSED: {exp['name']} (expected category in {allowed})")
            misses += 1

    if misses:
        print(f"\n{misses} expected issues not caught. Eval failed.")
        return 1
    print(f"\nAll {len(EXPECTED)} expected issues caught. Eval passed.")
    return 0


def _matches(comments, expectation) -> bool:
    """An expectation matches if at least one comment hits BOTH:
       (a) its category is in the allowed set, AND
       (b) its text contains one of the keywords (case-insensitive).
    """
    allowed = expectation["categories"]
    needles = [k.lower() for k in expectation["keyword_any"]]
    for c in comments:
        if c.category not in allowed:
            continue
        text = (c.comment or "").lower()
        if any(n in text for n in needles):
            return True
    return False


if __name__ == "__main__":
    raise SystemExit(main())
