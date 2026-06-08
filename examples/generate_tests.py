"""
Example: enumerate test categories for a module and generate one test per high-priority category.

Usage:
    python examples/generate_tests.py fixtures/sample_repo/bulk_insert.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from test_gen.agent import enumerate_categories, generate_test_for_category  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(f"usage: {sys.argv[0]} <module-path-relative-to-repo>")
        return 2

    module_path = sys.argv[1]
    repo_root = ROOT
    module_full = (repo_root / module_path).resolve()
    if not module_full.exists():
        print(f"no such file: {module_full}")
        return 1
    module_source = module_full.read_text(encoding="utf-8")
    import_path = Path(module_path).stem  # 'bulk_insert' for 'fixtures/sample_repo/bulk_insert.py'

    print(f"\nEnumerating test categories for {module_path} …")
    categories = enumerate_categories(module_path=module_path, repo_root=repo_root)
    if not categories:
        print("[no categories produced — model output didn't parse]")
        return 1

    print(f"\nFound {len(categories)} categories:")
    for cat in categories:
        print(f"  [{cat.priority}] {cat.name}: {cat.intent}")

    high = [c for c in categories if c.priority == "high"]
    if not high:
        print("\nNo high-priority categories to generate. Try widening to medium/low.")
        return 0

    # Cap at 5 high-priority tests so the smoke test stays under $1 and ~2 minutes.
    # Remove this cap when you actually want a full test suite generated.
    to_generate = high[:5]
    print(f"\nGenerating tests for {len(to_generate)} of {len(high)} high-priority categories "
          f"(capped for quick demo) …\n")
    for cat in to_generate:
        test = generate_test_for_category(
            module_source=module_source,
            category=cat,
            import_path=import_path,
        )
        print(f"--- {cat.name} ---")
        print(test.source)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
