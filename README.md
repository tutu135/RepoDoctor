# RepoDoctor

RepoDoctor is a multi-agent documentation repair assistant for open-source repositories.

Day 1 currently provides a CLI baseline:

- clone a GitHub repository
- scan source, documentation, and config files
- estimate repository token volume
- detect documentation gaps
- generate a Markdown repository report
- save structured run logs for later agent workflow screenshots

## Environment

The conda environment is named `repodoctor`.

```powershell
conda activate repodoctor
```

## Run

From this project folder:

```powershell
python -m app.main analyze https://github.com/pallets/click.git
```

Generate LLM-backed documentation after the scan:

```powershell
python -m app.main analyze https://github.com/pallets/click.git --with-llm
```

Or without activating the environment:

```powershell
conda run -n repodoctor python -m app.main analyze https://github.com/pallets/click.git
```

Generated files are written to:

```text
outputs/<repo_name>/
```

## LLM Setup

RepoDoctor uses an OpenAI-compatible chat completions client. This keeps the code portable across MiMo, OpenAI-compatible gateways, DeepSeek-compatible gateways, and other providers.

Create a local `.env` file from the example:

```powershell
Copy-Item .env.example .env
```

Then edit `.env`:

```text
REPO_DOCTOR_LLM_BASE_URL=https://api.xiaomimimo.com/v1
REPO_DOCTOR_LLM_API_KEY=your_api_key_here
REPO_DOCTOR_LLM_MODEL=mimo-v2.5
```

If the MiMo console gives you a Token Plan-specific endpoint, use that endpoint as `REPO_DOCTOR_LLM_BASE_URL`.

Test the connection:

```powershell
python -m app.main test-llm
```

When `--with-llm` is enabled, RepoDoctor writes these extra files:

```text
README.zh-CN.md
QUICKSTART.md
API_REFERENCE.md
EXAMPLES.md
REVIEW_REPORT.md
PR_DRAFT.md
llm_usage.json
```

## Next Milestones

1. Convert the pipeline into LangGraph nodes.
2. Add richer per-module summaries.
3. Add Streamlit demo UI.
4. Add optional GitHub PR creation.
