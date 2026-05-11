from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.services.file_service import FileSummary, ScanResult
from app.services.llm_service import OpenAICompatibleLLMClient


@dataclass(frozen=True)
class DocumentSpec:
    filename: str
    title: str
    instruction: str
    max_tokens: int


@dataclass(frozen=True)
class GeneratedDocuments:
    files: list[Path]
    usage_by_file: dict[str, dict[str, Any]]
    total_usage: dict[str, int]


DOCUMENT_SPECS = [
    DocumentSpec(
        filename="README.zh-CN.md",
        title="中文 README",
        instruction=(
            "生成一份中文 README。必须包含：项目简介、适用场景、安装方式、"
            "快速使用、目录结构、核心 API 摘要、文档状态。只能引用上下文中真实存在的"
            "文件路径、函数名、类名和命令；不确定的信息写成“需要人工确认”。"
        ),
        max_tokens=1800,
    ),
    DocumentSpec(
        filename="QUICKSTART.md",
        title="快速上手指南",
        instruction=(
            "生成一份中文 Quickstart。必须给出从 clone、安装依赖到运行最小示例的步骤。"
            "如果上下文不足以判断真实命令，给出最保守命令并标注需要人工确认。"
            "不要编造不存在的 CLI 参数。"
        ),
        max_tokens=1400,
    ),
    DocumentSpec(
        filename="API_REFERENCE.md",
        title="API 参考",
        instruction=(
            "生成 API Reference。按文件路径组织，列出上下文中检测到的函数和类。"
            "每个条目包含用途推断、参数/返回值的可见信息、示例调用风险。"
            "不能把未检测到的符号写成真实 API。"
        ),
        max_tokens=1800,
    ),
    DocumentSpec(
        filename="EXAMPLES.md",
        title="示例代码",
        instruction=(
            "生成示例代码文档。示例只能使用上下文中真实存在的模块、函数和类。"
            "优先给出最小可运行示例；如果无法保证可运行，明确标注“需要人工确认”。"
        ),
        max_tokens=1500,
    ),
    DocumentSpec(
        filename="REVIEW_REPORT.md",
        title="一致性审核报告",
        instruction=(
            "生成一致性审核报告。检查文档缺口、真实文件路径、真实符号、潜在幻觉风险。"
            "输出通过项、风险项、需要人工确认项和下一步建议。"
        ),
        max_tokens=1300,
    ),
    DocumentSpec(
        filename="PR_DRAFT.md",
        title="PR 草稿",
        instruction=(
            "生成 GitHub PR 草稿。包含标题、变更摘要、测试/验证方式、风险与人工审核清单。"
            "PR 内容应描述本次文档修复，不要声称已经提交到远程仓库。"
            "只能引用本工具实际生成的文件名：README.zh-CN.md、QUICKSTART.md、"
            "API_REFERENCE.md、EXAMPLES.md、REVIEW_REPORT.md。"
            "不要声称新增 CONTRIBUTING.md、API.md 或其他未生成文件。"
        ),
        max_tokens=1800,
    ),
]


def generate_llm_documents(
    *,
    client: OpenAICompatibleLLMClient,
    repo_path: Path,
    output_dir: Path,
    scan_result: ScanResult,
    repo_url: str,
    commit: str,
) -> GeneratedDocuments:
    output_dir.mkdir(parents=True, exist_ok=True)
    context = build_generation_context(
        repo_path=repo_path,
        scan_result=scan_result,
        repo_url=repo_url,
        commit=commit,
    )

    generated_files: list[Path] = []
    usage_by_file: dict[str, dict[str, Any]] = {}

    for spec in DOCUMENT_SPECS:
        response = _generate_single_document(client, spec, context)
        content = response.content.strip()
        if not content:
            retry_spec = DocumentSpec(
                filename=spec.filename,
                title=spec.title,
                instruction=(
                    spec.instruction
                    + " 这次请直接输出简短 Markdown 正文，控制在 600 字以内，不要输出思考过程。"
                ),
                max_tokens=max(spec.max_tokens, 2200),
            )
            response = _generate_single_document(client, retry_spec, context)
            content = response.content.strip()

        document_path = output_dir / spec.filename
        document_path.write_text(content + "\n", encoding="utf-8")
        generated_files.append(document_path)
        usage_by_file[spec.filename] = response.usage

    total_usage = _sum_usage(usage_by_file)
    (output_dir / "llm_usage.json").write_text(
        json.dumps(
            {
                "usage_by_file": usage_by_file,
                "total_usage": total_usage,
            },
            ensure_ascii=True,
            indent=2,
        ),
        encoding="utf-8",
    )

    return GeneratedDocuments(
        files=generated_files,
        usage_by_file=usage_by_file,
        total_usage=total_usage,
    )


def _generate_single_document(
    client: OpenAICompatibleLLMClient,
    spec: DocumentSpec,
    context: str,
):
    return client.chat(
        [
            {
                "role": "system",
                "content": (
                    "你是 RepoDoctor 的文档生成 Agent。"
                    "你必须严格基于用户提供的仓库上下文写文档。"
                    "不要编造文件、函数、类、命令、依赖或功能。"
                    "输出 Markdown 正文，不要用代码围栏包住整篇文档。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"目标文档：{spec.title}\n\n"
                    f"写作要求：{spec.instruction}\n\n"
                    f"仓库上下文：\n{context}"
                ),
            },
        ],
        max_tokens=spec.max_tokens,
    )


def build_generation_context(
    *,
    repo_path: Path,
    scan_result: ScanResult,
    repo_url: str,
    commit: str,
    max_context_chars: int = 50000,
) -> str:
    lines = [
        f"Repository name: {scan_result.repo_name}",
        f"Repository URL: {repo_url}",
        f"Commit: {commit}",
        "",
        "Language counts:",
        json.dumps(scan_result.language_counts, ensure_ascii=False, indent=2),
        "",
        "Entrypoint candidates:",
        "\n".join(f"- {item}" for item in scan_result.entrypoint_candidates) or "- None",
        "",
        "Documentation files:",
        "\n".join(f"- {item}" for item in scan_result.documentation_files) or "- None",
        "",
        "Documentation gaps:",
        "\n".join(f"- {item}" for item in scan_result.documentation_gaps) or "- None",
        "",
        "File tree:",
        scan_result.file_tree,
        "",
        "Detected source symbols:",
        _render_detected_symbols(scan_result.files),
        "",
        "Selected file excerpts:",
    ]

    remaining_chars = max_context_chars - len("\n".join(lines))
    for file_summary in _select_context_files(scan_result.files):
        if remaining_chars <= 0:
            break
        excerpt = _read_excerpt(repo_path / file_summary.path, max_chars=min(5000, remaining_chars))
        if not excerpt:
            continue
        block = (
            f"\n--- FILE: {file_summary.path} ---\n"
            f"kind: {file_summary.kind}, lines: {file_summary.line_count}, "
            f"estimated_tokens: {file_summary.estimated_tokens}\n"
            f"{excerpt}\n"
        )
        if len(block) > remaining_chars:
            block = block[:remaining_chars] + "\n[TRUNCATED]\n"
        lines.append(block)
        remaining_chars -= len(block)

    return "\n".join(lines)


def _select_context_files(files: list[FileSummary]) -> list[FileSummary]:
    docs = [
        item
        for item in files
        if item.kind == "documentation"
        and (
            item.path.lower().endswith("readme.md")
            or item.path.lower().endswith(".md")
            or item.path.lower().endswith(".rst")
        )
    ]
    configs = [item for item in files if item.kind == "config"]
    sources_with_symbols = [
        item for item in files if item.kind == "source" and item.symbols
    ]
    other_sources = [
        item for item in files if item.kind == "source" and not item.symbols
    ]

    selected = docs[:4] + configs[:6]
    selected += sorted(
        sources_with_symbols,
        key=lambda item: (len(item.symbols), item.estimated_tokens),
        reverse=True,
    )[:12]
    selected += sorted(other_sources, key=lambda item: item.estimated_tokens, reverse=True)[:4]

    unique: list[FileSummary] = []
    seen: set[str] = set()
    for item in selected:
        if item.path in seen:
            continue
        seen.add(item.path)
        unique.append(item)
    return unique


def _render_detected_symbols(files: list[FileSummary]) -> str:
    lines: list[str] = []
    for item in files:
        if item.kind != "source" or not item.symbols:
            continue
        lines.append(f"- {item.path}: {', '.join(item.symbols)}")
    return "\n".join(lines) or "- None"


def _read_excerpt(path: Path, max_chars: int) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n[TRUNCATED]\n"


def _sum_usage(usage_by_file: dict[str, dict[str, Any]]) -> dict[str, int]:
    totals = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }
    for usage in usage_by_file.values():
        for key in totals:
            value = usage.get(key)
            if isinstance(value, int):
                totals[key] += value
    return totals
