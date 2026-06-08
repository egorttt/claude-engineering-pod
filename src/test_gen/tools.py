"""
Tools the test-generation agent can call.

Similar to the code-review tools: tightly scoped, filesystem-safe.
"""

from __future__ import annotations

from pathlib import Path

from shared.llm import ToolDef


def build_tools(repo_root: Path) -> list[ToolDef]:
    """Construct the tool set bound to a specific repo root."""
    repo_root = repo_root.resolve()

    def _safe(rel: str) -> Path:
        p = (repo_root / rel).resolve()
        try:
            p.relative_to(repo_root)
        except ValueError as e:
            raise PermissionError(f"Path {rel!r} is outside the repo root.") from e
        return p

    def read_code(args: dict) -> str:
        path = args["path"]
        full = _safe(path)
        if not full.exists() or full.is_dir():
            return f"[no such file: {path}]"
        text = full.read_text(encoding="utf-8", errors="replace")
        if len(text) > 32_000:
            text = text[:32_000] + "\n\n[... truncated]"
        return text

    def list_existing_tests(_args: dict) -> str:
        # Convention: tests live under tests/ or under any folder named test or tests.
        results: list[str] = []
        for path in repo_root.rglob("*.py"):
            try:
                rel = path.relative_to(repo_root).as_posix()
            except ValueError:
                continue
            if "test" not in rel.lower():
                continue
            if ".venv" in rel or "site-packages" in rel:
                continue
            results.append(rel)
        if not results:
            return "[no test files found]"
        return "\n".join(sorted(results))

    def search_codebase(args: dict) -> str:
        pattern = args["pattern"]
        if not pattern:
            return "[empty pattern]"
        hits: list[str] = []
        for path in repo_root.rglob("*.py"):
            try:
                rel = path.relative_to(repo_root).as_posix()
            except ValueError:
                continue
            if ".venv" in rel or "site-packages" in rel:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for i, line in enumerate(text.splitlines(), start=1):
                if pattern in line:
                    hits.append(f"{rel}:{i}: {line.strip()}")
                    if len(hits) >= 50:
                        break
            if len(hits) >= 50:
                break
        if not hits:
            return f"[no matches for {pattern!r}]"
        return "\n".join(hits)

    return [
        ToolDef(
            name="read_code",
            description="Read the full source of a file in the repo.",
            schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path relative to repo root."},
                },
                "required": ["path"],
            },
            impl=read_code,
        ),
        ToolDef(
            name="list_existing_tests",
            description="List existing test files in the repo so we don't duplicate categories.",
            schema={"type": "object", "properties": {}},
            impl=list_existing_tests,
        ),
        ToolDef(
            name="search_codebase",
            description="Grep the repo for a substring. Returns up to 50 matching lines.",
            schema={
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Substring to look for."},
                },
                "required": ["pattern"],
            },
            impl=search_codebase,
        ),
    ]
