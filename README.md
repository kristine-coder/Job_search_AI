# Job Search AI (Phase 1 MVP)

Local pipeline: import job postings from JSON, score matches with Ollama, tailor your CV, store drafts in SQLite. Nothing is marked “sent” or exported until you approve (CLI prompt or API).

## Prerequisites

- Python **3.10+**
- [Ollama](https://ollama.com/) running locally (default API: `http://127.0.0.1:11434`)

## Install

From the repo root:

```bash
pip install -e .
```

Optional: create a `.env` in the repo root if you use env overrides (e.g. `OLLAMA_HOST`, `JOB_SEARCH_API_KEY`).

## Ollama model

Use the same model name as in `data/preferences.json` (`ollama_model`), or change that field to match what you pull:

```bash
ollama pull llama3.2
```

Optional: point the app at another Ollama URL (overrides `ollama_base_url` in preferences):

```bash
set OLLAMA_HOST=http://127.0.0.1:11434
```

(On Linux/macOS, use `export` instead of `set`.)

## Run the CLI

Default paths: `data/preferences.json`, `data/jobs_inbox.json`, `data/my_cv.txt`, `data/applications.db`.

```bash
python main.py run
```

Useful flags: `--max-items`, `--preferences`, `--jobs-inbox`, `--cv`, `--db`, `--tone`, `--preview-chars`. Example:

```bash
python main.py run --max-items 3 --preview-chars 2000
```

## Run the API (Uvicorn)

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- OpenAPI UI: `http://127.0.0.1:8000/docs`
- Health (Ollama reachability): `GET http://127.0.0.1:8000/health`

By default, non-document routes only accept loopback clients. If `JOB_SEARCH_API_KEY` is set, send header `X-API-Key` for remote access.

## Sample JSON shapes

### `data/preferences.json` (object)

Minimal useful fields for Phase 1 include `match_threshold`, `blacklist_companies`, and Ollama settings. Example:

```json
{
  "job_titles": ["Python Developer"],
  "locations": ["Remote"],
  "blacklist_companies": [],
  "match_threshold": 70,
  "ollama_model": "llama3.2",
  "ollama_base_url": "http://127.0.0.1:11434"
}
```

Extra keys are allowed; see the full sample in `data/preferences.json` in the repo.

### `data/jobs_inbox.json` (array of job objects)

Each item must include **`company`**, **`title`**, and a description as **`job_description`**, **`description`**, or **`raw_jd`**. **`job_url`** is optional:

```json
[
  {
    "company": "Example Co",
    "title": "Backend Engineer",
    "job_url": "https://example.com/jobs/1",
    "job_description": "We need Python, FastAPI, and SQL. Requirements: 3+ years experience."
  }
]
```

The repository’s `data/jobs_inbox.json` is a ready-made sample.
