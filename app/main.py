from __future__ import annotations

import argparse
from pathlib import Path

from app.config import DEFAULT_OUTPUT_DIR, DEFAULT_REPOS_DIR, MAX_FILE_SIZE_BYTES, PROJECT_ROOT
from app.services.doc_generation_service import generate_llm_documents
from app.services.env_service import load_dotenv
from app.services.file_service import scan_repository, write_file_inventory
from app.services.git_service import GitError, clone_repo, get_commit, get_remote_url
from app.services.llm_service import (
    LLMConfigurationError,
    LLMRequestError,
    build_default_llm_client,
)
from app.services.log_service import AgentLogger
from app.services.report_service import write_repo_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repodoctor",
        description="Analyze a GitHub repository and prepare documentation repair inputs.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="Analyze a GitHub repository.")
    analyze.add_argument("repo_url", help="GitHub repository URL.")
    analyze.add_argument(
        "--repos-dir",
        type=Path,
        default=DEFAULT_REPOS_DIR,
        help="Directory used to store cloned repositories.",
    )
    analyze.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory used to store RepoDoctor outputs.",
    )
    analyze.add_argument(
        "--max-file-size-kb",
        type=int,
        default=MAX_FILE_SIZE_BYTES // 1024,
        help="Skip files larger than this value.",
    )
    analyze.add_argument(
        "--with-llm",
        action="store_true",
        help="Generate README, Quickstart, API docs, examples, review report, and PR draft with the configured LLM.",
    )

    test_llm = subparsers.add_parser(
        "test-llm",
        help="Send a small request to the configured OpenAI-compatible LLM.",
    )
    test_llm.add_argument(
        "--prompt",
        default="用一句中文说明 RepoDoctor 是什么。",
        help="Prompt used for the LLM smoke test.",
    )
    return parser


def analyze(args: argparse.Namespace) -> int:
    logger = AgentLogger()
    logger.add("cli", "started", "RepoDoctor analysis started.", repo_url=args.repo_url)

    try:
        logger.add("clone_repo", "started", "Cloning or reusing repository.")
        repo_path = clone_repo(args.repo_url, args.repos_dir)
        remote_url = get_remote_url(repo_path)
        commit = get_commit(repo_path)
        logger.add(
            "clone_repo",
            "completed",
            "Repository is ready.",
            repo_path=str(repo_path),
            remote_url=remote_url,
            commit=commit,
        )

        output_dir = args.output_dir / repo_path.name
        output_dir.mkdir(parents=True, exist_ok=True)

        logger.add("scan_repo", "started", "Scanning repository files.")
        scan_result = scan_repository(
            repo_path=repo_path,
            max_file_size_bytes=args.max_file_size_kb * 1024,
        )
        write_file_inventory(scan_result, output_dir)
        logger.add(
            "scan_repo",
            "completed",
            "Repository scan completed.",
            scanned_files=len(scan_result.files),
            estimated_tokens=scan_result.total_estimated_tokens,
            documentation_gaps=scan_result.documentation_gaps,
        )

        logger.add("generate_report", "started", "Generating repository report.")
        report_path = write_repo_report(
            scan_result=scan_result,
            output_dir=output_dir,
            repo_url=args.repo_url,
            commit=commit,
        )
        logger.add(
            "generate_report",
            "completed",
            "Repository report generated.",
            report_path=str(report_path),
        )

        generated_files = []
        if args.with_llm:
            logger.add("generate_llm_docs", "started", "Generating LLM-backed documents.")
            try:
                llm_client = build_default_llm_client()
                generated = generate_llm_documents(
                    client=llm_client,
                    repo_path=repo_path,
                    output_dir=output_dir,
                    scan_result=scan_result,
                    repo_url=args.repo_url,
                    commit=commit,
                )
            except (LLMConfigurationError, LLMRequestError) as exc:
                logger.add("generate_llm_docs", "failed", str(exc))
                logger.write(output_dir)
                print(f"LLM generation failed: {exc}")
                return 3

            generated_files = generated.files
            logger.add(
                "generate_llm_docs",
                "completed",
                "LLM-backed documents generated.",
                generated_files=[str(path) for path in generated.files],
                total_usage=generated.total_usage,
            )

        logger.add("cli", "completed", "RepoDoctor analysis completed.")
        logger.write(output_dir)

        print("RepoDoctor analysis completed.")
        print(f"Repository: {repo_path}")
        print(f"Output: {output_dir}")
        print(f"Report: {report_path}")
        print(f"Estimated tokens: {scan_result.total_estimated_tokens:,}")
        if generated_files:
            print("Generated LLM documents:")
            for path in generated_files:
                print(f"- {path.name}")
        if scan_result.documentation_gaps:
            print("Documentation gaps:")
            for gap in scan_result.documentation_gaps:
                print(f"- {gap}")
        return 0

    except GitError as exc:
        logger.add("git", "failed", str(exc))
        fallback_output_dir = args.output_dir / "failed_run"
        logger.write(fallback_output_dir)
        print(f"Git error: {exc}")
        return 2
    except Exception as exc:
        logger.add("cli", "failed", str(exc), error_type=type(exc).__name__)
        fallback_output_dir = args.output_dir / "failed_run"
        logger.write(fallback_output_dir)
        print(f"RepoDoctor failed: {exc}")
        return 1


def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "analyze":
        return analyze(args)
    if args.command == "test-llm":
        return test_llm(args)
    parser.print_help()
    return 1


def test_llm(args: argparse.Namespace) -> int:
    try:
        client = build_default_llm_client()
        response = client.chat(
            [
                {
                    "role": "system",
                    "content": "You are a concise assistant helping test an LLM integration.",
                },
                {"role": "user", "content": args.prompt},
            ],
            max_tokens=256,
        )
    except LLMConfigurationError as exc:
        print(f"LLM configuration error: {exc}")
        print("Create .env from .env.example and fill REPO_DOCTOR_LLM_* values.")
        return 2
    except LLMRequestError as exc:
        print(f"LLM request error: {exc}")
        return 3

    print("LLM test completed.")
    print(f"Model response: {response.content}")
    if response.usage:
        print(f"Usage: {response.usage}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
