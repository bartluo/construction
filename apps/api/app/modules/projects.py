"""Demo-only project repository; data lives only for one application process."""

from __future__ import annotations

from datetime import UTC, date, datetime
from threading import RLock
from typing import Protocol
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError


class ProjectInput(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    status: str = Field(default="active", min_length=1, max_length=32)
    start_date: date | None = None
    end_date: date | None = None
    description: str = ""

    @model_validator(mode="after")
    def dates_valid(self) -> ProjectInput:
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not precede start_date")
        return self


class ProjectPatch(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    status: str | None = Field(default=None, min_length=1, max_length=32)
    start_date: date | None = None
    end_date: date | None = None
    description: str | None = None


class Project(ProjectInput):
    id: str
    created_at: datetime
    updated_at: datetime


class MemberInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=100)
    status: str = Field(default="active", min_length=1, max_length=32)


class MemberPatch(BaseModel):
    role: str | None = Field(default=None, min_length=1, max_length=100)
    status: str | None = Field(default=None, min_length=1, max_length=32)


class Member(MemberInput):
    id: str
    project_id: str
    created_at: datetime
    updated_at: datetime


class ProjectRepository(Protocol):
    def create(self, data: ProjectInput) -> Project: ...
    def get(self, project_id: str) -> Project: ...
    def search(self, search: str | None, status: str | None) -> list[Project]: ...
    def update(self, project_id: str, patch: ProjectPatch) -> Project: ...
    def delete(self, project_id: str) -> None: ...
    def list_members(self, project_id: str, search: str | None = None) -> list[Member]: ...
    def add_member(self, project_id: str, data: MemberInput) -> Member: ...
    def update_member(self, project_id: str, member_id: str, patch: MemberPatch) -> Member: ...
    def remove_member(self, project_id: str, member_id: str) -> None: ...


class InMemoryProjectRepository:
    def __init__(self) -> None:
        self._projects: dict[str, Project] = {}
        self._members: dict[str, dict[str, Member]] = {}
        self._lock = RLock()

    def _check_code(self, code: str, exclude: str | None = None) -> None:
        if any(p.code == code and p.id != exclude for p in self._projects.values()):
            raise ConflictError("项目编码已存在")

    def create(self, data: ProjectInput) -> Project:
        with self._lock:
            self._check_code(data.code)
            now = datetime.now(UTC)
            project = Project(**data.model_dump(), id=uuid4().hex, created_at=now, updated_at=now)
            self._projects[project.id] = project
            self._members[project.id] = {}
            return project.model_copy(deep=True)

    def get(self, project_id: str) -> Project:
        with self._lock:
            project = self._projects.get(project_id)
            if project is None:
                raise NotFoundError("项目不存在")
            return project.model_copy(deep=True)

    def search(self, search: str | None, status: str | None) -> list[Project]:
        with self._lock:
            term = search.casefold() if search else None
            return [
                p.model_copy(deep=True) for p in self._projects.values()
                if (not term or term in p.code.casefold() or term in p.name.casefold())
                and (status is None or p.status == status)
            ]

    def update(self, project_id: str, patch: ProjectPatch) -> Project:
        with self._lock:
            old = self.get(project_id)
            values = patch.model_dump(exclude_unset=True)
            if "code" in values and values["code"] is not None:
                self._check_code(values["code"], project_id)
            merged = old.model_dump()
            merged.update(values)
            # Validate the complete merged resource, including dates on partial updates.
            try:
                validated = ProjectInput.model_validate(merged)
            except ValidationError as exc:
                raise BusinessRuleError("项目数据不合法", details=[
                    {"field": ".".join(map(str, error["loc"])), "message": error["msg"]}
                    for error in exc.errors()
                ]) from exc
            updated = Project(
                **validated.model_dump(), id=old.id, created_at=old.created_at,
                updated_at=datetime.now(UTC),
            )
            self._projects[project_id] = updated
            return updated.model_copy(deep=True)

    def delete(self, project_id: str) -> None:
        with self._lock:
            self.get(project_id)
            del self._projects[project_id]
            del self._members[project_id]

    def list_members(self, project_id: str, search: str | None = None) -> list[Member]:
        with self._lock:
            self.get(project_id)
            term = search.casefold() if search else None
            return [
                m.model_copy(deep=True) for m in self._members[project_id].values()
                if not term or term in m.name.casefold() or term in m.role.casefold()
            ]

    def add_member(self, project_id: str, data: MemberInput) -> Member:
        with self._lock:
            self.get(project_id)
            now = datetime.now(UTC)
            member = Member(
                **data.model_dump(), id=uuid4().hex, project_id=project_id,
                created_at=now, updated_at=now,
            )
            self._members[project_id][member.id] = member
            return member.model_copy(deep=True)

    def update_member(self, project_id: str, member_id: str, patch: MemberPatch) -> Member:
        with self._lock:
            self.get(project_id)
            old = self._members[project_id].get(member_id)
            if old is None:
                raise NotFoundError("项目成员不存在")
            values = patch.model_dump(exclude_unset=True)
            if any(value is None for value in values.values()):
                raise BusinessRuleError("成员角色和状态不可为空")
            updated = old.model_copy(update={**values, "updated_at": datetime.now(UTC)})
            self._members[project_id][member_id] = updated
            return updated.model_copy(deep=True)

    def remove_member(self, project_id: str, member_id: str) -> None:
        with self._lock:
            self.get(project_id)
            if member_id not in self._members[project_id]:
                raise NotFoundError("项目成员不存在")
            del self._members[project_id][member_id]
