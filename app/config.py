from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKSPACE_DIR = PROJECT_ROOT / "workspace"
DEFAULT_REPOS_DIR = DEFAULT_WORKSPACE_DIR / "repos"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "outputs"

MAX_FILE_SIZE_BYTES = 256 * 1024
MAX_TREE_ENTRIES = 500

IGNORED_DIR_NAMES = {
    ".git",
    ".hg",
    ".svn",
    ".idea",
    ".vscode",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
    ".cache",
    "node_modules",
    "dist",
    "build",
    "target",
    "vendor",
    "coverage",
    ".venv",
    "venv",
    "env",
}

SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".kts",
    ".swift",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cs",
    ".php",
    ".rb",
}

DOC_EXTENSIONS = {
    ".md",
    ".mdx",
    ".rst",
    ".txt",
}

CONFIG_FILENAMES = {
    "package.json",
    "pyproject.toml",
    "setup.py",
    "requirements.txt",
    "environment.yml",
    "go.mod",
    "cargo.toml",
    "pom.xml",
    "build.gradle",
    "gradle.properties",
    "tsconfig.json",
    "vite.config.ts",
    "next.config.js",
    "dockerfile",
    "docker-compose.yml",
}

