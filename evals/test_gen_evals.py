"""
Eval harness for the test-generation agent.

Runs the enumeration phase against the sample `bulk_insert.py` module and
checks that the agent surfaces the categories that experienced engineers
would consider mandatory.

Usage:
    python evals/test_gen_evals.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from test_gen.agent import enumerate_categories  # noqa: E402


# The model's category names won't match exactly. We match on keyword inclusion
# in either the category name or the intent.
EXPECTED_KEYWORDS = [
    ("chunk", "boundary", "row count"),
    ("duplicate", "conflict", "dedup"),
    ("invalid", "chunk_size", "zero", "negative"),
    ("ignore_duplicates", "unique_columns", "validation"),
    ("sql", "injection", "quote", "identifier"),
    ("transaction", "rollback", "commit"),
]


def main() -> int:
    categories = enumerate_categories(
        module_path="bulk_insert.py",
        repo_root=ROOT / "fixtures" / "sample_repo",
    )

    print(f"Agent produced {len(categories)} categories:\n")
    for c in categories:
        print(f"  [{c.priority}] {c.name}: {c.intent}")

    print()
    misses = 0
    for kw_group in EXPECTED_KEYWORDS:
        caught = any(
            _matches(c, kw_group)
            for c in categories
        )
        if caught:
            print(f"  ✓ category covering {kw_group}")
        else:
            print(f"  ✗ MISSED any category covering {kw_group}")
            misses += 1

    if misses:
        print(f"\n{misses} expected category groups not caught. Eval failed.")
        return 1
    print(f"\nAll {len(EXPECTED_KEYWORDS)} expected category groups caught. Eval passed.")
    return 0


def _matches(category, keywords: tuple[str, ...]) -> bool:
    blob = f"{category.name} {category.intent}".lower()
    return any(kw.lower() in blob for kw in keywords)


if __name__ == "__main__":
    raise SystemExit(main())
