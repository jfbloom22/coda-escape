# Repository Guidelines

## Project Structure & Module Organization
The ETL code lives in `coda_to_outline/`. `main.py` orchestrates the three phases by shelling into `extract_from_coda.py`, `convert_to_markdown.py`, and `upload_to_outline.py`. Shared helpers (API clients, Markdown conversion, retry logic) sit in `coda_to_outline/utils/`. Runtime artifacts land in `coda_to_outline/data/raw/` for source exports and `coda_to_outline/data/markdown/` for cleaned documents; these folders are created on demand but are safe to purge between runs. Use `scripts/` for product requirement notes and `tasks/` for work plans—avoid committing experimental code there. Keep secrets in `.env`, modeled after `.env.example`.

## Build, Test, and Development Commands
- `pip install -r requirements.txt` — install the minimal runtime stack (`requests`, `python-dotenv`, `markdownify`).
- `python main.py --doc-ids DOC1 DOC2 --collection-id XXXXX` — run the full pipeline; combine with `--skip-*` flags to resume phases.
- `python extract_from_coda.py --output-dir ./data/raw` — pull raw Markdown + table JSON directly.
- `python upload_to_outline.py --input-dir ./data/markdown --dry-run` — validate Outline payloads without creating docs.
Capture logs from `main.py` when sharing results; they include timestamps and command echoes.

## Coding Style & Naming Conventions
Code is Python 3 with 4-space indentation, snake_case functions, and descriptive logger names (see `logger = logging.getLogger('coda_to_outline')`). Prefer single quotes for strings unless interpolation demands f-strings. Add docstrings for public helpers and keep side-effecting code behind `if __name__ == '__main__':`. Group environment access in constructors so unit tests can inject tokens without touching `os.environ`.

## Testing Guidelines
There is no automated test suite yet; lean on deterministic inputs. Use `--dry-run` uploads and inspect files in `data/markdown/` before touching Outline. When adding tests, place them under `tests/` and use `pytest` plus fixtures for mock Coda/Outline responses. Include regression checks for rate-limiting and conversion edge cases when extending API clients.

## Commit & Pull Request Guidelines
Git history favors short, descriptive messages (e.g., `before realizing we can export markdown directly from coda`, `initial commit`). Continue that style: 50-ish character subject, lowercase, and imperative when possible. PRs should state the user problem, outline the ETL phase touched, note manual validation steps (commands + output dirs), and link any Task/PRD files. Attach screenshots or pasted logs when changes affect Outline mutations.

## Security & Configuration Tips
Never commit real API tokens. Verify `.env` matches `.env.example`, and rotate tokens when sharing logs. Because Outline uploads can’t be rolled back automatically, practice with throwaway collections and capture IDs in the PR description for reviewers.
