"""Workspace request and response contracts."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.memberships.models import WorkspaceRole

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=100, pattern=SLUG_PATTERN)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Workspace name cannot be blank")
        return value.strip()


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    slug: str | None = Field(
        default=None, min_length=1, max_length=100, pattern=SLUG_PATTERN
    )
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Workspace name cannot be blank")
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def require_change(self) -> "WorkspaceUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one workspace field must be provided")
        return self


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class WorkspaceWithRole(WorkspaceResponse):
    role: WorkspaceRole


class WorkspaceContextResponse(BaseModel):
    workspace: WorkspaceResponse
    role: WorkspaceRole
