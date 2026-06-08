"""
Code-review agent.

Public entrypoint: `review_pr`.

Given a unified diff and a repo root, the agent reads the changed files,
checks them against the style guide, and produces a list of structured
review comments. Each comment names a file, a line range, a severity,
a category, and a human-readable explanation.

The agent stops calling tools and emits its JSON answer when it's done.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from shared.llm import call_with_tools
from .prompts import SYSTEM_PROMPT_V1, render_user_prompt
from .tools import build_tools


@dataclass
class ReviewComment:
    file: str
    lines: str
    severity: str  # 'must-fix' | 'should-fix' | 'nit'
    category: str  # 'bug' | 'logic' | 'perf' | 'security' | 'style' | 'test' | 'doc'
    comment: str


@dataclass
class ReviewResult:
    comments: list[ReviewComment]
    raw_response: str

    def must_fix(self) -> list[ReviewComment]:
        return [c for c in self.comments if c.severity == "must-fix"]

    def should_fix(self) -> list[ReviewComment]:
        return [c for c in self.comments if c.severity == "should-fix"]

    def nits(self) -> list[ReviewComment]:
        return [c for c in self.comments if c.severity == "nit"]


def review_pr(
    *,
    diff_text: str,
    repo_root: Path,
    style_guide_path: Path | None = None,
    summary: str | None = None,
    model: str | None = None,
) -> ReviewResult:
    """Run the code-review agent against one diff and return structured comments."""
    style_guide_path = style_guide_path or (repo_root / "STYLE.md")
    changed_files = _extract_changed_files(diff_text)
    tools = build_tools(repo_root, style_guide_path, changed_files)

    response_text = call_with_tools(
        system=SYSTEM_PROMPT_V1,
        user=render_user_prompt(diff_text, summary=summary),
        tools=tools,
        model=model or os.environ.get("CODE_REVIEW_MODEL"),
        max_steps=12,
    )

    comments = _parse_comments(response_text)
    return ReviewResult(comments=comments, raw_response=response_text)


_DIFF_HEADER_RE = re.compile(r"^\+\+\+ b/(.+)$", re.M)


def _extract_changed_files(diff_text: str) -> list[str]:
    """Pull the list of files this diff touches out of the unified-diff headers."""
    files = _DIFF_HEADER_RE.findall(diff_text)
    # Strip /dev/null sentinels for deleted-file rows.
    return [f for f in files if f != "/dev/null"]


def _parse_comments(response_text: str) -> list[ReviewComment]:
    """Parse the model's JSON answer into typed comments.

    Be tolerant: the model occasionally wraps JSON in a fence even when
    asked not to, and very occasionally returns prose around it.
    """
    payload = _extract_json_array(response_text)
    if payload is None:
        return []
    try:
        raw = json.loads(payload)
    except json.JSONDecodeError:
        return []
    if not isinstance(raw, list):
        return []

    comments: list[ReviewComment] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            comments.append(ReviewComment(
                file=str(item.get("file", "")),
                lines=str(item.get("lines", "")),
                severity=str(item.get("severity", "nit")),
                category=str(item.get("category", "style")),
                comment=str(item.get("comment", "")),
            ))
        except Exception:  # noqa: BLE001 — skip malformed entries
            continue
    return comments


_FENCE_RE = re.compile(r"```(?:json)?\s*(.+?)```", re.S)


def _extract_json_array(text: str) -> str | None:
    text = text.strip()
    if text.startswith("["):
        return text
    # Try a fenced block.
    m = _FENCE_RE.search(text)
    if m:
        candidate = m.group(1).strip()
        if candidate.startswith("["):
            return candidate
    # Last resort: find the first '[' and matching ']'.
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        return text[start:end + 1]
    return None
