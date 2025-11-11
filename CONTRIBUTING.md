# Contributing

Thanks for helping improve the Coda → Outline bridge. This repository intentionally stays small and script-focused, so please keep changes scoped and well documented.

## Ground Rules

- Read [AGENTS.md](AGENTS.md) for the coding style, naming, and security expectations (tokens in `.env`, no Outline mutations without logging the command/output).
- This is a local-run tool—avoid introducing always-on services or cloud resources.
- Prefer descriptive commit subjects (~50 chars, lowercase, imperative).

## Workflow

1. **Sync deps** – `uv sync` (pytest ships with the default environment).
2. **Add `.env` entries** – follow `.env.example`; never commit real secrets.
3. **Build or run** – capture the `uv run python main.py ...` commands you exercised and note the `data/raw` snapshot (or dry-run logs) in your PR.
4. **Tests** – `uv run pytest`.
5. **Linting** – keep imports sorted and add docstrings for public helpers; brief comments are welcome when logic is non-obvious.

## Pull Request Checklist

- [ ] Describe the user problem and which ETL phase you touched.
- [ ] Paste the commands/logs you ran (including dry runs).
- [ ] Mention any Outline collection IDs used for validation (throwaway collections only).
- [ ] Highlight new environment variables or breaking changes.

Thanks again! Reach out via the PR if anything in the process is unclear.
