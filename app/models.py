from pydantic import BaseModel, Field
from typing import List, Optional, Dict


class Attachment(BaseModel):
    filename: Optional[str] = None
    content: Optional[str] = None
    # Support alt fields used by templates/tasks
    name: Optional[str] = None
    url: Optional[str] = None


class BuildRequest(BaseModel):
    email: str
    secret: str
    task: str
    round: int
    nonce: str
    brief: str
    checks: List[str] = Field(default_factory=list)
    evaluation_url: str
    attachments: Optional[List[Attachment]] = None


class BuildReport(BaseModel):
    email: str
    task: str
    round: int
    nonce: str
    repo_url: str
    commit_sha: str
    pages_url: str
