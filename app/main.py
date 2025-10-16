from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional, Dict
import asyncio
import base64
import re

from .config import settings
from .models import BuildRequest, BuildReport, Attachment
from .services.llm_service import generate_project_files
from .services.github_service import GitHubService
from .services.reporting_service import report_with_backoff

app = FastAPI(title="Automated AI Application Builder & Deployer")


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


def _decode_data_url(data_url: str) -> str:
    # data:[<mediatype>][;base64],<data>
    m = re.match(r"^data:.*;base64,(.*)$", data_url)
    if not m:
        return ""
    try:
        return base64.b64decode(m.group(1)).decode("utf-8", errors="ignore")
    except Exception:
        return ""


@app.post("/api-endpoint")
async def api_endpoint(payload: BuildRequest):
    # Verify secret
    if payload.secret != settings.APP_SECRET:
        raise HTTPException(status_code=401, detail="Invalid secret")

    # Normalize attachments to plain dicts (support data URLs)
    normalized: List[Dict[str, str]] = []
    for a in (payload.attachments or []):
        name = a.filename or a.name or "attachment.txt"
        if a.content is not None:
            normalized.append({"filename": name, "content": a.content})
        elif a.url:
            decoded = _decode_data_url(a.url)
            normalized.append({"filename": name, "content": decoded})
        else:
            normalized.append({"filename": name, "content": ""})

    # Override email to official address for all operations
    official_email = "22f2000500@ds.study.iitm.ac.in"

    # Generate files with LLM (ensure MIT LICENSE present)
    files = await generate_project_files(
        brief=payload.brief,
        attachments=normalized,
        task_id=payload.task,
        round_number=payload.round,
        email=official_email,
    )

    # Ensure LICENSE exists
    if "LICENSE" not in files:
        files["LICENSE"] = GitHubService.mit_license_text(author=settings.GITHUB_USERNAME)

    # Ensure README exists
    if "README.md" not in files:
        files["README.md"] = f"# {payload.task}\n\nThis repository was generated automatically."

    # Create or update GitHub repository and deploy to Pages
    gh = GitHubService(
        token=settings.GITHUB_TOKEN,
        username=settings.GITHUB_USERNAME,
        default_branch=settings.GITHUB_DEFAULT_BRANCH,
        org=settings.GITHUB_ORG or None,
    )

    repo_name = GitHubService.normalize_repo_name(payload.task)

    repo = gh.ensure_repository(repo_name)

    commit_sha = gh.commit_files(
        owner=repo["owner"]["login"],
        repo=repo["name"],
        branch=settings.GITHUB_DEFAULT_BRANCH,
        files=files,
        commit_message=f"Automated {'update' if payload.round > 1 else 'initial'} commit for {payload.task} (round {payload.round})",
    )

    # Deploy to gh-pages branch and enable Pages
    gh.ensure_branch(owner=repo["owner"]["login"], repo=repo["name"], from_branch=settings.GITHUB_DEFAULT_BRANCH, to_branch=settings.PAGES_SOURCE)

    gh.commit_files(
        owner=repo["owner"]["login"],
        repo=repo["name"],
        branch=settings.PAGES_SOURCE,
        files=files,
        commit_message=f"Deploy to GitHub Pages for {payload.task} (round {payload.round})",
    )

    pages_url = gh.enable_and_get_pages_url(owner=repo["owner"]["login"], repo=repo["name"], source_branch=settings.PAGES_SOURCE)

    repo_url = repo["html_url"]

    report = BuildReport(
        email=official_email,
        task=payload.task,
        round=payload.round,
        nonce=payload.nonce,
        repo_url=repo_url,
        commit_sha=commit_sha,
        pages_url=pages_url,
    )

    # Report to evaluation_url with backoff if provided; don't fail the main flow
    if payload.evaluation_url:
        try:
            await report_with_backoff(url=payload.evaluation_url, report=report.model_dump())
        except Exception as e:
            print(f"Reporting failed (non-fatal): {e}")

    return JSONResponse(status_code=200, content=report.model_dump())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=False)
