"""成本管理端点：运行时内存数据，不构成持久化或正式授权能力。"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import NOTICE, paginate, result
from app.api.projects import repository as project_repository
from app.core.exceptions import BusinessRuleError
from app.modules.cost import (
    BudgetInput,
    BudgetPatch,
    ContractChangeInput,
    ContractInput,
    ContractPatch,
    CostRepository,
    ExpenseCorrectionInput,
    ExpenseInput,
    ExpensePatch,
    SubjectInput,
    SubjectPatch,
)
from app.modules.projects import ProjectRepository

router = APIRouter(prefix="/projects/{project_id}/cost", tags=["demo cost"])


def repository(request: Request) -> CostRepository:
    return request.app.state.cost_repository


RepositoryDep = Annotated[CostRepository, Depends(repository)]
ProjectRepositoryDep = Annotated[ProjectRepository, Depends(project_repository)]


def _ensure_project(project_id: str, projects: ProjectRepository) -> None:
    projects.get(project_id)


# ---------------- 预算 ----------------
@router.get("/budgets", description=NOTICE)
def list_budgets(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    budget_status: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return paginate(repo.list_budgets(project_id, budget_status), limit, page, cursor)


@router.post("/budgets", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_budget(
    project_id: str,
    data: BudgetInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_budget(project_id, data))


@router.get("/budgets/{budget_id}", description=NOTICE)
def get_budget(
    project_id: str,
    budget_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_budget(project_id, budget_id))


@router.patch("/budgets/{budget_id}", description=NOTICE)
def update_budget(
    project_id: str,
    budget_id: str,
    data: BudgetPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_budget(project_id, budget_id, data))


# ---------------- 成本科目 ----------------
@router.get("/subjects", description=NOTICE)
def list_subjects(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    include_inactive: bool = True,
    tree: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    if tree:
        return result(repo.subject_tree(project_id))
    return paginate(repo.list_subjects(project_id, include_inactive), limit, page, cursor)


@router.post("/subjects", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_subject(
    project_id: str,
    data: SubjectInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_subject(project_id, data))


@router.post("/subjects/seed-defaults", status_code=status.HTTP_201_CREATED, description=NOTICE)
def seed_default_subjects(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.seed_default_subjects(project_id))


@router.get("/subjects/{subject_id}", description=NOTICE)
def get_subject(
    project_id: str,
    subject_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_subject(project_id, subject_id))


@router.patch("/subjects/{subject_id}", description=NOTICE)
def update_subject(
    project_id: str,
    subject_id: str,
    data: SubjectPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_subject(project_id, subject_id, data))


# ---------------- 合同 ----------------
@router.get("/contracts", description=NOTICE)
def list_contracts(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    contract_status: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return paginate(repo.list_contracts(project_id, contract_status), limit, page, cursor)


@router.post("/contracts", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_contract(
    project_id: str,
    data: ContractInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_contract(project_id, data))


@router.get("/contracts/{contract_id}", description=NOTICE)
def get_contract(
    project_id: str,
    contract_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_contract(project_id, contract_id))


@router.patch("/contracts/{contract_id}", description=NOTICE)
def update_contract(
    project_id: str,
    contract_id: str,
    data: ContractPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_contract(project_id, contract_id, data))


@router.get("/contracts/{contract_id}/changes", description=NOTICE)
def list_contract_changes(
    project_id: str,
    contract_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return paginate(repo.list_contract_changes(project_id, contract_id), limit, page, cursor)


@router.post(
    "/contracts/{contract_id}/changes", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def add_contract_change(
    project_id: str,
    contract_id: str,
    data: ContractChangeInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.add_contract_change(project_id, contract_id, data))


# ---------------- 实际支出 ----------------
@router.get("/expenses", description=NOTICE)
def list_expenses(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    expense_status: Annotated[str | None, Query(alias="status")] = None,
    subject_id: str | None = None,
    contract_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    if date_from and date_to and date_to < date_from:
        raise BusinessRuleError("结束日期不能早于开始日期")
    items = repo.list_expenses(
        project_id,
        status=expense_status,
        subject_id=subject_id,
        contract_id=contract_id,
        date_from=date_from,
        date_to=date_to,
    )
    return paginate(items, limit, page, cursor)


@router.post("/expenses", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_expense(
    project_id: str,
    data: ExpenseInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_expense(project_id, data))


@router.get("/expenses/{expense_id}", description=NOTICE)
def get_expense(
    project_id: str,
    expense_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_expense(project_id, expense_id))


@router.patch("/expenses/{expense_id}", description=NOTICE)
def update_expense(
    project_id: str,
    expense_id: str,
    data: ExpensePatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_expense(project_id, expense_id, data))


@router.post("/expenses/{expense_id}/confirm", description=NOTICE)
def confirm_expense(
    project_id: str,
    expense_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.confirm_expense(project_id, expense_id))


@router.post("/expenses/{expense_id}/cancel", description=NOTICE)
def cancel_expense(
    project_id: str,
    expense_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.cancel_expense(project_id, expense_id))


@router.post("/expenses/{expense_id}/corrections", description=NOTICE)
def correct_expense(
    project_id: str,
    expense_id: str,
    data: ExpenseCorrectionInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.correct_expense(project_id, expense_id, data))


@router.delete("/expenses/{expense_id}", description=NOTICE)
def delete_expense(
    project_id: str,
    expense_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    repo.delete_expense(project_id, expense_id)
    return result({"deleted": True})


# ---------------- 统计与预警 ----------------
@router.get("/summary", description=NOTICE)
def cost_summary(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.summary(project_id))


@router.get("/analysis", description=NOTICE)
def cost_analysis(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.analysis(project_id))


@router.get("/alerts", description=NOTICE)
def cost_alerts(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.alerts(project_id))
