from __future__ import annotations

import json
import os
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.config import (
    CONFIG_FILENAMES,
    DOC_EXTENSIONS,
    IGNORED_DIR_NAMES,
    MAX_TREE_ENTRIES,
    SOURCE_EXTENSIONS,
)
from app.services.token_service import estimate_tokens


@dataclass
class FileSummary:
    path: str
    kind: str
    extension: str
    size_bytes: int
    line_count: int
    estimated_tokens: int
    symbols: list[str]
    headings: list[str]


@dataclass
class ScanResult:
    repo_name: str
    root_path: str
    file_tree: str
    files: list[FileSummary]
    skipped_large_files: list[str]
    language_counts: dict[str, int]
    documentation_files: list[str]
    config_files: list[str]
    entrypoint_candidates: list[str]
    total_estimated_tokens: int
    documentation_gaps: list[str]

    def to_json_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["files"] = [asdict(item) for item in self.files]
        return data


def scan_repository(repo_path: Path, max_file_size_bytes: int) -> ScanResult:
    files: list[FileSummary] = []
    skipped_large_files: list[str] = []
    language_counter: Counter[str] = Counter()
    documentation_files: list[str] = []
    config_files: list[str] = []
    entrypoint_candidates: list[str] = []

    for path in _iter_interesting_files(repo_path):
        rel_path = _relative_path(path, repo_path)
        size = path.stat().st_size
        if size > max_file_size_bytes:
            skipped_large_files.append(rel_path)
            continue

        kind = classify_file(path)
        if kind == "other":
            continue

        text = _read_text(path)
        summary = FileSummary(
            path=rel_path,
            kind=kind,
            extension=path.suffix.lower(),
            size_bytes=size,
            line_count=_count_lines(text),
            estimated_tokens=estimate_tokens(text),
            symbols=extract_symbols(path, text),
            headings=extract_markdown_headings(text) if kind == "documentation" else [],
        )
        files.append(summary)

        if kind == "source":
            language_counter[path.suffix.lower() or path.name.lower()] += 1
        elif kind == "documentation":
            documentation_files.append(rel_path)
        elif kind == "config":
            config_files.append(rel_path)

        if is_entrypoint_candidate(path):
            entrypoint_candidates.append(rel_path)

    file_tree = build_file_tree(repo_path)
    documentation_gaps = detect_documentation_gaps(
        documentation_files=documentation_files,
        files=files,
        entrypoint_candidates=entrypoint_candidates,
    )

    return ScanResult(
        repo_name=repo_path.name,
        root_path=str(repo_path),
        file_tree=file_tree,
        files=files,
        skipped_large_files=skipped_large_files,
        language_counts=dict(language_counter.most_common()),
        documentation_files=documentation_files,
        config_files=config_files,
        entrypoint_candidates=entrypoint_candidates,
        total_estimated_tokens=sum(item.estimated_tokens for item in files),
        documentation_gaps=documentation_gaps,
    )


def write_file_inventory(scan_result: ScanResult, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    inventory_path = output_dir / "file_inventory.json"
    inventory_path.write_text(
        json.dumps(scan_result.to_json_dict(), ensure_ascii=True, indent=2),
        encoding="utf-8",
    )


def classify_file(path: Path) -> str:
    suffix = path.suffix.lower()
    name = path.name.lower()
    if suffix in SOURCE_EXTENSIONS:
        return "source"
    if suffix in DOC_EXTENSIONS or name in {"license", "notice"}:
        return "documentation"
    if name in CONFIG_FILENAMES:
        return "config"
    return "other"


def build_file_tree(root: Path, max_entries: int = MAX_TREE_ENTRIES) -> str:
    lines: list[str] = [root.name + "/"]
    count = 0

    for current_root, dir_names, file_names in os.walk(root):
        dir_names[:] = [
            item for item in sorted(dir_names) if item.lower() not in IGNORED_DIR_NAMES
        ]
        file_names = sorted(file_names)
        rel_root = Path(current_root).relative_to(root)
        depth = 0 if str(rel_root) == "." else len(rel_root.parts)

        for dirname in dir_names:
            if count >= max_entries:
                lines.append("  " * (depth + 1) + "...")
                return "\n".join(lines)
            lines.append("  " * (depth + 1) + dirname + "/")
            count += 1

        for filename in file_names:
            if count >= max_entries:
                lines.append("  " * (depth + 1) + "...")
                return "\n".join(lines)
            lines.append("  " * (depth + 1) + filename)
            count += 1

    return "\n".join(lines)


def extract_symbols(path: Path, text: str, limit: int = 20) -> list[str]:
    suffix = path.suffix.lower()
    patterns: list[re.Pattern[str]] = []

    if suffix == ".py":
        patterns = [
            re.compile(r"^\s*(?:async\s+def|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)", re.M),
        ]
    elif suffix in {".js", ".jsx", ".ts", ".tsx"}:
        patterns = [
            re.compile(r"^\s*export\s+(?:async\s+)?(?:function|class)\s+([A-Za-z_$][A-Za-z0-9_$]*)", re.M),
            re.compile(r"^\s*(?:async\s+)?function\s+([A-Za-z_$][A-Za-z0-9_$]*)", re.M),
            re.compile(r"^\s*(?:export\s+)?(?:const|let)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=", re.M),
            re.compile(r"^\s*(?:export\s+)?class\s+([A-Za-z_$][A-Za-z0-9_$]*)", re.M),
        ]
    elif suffix in {".go"}:
        patterns = [
            re.compile(r"^\s*func\s+(?:\([^)]+\)\s*)?([A-Za-z_][A-Za-z0-9_]*)", re.M),
            re.compile(r"^\s*type\s+([A-Za-z_][A-Za-z0-9_]*)\s+(?:struct|interface)", re.M),
        ]

    symbols: list[str] = []
    seen: set[str] = set()
    for pattern in patterns:
        for match in pattern.finditer(text):
            symbol = match.group(1)
            if symbol not in seen:
                seen.add(symbol)
                symbols.append(symbol)
            if len(symbols) >= limit:
                return symbols
    return symbols


def extract_markdown_headings(text: str, limit: int = 20) -> list[str]:
    headings: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+)$", line.strip())
        if match:
            headings.append(match.group(2).strip())
        if len(headings) >= limit:
            break
    return headings


def detect_documentation_gaps(
    documentation_files: list[str],
    files: list[FileSummary],
    entrypoint_candidates: list[str],
) -> list[str]:
    lower_docs = [item.lower().replace("\\", "/") for item in documentation_files]
    gaps: list[str] = []

    if not any(path.endswith("readme.md") or "/readme.md" in path for path in lower_docs):
        gaps.append("No README.md file was detected.")
    if not any("quickstart" in path or "getting-started" in path for path in lower_docs):
        gaps.append("No quickstart or getting-started document was detected.")
    if not any("api" in path for path in lower_docs):
        gaps.append("No dedicated API reference document was detected.")
    if not any("contributing" in path for path in lower_docs):
        gaps.append("No contributing guide was detected.")
    if not entrypoint_candidates:
        gaps.append("No obvious entrypoint file was detected.")

    source_files = [item for item in files if item.kind == "source"]
    documented_symbol_files = [
        item for item in source_files if item.symbols and _path_has_nearby_doc(item.path, lower_docs)
    ]
    if source_files and not documented_symbol_files:
        gaps.append("Source files expose symbols, but no nearby module documentation was detected.")

    return gaps


def is_entrypoint_candidate(path: Path) -> bool:
    rel = path.as_posix().lower()
    name = path.name.lower()
    return name in {
        "main.py",
        "app.py",
        "cli.py",
        "index.js",
        "index.ts",
        "server.js",
        "server.ts",
        "package.json",
        "pyproject.toml",
    } or rel.endswith("/src/index.ts") or rel.endswith("/src/index.js")


def _iter_interesting_files(root: Path):
    for current_root, dir_names, file_names in os.walk(root):
        dir_names[:] = [
            item for item in sorted(dir_names) if item.lower() not in IGNORED_DIR_NAMES
        ]
        for file_name in sorted(file_names):
            yield Path(current_root) / file_name


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _count_lines(text: str) -> int:
    if not text:
        return 0
    return text.count("\n") + 1


def _relative_path(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _path_has_nearby_doc(path: str, lower_docs: list[str]) -> bool:
    folder = "/".join(path.lower().split("/")[:-1])
    if not folder:
        return False
    return any(doc.startswith(folder + "/") for doc in lower_docs)

