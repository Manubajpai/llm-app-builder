from __future__ import annotations

import base64
import hashlib
import json
from typing import Dict, Optional

import requests

from ..config import settings


class GitHubService:
    def __init__(self, token: str, username: str, default_branch: str = "main", org: Optional[str] = None):
        self.token = token
        self.username = username
        self.default_branch = default_branch
        self.org = org
        self.api = "https://api.github.com"
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"token {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "auto-ai-builder",
        })

    @staticmethod
    def normalize_repo_name(task: str) -> str:
        safe = "".join(c if c.isalnum() or c in ("-", "_") else "-" for c in task.lower())
        return safe.strip("-")[:90]

    @staticmethod
    def mit_license_text(author: str, year: str | None = None) -> str:
        from datetime import datetime
        y = year or str(datetime.utcnow().year)
        return (
            "MIT License\n\n"
            f"Copyright (c) {y} {author}\n\n"
            "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
            "of this software and associated documentation files (the \"Software\"), to deal\n"
            "in the Software without restriction, including without limitation the rights\n"
            "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
            "copies of the Software, and to permit persons to whom the Software is\n"
            "furnished to do so, subject to the following conditions:\n\n"
            "The above copyright notice and this permission notice shall be included in all\n"
            "copies or substantial portions of the Software.\n\n"
            "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n"
            "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
            "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
            "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
            "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
            "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
            "SOFTWARE.\n"
        )

    def _owner(self) -> str:
        return self.org or self.username

    def ensure_repository(self, repo_name: str) -> Dict:
        owner = self._owner()
        # Try to get repo; if 404, create
        r = self.session.get(f"{self.api}/repos/{owner}/{repo_name}")
        if r.status_code == 200:
            return r.json()
        if r.status_code != 404:
            raise RuntimeError(f"Failed to check repo: {r.status_code} {r.text}")

        payload = {
            "name": repo_name,
            "description": "Automated AI-generated project",
            "private": False,
            "auto_init": False,
            "has_issues": True,
            "has_projects": False,
            "has_wiki": False,
            "default_branch": self.default_branch,
        }
        if self.org:
            url = f"{self.api}/orgs/{self.org}/repos"
        else:
            url = f"{self.api}/user/repos"

        r = self.session.post(url, json=payload)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Failed to create repo: {r.status_code} {r.text}")
        repo = r.json()

        return repo

    def ensure_branch(self, owner: str, repo: str, from_branch: str, to_branch: str) -> None:
        if from_branch == to_branch:
            return
        # Get ref for from_branch
        r = self.session.get(f"{self.api}/repos/{owner}/{repo}/git/ref/heads/{from_branch}")
        if r.status_code != 200:
            raise RuntimeError(f"Missing branch {from_branch}: {r.status_code} {r.text}")
        sha = r.json()["object"]["sha"]

        # Check if to_branch exists
        r = self.session.get(f"{self.api}/repos/{owner}/{repo}/git/ref/heads/{to_branch}")
        if r.status_code == 200:
            return
        if r.status_code != 404:
            raise RuntimeError(f"Branch check failed: {r.status_code} {r.text}")

        # Create ref
        r = self.session.post(f"{self.api}/repos/{owner}/{repo}/git/refs", json={"ref": f"refs/heads/{to_branch}", "sha": sha})
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Failed to create branch: {r.status_code} {r.text}")

    def _put_file_contents(self, owner: str, repo: str, branch: str, path: str, content: str, message: str) -> str:
        url = f"{self.api}/repos/{owner}/{repo}/contents/{path}"
        b64 = base64.b64encode(content.encode("utf-8")).decode("utf-8")
        payload = {
            "message": message,
            "content": b64,
            "branch": branch,
        }
        r = self.session.put(url, json=payload)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Contents API failed for {path}: {r.status_code} {r.text}")
        data = r.json()
        return data.get("commit", {}).get("sha") or data.get("sha") or ""

    def commit_files(self, owner: str, repo: str, branch: str, files: Dict[str, str], commit_message: str) -> str:
        # Try to get latest commit on branch
        r = self.session.get(f"{self.api}/repos/{owner}/{repo}/git/ref/heads/{branch}")

        if r.status_code == 200:
            base_commit_sha = r.json()["object"]["sha"]
            # Create blobs for each file
            blobs = {}
            for path, content in files.items():
                rb = self.session.post(f"{self.api}/repos/{owner}/{repo}/git/blobs", json={"content": content, "encoding": "utf-8"})
                if rb.status_code not in (200, 201):
                    raise RuntimeError(f"Blob create failed for {path}: {rb.status_code} {rb.text}")
                blobs[path] = rb.json()["sha"]

            # Get base tree
            rtree = self.session.get(f"{self.api}/repos/{owner}/{repo}/git/commits/{base_commit_sha}")
            if rtree.status_code != 200:
                raise RuntimeError(f"Commit fetch failed: {rtree.status_code} {rtree.text}")
            base_tree_sha = rtree.json()["tree"]["sha"]

            # Create new tree with blobs
            tree = [{"path": path, "mode": "100644", "type": "blob", "sha": sha} for path, sha in blobs.items()]
            rt = self.session.post(f"{self.api}/repos/{owner}/{repo}/git/trees", json={"base_tree": base_tree_sha, "tree": tree})
            if rt.status_code not in (200, 201):
                raise RuntimeError(f"Tree create failed: {rt.status_code} {rt.text}")
            new_tree_sha = rt.json()["sha"]

            # Create commit
            rc = self.session.post(
                f"{self.api}/repos/{owner}/{repo}/git/commits",
                json={"message": commit_message, "tree": new_tree_sha, "parents": [base_commit_sha]},
            )
            if rc.status_code not in (200, 201):
                raise RuntimeError(f"Commit create failed: {rc.status_code} {rc.text}")
            new_commit_sha = rc.json()["sha"]

            # Update branch ref
            rr = self.session.patch(f"{self.api}/repos/{owner}/{repo}/git/refs/heads/{branch}", json={"sha": new_commit_sha, "force": True})
            if rr.status_code not in (200, 201):
                raise RuntimeError(f"Ref update failed: {rr.status_code} {rr.text}")

            return new_commit_sha

        # If repo/branch is empty or missing (404/409), use Contents API to seed the branch
        if r.status_code in (404, 409):
            last_sha = ""
            for path, content in files.items():
                last_sha = self._put_file_contents(owner=owner, repo=repo, branch=branch, path=path, content=content, message=commit_message)
            if not last_sha:
                raise RuntimeError("Failed to create initial files via Contents API")
            return last_sha

        raise RuntimeError(f"Failed to fetch branch ref: {r.status_code} {r.text}")

    def enable_and_get_pages_url(self, owner: str, repo: str, source_branch: str) -> str:
        # Enable Pages
        payload = {"source": {"branch": source_branch, "path": "/"}}
        r = self.session.post(f"{self.api}/repos/{owner}/{repo}/pages", json=payload)
        if r.status_code not in (201, 204):
            # If already enabled, GET config
            if r.status_code != 409:
                raise RuntimeError(f"Enable Pages failed: {r.status_code} {r.text}")
        # Fetch Pages info
        r = self.session.get(f"{self.api}/repos/{owner}/{repo}/pages")
        if r.status_code != 200:
            raise RuntimeError(f"Get Pages failed: {r.status_code} {r.text}")
        data = r.json()
        html_url = data.get("html_url") or data.get("public_url")
        if not html_url:
            # Construct standard URL
            html_url = f"https://{owner}.github.io/{repo}/"
        return html_url
