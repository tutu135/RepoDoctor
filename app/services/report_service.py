from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.services.file_service import FileSummary, ScanResult


def write_repo_report(
    scan_result: ScanResult,
    output_dir: Path,
    repo_url: str,
    commit: str,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "repo_report.md"
    report_path.write_text(
        build_repo_report(scan_result=scan_result, repo_url=repo_url, commit=commit),
        encoding="utf-8",
    )
    return report_path


def build_repo_report(scan_result: ScanResult, repo_url: str, commit: str) -> str:
    source_files = [item for item in scan_result.files if item.kind == "source"]
    doc_files = [item for item in scan_result.files if item.kind == "documentation"]
    config_files = [item for item in scan_result.files if item.kind == "config"]

    parts = [
        f"# RepoDoctor Report: {scan_result.repo_name}",
        "",
        "## Repository",
        "",
        f"- Source URL: {repo_url}",
        f"- Local path: `{scan_result.root_path}`",
        f"- Commit: `{commit}`",
        f"- Generated at: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "## Scan Summary",
        "",
        f"- Scanned files: {len(scan_result.files)}",
        f"- Source files: {len(source_files)}",
        f"- Documentation files: {len(doc_files)}",
        f"- Config files: {len(config_files)}",
        f"- Estimated tokens: {scan_result.total_estimated_tokens:,}",
        f"- Skipped large files: {len(scan_result.skipped_large_files)}",
        "",
        "## Language Signals",
        "",
        _render_language_counts(scan_result.language_counts),
        "",
        "## Entrypoint Candidates",
        "",
        _render_list(scan_result.entrypoint_candidates, empty="No obvious entrypoint candidates found."),
        "",
        "## Documentation Files",
        "",
        _render_list(scan_result.documentation_files[:30], empty="No documentation files found."),
        "",
        "## Documentation Gaps",
        "",
        _render_list(scan_result.documentation_gaps, empty="No obvious documentation gaps detected."),
        "",
        "## Top Source Files By Estimated Tokens",
        "",
        _render_file_table(_top_files(source_files, limit=20)),
        "",
        "## Notable Symbols",
        "",
        _render_symbols(source_files),
        "",
        "## File Tree",
        "",
        "```text",
        scan_result.file_tree,
        "```",
        "",
        "## Next Agent Tasks",
        "",
        "- Summarize each source module.",
        "- Generate README.zh-CN.md and QUICKSTART.md.",
        "- Generate API_REFERENCE.md from detected symbols.",
        "- Generate runnable examples for entrypoint candidates.",
        "- Review generated docs against real file paths and symbols.",
    ]

    return "\n".join(parts) + "\n"


def _render_language_counts(language_counts: dict[str, int]) -> str:
    if not language_counts:
        return "No source language signals found."
    lines = ["| Extension | Files |", "|---|---:|"]
    for extension, count in language_counts.items():
        lines.append(f"| `{extension}` | {count} |")
    return "\n".join(lines)


def _render_list(items: list[str], empty: str) -> str:
    if not items:
        return empty
    return "\n".join(f"- `{item}`" for item in items)


def _top_files(files: list[FileSummary], limit: int) -> list[FileSummary]:
    return sorted(files, key=lambda item: item.estimated_tokens, reverse=True)[:limit]


def _render_file_table(files: list[FileSummary]) -> str:
    if not files:
        return "No source files found."
    lines = ["| File | Lines | Est. Tokens | Symbols |", "|---|---:|---:|---|"]
    for item in files:
        symbol_preview = ", ".join(item.symbols[:5]) if item.symbols else "-"
        lines.append(
            f"| `{item.path}` | {item.line_count} | {item.estimated_tokens:,} | {symbol_preview} |"
        )
    return "\n".join(lines)


def _render_symbols(files: list[FileSummary]) -> str:
    chunks: list[str] = []
    for item in files:
        if not item.symbols:
            continue
        chunks.append(f"### `{item.path}`")
        chunks.append("")
        chunks.extend(f"- `{symbol}`" for symbol in item.symbols[:20])
        chunks.append("")
    if not chunks:
        return "No symbols detected in supported source files."
    return "\n".join(chunks).strip()

