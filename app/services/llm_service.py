from __future__ import annotations

from typing import Dict, List
import os

from ..config import settings
from ..models import Attachment  # use model type

try:
    from openai import OpenAI
except Exception:
    OpenAI = None  # type: ignore


def _get_filename(att: Attachment | dict) -> str:
    if isinstance(att, dict):
        return att.get("filename", "attachment.txt")
    return getattr(att, "filename", "attachment.txt")


def _get_content(att: Attachment | dict) -> str:
    if isinstance(att, dict):
        return att.get("content", "")
    return getattr(att, "content", "")


def mit_license_text(author: str) -> str:
    return (
        "MIT License\n\n"
        f"Copyright (c) "+"{year}"+f" {author}\n\n"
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


async def generate_project_files(brief: str, attachments: List[Attachment | dict], task_id: str, round_number: int, email: str) -> Dict[str, str]:
    if OpenAI is None:
        raise RuntimeError("OpenAI package not available. Install openai and set OPENAI_API_KEY.")

    api_key = settings.OPENAI_API_KEY or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set.")

    client = OpenAI(api_key=api_key)

    system_prompt = (
        "You generate complete, minimal web app projects as a JSON object mapping filenames to file contents. "
        "Keys are filenames (e.g., index.html, README.md, LICENSE). Values are the full file contents. "
        "Always include an MIT LICENSE file named 'LICENSE'. Prefer simple static apps suitable for GitHub Pages."
    )
    user_prompt = (
        f"Task: {task_id}\nRound: {round_number}\nEmail: {email}\nBrief: {brief}\n"
        f"Attachments: {[(_get_filename(a)) for a in attachments or []]}\n"
        "Return JSON only, no markdown or commentary."
    )

    completion = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
    )

    content = completion.choices[0].message.content or "{}"

    import json
    files = json.loads(content)
    if not isinstance(files, dict):
        raise RuntimeError("OpenAI response is not a JSON object of files.")

    # Ensure LICENSE exists
    if "LICENSE" not in files or not str(files["LICENSE"]).strip():
        files["LICENSE"] = mit_license_text(author=settings.GITHUB_USERNAME)

    # Include raw attachments into the output as provided
    for att in attachments or []:
        files[_get_filename(att)] = _get_content(att)

    # Post-process index.html to auto-render markdown
    if "index.html" in files:
        html = files["index.html"]
        enhancer = (
            "\n<script>\n"
            "document.addEventListener('DOMContentLoaded', function() {\n"
            "  const input = document.getElementById('input');\n"
            "  const output = document.getElementById('output');\n"
            "  function render(md){ if (!output) return; output.innerHTML = (window.marked ? marked.parse(md||'') : (md||'')); }\n"
            "  if (input) {\n"
            "    input.addEventListener('input', () => render(input.value));\n"
            "  }\n"
            "  // Try to load content.md if present\n"
            "  fetch('content.md').then(r => r.ok ? r.text() : '').then(t => { if (t) { if (input) input.value = t; render(t); } });\n"
            "});\n"
            "</script>\n"
        )
        if "</body>" in html:
            html = html.replace("</body>", enhancer + "</body>")
        else:
            html = html + enhancer
        files["index.html"] = html

    return files
