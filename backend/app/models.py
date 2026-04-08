from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class InstanceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=63, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
    repo: str = Field(min_length=1)


class InstanceResponse(BaseModel):
    name: str
    container_name: str
    status: str
    repo: str
    created_at: Optional[str] = None
    vscode_status: Optional[str] = None
    container_ip: Optional[str] = None


class SessionCreate(BaseModel):
    session_type: str = Field(min_length=1)
    prompt: Optional[str] = None


class SessionResponse(BaseModel):
    id: str
    session_type: str
    status: str
    created_at: datetime


class SessionOutput(BaseModel):
    output: str


class ResizeRequest(BaseModel):
    cols: int = Field(gt=0)
    rows: int = Field(gt=0)


class SessionTypeInfo(BaseModel):
    command: list[str]
    description: str


class RepoResponse(BaseModel):
    key: str
    url: str
    description: str
    branch: str
    session_types: dict[str, SessionTypeInfo]
