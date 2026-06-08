"""
Tools the code-review agent can call.

Tools have two parts: a JSON schema (what the model sees) and an
implementation (what runs when the model picks the tool). We deliberately
keep the schemas conservative — make the model name the file it wants;
don't let it pass arbitrary shell.
"""

from __future__ import annotations

from pathlib import Path

from shared.llm import ToolDef


def build_tools(repo_root: Path, style_guide_path: Path, changed_files: list[str]) -> list[ToolDef]:
    """Construct the tool set bound to a specific repo root."""
    repo_root = repo_root.resolve()

    def _safe_path(rel: str) -> Path:
        # Defense: confine reads to the repo. The model is well-behaved,
        # but tools that touch disk should never trust their input.
        p = (repo_root / rel).resolve()
        try:
            p.relative_to(repo_root)
        except ValueError as e:
            raise PermissionError(f"Path {rel!r} is outside the repo root.") from e
        return p

    def read_file(args: dict) -> str:
        path = args["path"]
        full = _safe_path(path)
        if not full.exists():
            return f"[file does not exist: {path}]"
        if full.is_dir():
            return f"[{path} is a directory, not a file]"
        text = full.read_text(encoding="utf-8", errors="replace")
        # Truncate very long files so the model doesn't blow context.
        if len(text) > 32_000:
            text = text[:32_000] + "\n\n[... truncated, file is larger]"
        return text

    def get_style_guide(_args: dict) -> str:
        if not style_guide_path.exists():
            return "[no style guide configured]"
        return style_guide_path.read_text(encoding="utf-8", errors="replace")

    def get_changed_files(_args: dict) -> str:
        if not changed_files:
            return "[no changed files registered]"
        return "\n".join(changed_files)

    return [
        ToolDef(
            name="read_file",
            description="Read the full contents of a file in the repo by path.",
            schema={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path relative to the repo root.",
                    },
                },
                "required": ["path"],
            },
            impl=read_file,
        ),
        ToolDef(
            name="get_style_guide",
            description="Return the project's coding standards / style guide.",
            schema={"type": "object", "properties": {}},
            impl=get_style_guide,
        ),
        ToolDef(
            name="get_changed_files",
            description="List every file modified in this pull request.",
            schema={"type": "object", "properties": {}},
            impl=get_changed_files,
        ),
    ]
