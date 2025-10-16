# Automated AI Application Builder & Deployer

A FastAPI service that receives build requests, generates web app code via LLM (with a deterministic fallback), creates/updates a GitHub repo, deploys to GitHub Pages, and reports deployment details to an evaluation service.

## Quickstart

1. Create and fill `.env` in project root:

```
OPENAI_API_KEY= # optional; fallback works without
GITHUB_TOKEN=    # required; repo and pages permissions
GITHUB_USERNAME= # your GitHub username
APP_SECRET=      # shared secret to validate incoming requests
GITHUB_DEFAULT_BRANCH=main
GITHUB_ORG=      # optional, if creating under an org
HOST=0.0.0.0
PORT=8000
PAGES_SOURCE=gh-pages
EVALUATION_TIMEOUT_SECONDS=600
```

2. Install dependencies:

```
pip install -r requirements.txt
```

3. Run the API:

```
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

4. Send a request:

```
curl -X POST http://localhost:8000/api-endpoint \
  -H 'Content-Type: application/json' \
  -d '{
    "email":"student@example.com",
    "secret":"co3L9UzE61XxiT1Q4hZcpncmJLEg9SFn",
    "task":"markdown-to-html-12345",
    "round":1,
    "nonce":"ab12-xyz",
    "brief":"Create a markdown-to-HTML converter using marked.js.",
    "checks":["README.md quality","Page loads correctly"],
    "evaluation_url":"https://instructor-system.com/notify",
    "attachments":[{"filename":"content.md","content":"# Hello World"}]
  }'
```

## Behavior
- Validates secret.
- Generates files with LLM or deterministic fallback. Always includes `LICENSE` (MIT) and `README.md`.
- Creates or reuses repo `{task}` (normalized) under your user or org.
- Commits files to default branch and to `gh-pages` branch.
- Enables GitHub Pages and returns `pages_url`.
- Reports deployment to `evaluation_url` with retries and backoff within `EVALUATION_TIMEOUT_SECONDS`.

## Notes
- Pages URL may take a minute to serve first deployment.
- If `OPENAI_API_KEY` is missing, a minimal static app is generated to satisfy checks.
