# Coda to Outline ETL Pipeline

A one-time-use Python ETL pipeline to extract content from Coda (as Markdown), and upload it to Outline. For contribution workflow, coding style, and release expectations, see [AGENTS.md](../AGENTS.md).

## Setup

1. Copy `.env.example` to `.env` and fill in your API tokens, Outline URL, and the target Outline collection ID (defaults to the "From Coda" collection).
2. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if you don't already have it.
3. Create the virtual environment and install dependencies:
   ```sh
   uv sync
   ```
4. Activate the environment when running scripts:
   ```sh
   source .venv/bin/activate  # or use `uv run ...`
   ```
5. Run the scripts in order:
   - `extract_from_coda.py`
   - `upload_to_outline.py`

## Project Structure

- `extract_from_coda.py`: Extracts page content from Coda API as Markdown, writes table JSON, and produces per-doc page manifests with hierarchy metadata
- `upload_to_outline.py`: Uploads Markdown to Outline while mirroring the Coda page hierarchy via the manifests
- `utils/`: Shared helpers (API clients, retry logic)
- `data/raw/`: Extracted Markdown files and table JSON files

## Running the ETL Pipeline Step-by-Step

You can run each step of the pipeline individually using the `main.py` script and the `--skip-` flags. This allows you to review the output after each phase before proceeding.

### 1. Extract from Coda (Markdown and tables)
```sh
uv run python main.py --skip-upload
```
- Output: Markdown files and table JSON files in `data/raw/`

### 2. Upload to Outline (after extraction)
```sh
uv run python main.py --skip-extract --collection-id <your_outline_collection_id> --publish --replace-collection
```
- Output: Documents created in Outline (add `--publish` so they appear immediately rather than as drafts, and `--replace-collection` to wipe the collection before the upload so reruns stay clean)
> Tip: If `OUTLINE_COLLECTION_ID` is set in `.env` (or you want the default `from-coda-p63NwZRvn2` collection), you can omit `--collection-id`.

Each extraction run creates `<doc_id>_pages_manifest.json` in `data/raw/`. The uploader reads those manifests to recreate the original page nesting (using `parentDocumentId` in Outline). If a manifest is missing, the uploader falls back to flat uploads ordered by filename.

### 3. (Optional) Dry Run Upload
```sh
uv run python main.py --skip-extract --collection-id <your_outline_collection_id> --dry-run --replace-collection
```
- Output: Simulates the purge + upload sequence without touching Outline

After each step, review the output in the corresponding directory before proceeding to the next phase. 
