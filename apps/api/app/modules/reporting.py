"""项目综合报表：只读聚合各业务模块，不复制、不写入上游业务数据。

本模块只依赖 app.state 上已存在的 InMemory Repository，不连接数据库、不含 ORM，
也不改变任何上游状态机。所有金额均通过 Decimal 且按 ROUND_HALF_UP 输出。
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

CENT = Decimal("0.01")
MILLI = Decimal("0.001")
ZERO = Decimal("0")
MODULE_LABELS = {
    "projects": "项目管理",
    "wbs": "WBS 与施工进度",
    "schedule": "计划与关键线路",
    "cost": "成本管理",
    "procurement": "采购管理",
    "materials": "物料管理",
    "logistics": "后勤管理",
    "quality": "工程质量",
    "safety": "施工安全",
    "equipment": "施工设备",
    "labor": "施工劳务",
    "subcontract": "分包合同",
    "document": "工程资料",
    "change": "工程变更与现场签证",
    "settlement": "工程计量与结算",
}
LEVEL_MAP = {
    "info": "low",
    "low": "low",
    "warning": "medium",
    "medium": "medium",
    "danger": "high",
    "high": "high",
    "critical": "critical",
    "escalated": "critical",
}
RECORD_ID_KEYS = (
    "id",
    "record_id",
    "target_id",
    "entity_id",
    "task_id",
    "material_id",
    "warehouse_id",
    "document_id",
    "change_id",
    "settlement_id",
    "equipment_id",
    "contract_id",
    "person_id",
    "order_id",
    "receipt_id",
    "issue_id",
    "warning_id",
    "alert_id",
    "plan_id",
)
RECORD_CODE_KEYS = ("code", "task_code", "order_code", "material_code", "document_code", "name")
RECORD_DATE_KEYS = (
    "date",
    "occurred_at",
    "created_at",
    "updated_at",
    "due_on",
    "target_date",
    "planned_end",
    "expected_delivery_date",
    "spent_on",
    "signed_on",
    "compiled_on",
    "submitted_at",
    "confirmed_at",
    "approved_at",
    "last_movement_at",
)


def _money(value: Decimal | str | int | float | None) -> str:
    """按 ROUND_HALF_UP 输出两位小数字符串；无值返回暂无数据。"""
    if value is None:
        return "暂无数据"
    try:
        if isinstance(value, Decimal):
            amount = value
        elif isinstance(value, float):
            amount = Decimal(repr(value))
        else:
            amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return "无法计算"
    if not amount.is_finite():
        return "无法计算"
    return str(amount.quantize(CENT, rounding=ROUND_HALF_UP))


def _quantity(value: Decimal | str | int | float | None) -> str:
    if value is None:
        return "暂无数据"
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
        return str(amount.quantize(MILLI, rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        return "无法计算"


def _payload(value: Any, key: str = "") -> Any:
    """把上游 Pydantic 模型转换成 JSON 可序列化结构，并规范金额显示。"""
    if isinstance(value, BaseModel):
        return _payload(value.model_dump(mode="python"), key)
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for item_key, item_value in value.items():
            child_key = str(item_key)
            result[child_key] = _payload(item_value, child_key)
        return result
    if isinstance(value, (list, tuple, set)):
        return [_payload(item, key) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        lower = key.lower()
        if "quantity" in lower:
            return _quantity(value)
        if "rate" in lower or "percent" in lower:
            return str(value.quantize(CENT, rounding=ROUND_HALF_UP))
        return _money(value)
    return value


def _as_dict(value: Any) -> dict[str, Any]:
    normalized = _payload(value)
    return normalized if isinstance(normalized, dict) else {}


def _first(data: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = data.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def _parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value)
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _in_period(value: Any, date_from: date | None, date_to: date | None) -> bool:
    parsed = _parse_date(value)
    if parsed is None:
        return True
    if date_from is not None and parsed < date_from:
        return False
    if date_to is not None and parsed > date_to:
        return False
    return True


def _filter_records(
    records: list[Any] | None,
    date_from: date | None,
    date_to: date | None,
    keys: tuple[str, ...] = RECORD_DATE_KEYS,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for record in records or []:
        data = _as_dict(record)
        candidates = [data.get(key) for key in keys if data.get(key) not in (None, "")]
        if candidates and not any(_in_period(item, date_from, date_to) for item in candidates):
            continue
        result.append(data)
    return result


def _filter_monthly(
    items: list[Any] | dict[str, Any] | None,
    date_from: date | None,
    date_to: date | None,
) -> list[Any] | dict[str, Any] | None:
    if items is None or (date_from is None and date_to is None):
        return items

    def keep(item: Any) -> bool:
        data = _as_dict(item)
        month = data.get("month")
        if month is None:
            return True
        parsed = _parse_date(f"{month}-01")
        return _in_period(parsed, date_from, date_to)

    if isinstance(items, dict):
        return {key: value for key, value in items.items() if _in_period(key, date_from, date_to)}
    return [item for item in items if keep(item)]


class PeriodFilter(BaseModel):
    date_from: date | None = None
    date_to: date | None = None

    @property
    def active(self) -> bool:
        return self.date_from is not None or self.date_to is not None

    def rule(self) -> str:
        if not self.active:
            return "未指定时间范围，采用上游模块当前快照。"
        return (
            "状态类指标为当前快照；采购/领料等支持日期的查询与月度趋势按所选区间筛选，"
            "不同口径指标不做跨模块累加。"
        )


class Metric(BaseModel):
    key: str
    name: str
    value: Any
    unit: str = ""
    status: Literal["available", "no_data", "degraded"] = "available"
    scope: str
    source: str
    updated_at: datetime | None = None
    note: str | None = None
    detail_url: str | None = None


class Breakdown(BaseModel):
    name: str
    source: str
    scope: str
    items: list[dict[str, Any]] = Field(default_factory=list)
    note: str | None = None


class SourceRecord(BaseModel):
    module: str
    record_type: str
    record_id: str = "暂无数据"
    code: str = ""
    name: str = ""
    status: str = ""
    occurred_at: str | None = None
    link: str
    summary: str = ""


class RiskAlert(BaseModel):
    dedupe_key: str
    module: str
    module_label: str
    source: str
    category: str
    record_id: str = "暂无数据"
    record_code: str = ""
    title: str
    level: Literal["low", "medium", "high", "critical"]
    occurred_at: str | None = None
    handling_status: str
    link: str
    detail: str = ""


class SectionReport(BaseModel):
    key: str
    title: str
    generated_at: datetime
    period: PeriodFilter
    period_rule: str = ""
    status: Literal["ok", "partial", "unavailable"] = "ok"
    degraded_modules: list[str] = Field(default_factory=list)
    metrics: list[Metric] = Field(default_factory=list)
    breakdowns: list[Breakdown] = Field(default_factory=list)
    records: list[SourceRecord] = Field(default_factory=list)
    alerts: list[RiskAlert] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ReportingRepository(Protocol):
    def repository(self, module: str) -> Any:
        """按模块名返回只读上游 Repository；未接入时返回 None。"""
        ...


class InMemoryReportingRepository:
    """把现有 InMemory Repository 按模块名装配成只读查询入口，不持有业务数据。"""

    def __init__(self, repositories: dict[str, Any]) -> None:
        self._repositories = repositories

    def repository(self, module: str) -> Any:
        return self._repositories.get(module)


class AppStateReportingRepository(InMemoryReportingRepository):
    def __init__(self, app_state: Any) -> None:
        mapping = {
            "projects": "project_repository",
            "wbs": "task_repository",
            "schedule": "schedule_repository",
            "cost": "cost_repository",
            "procurement": "procurement_repository",
            "materials": "materials_repository",
            "logistics": "logistics_repository",
            "quality": "quality_repository",
            "safety": "safety_repository",
            "equipment": "equipment_repository",
            "labor": "labor_repository",
            "subcontract": "subcontract_repository",
            "document": "document_repository",
            "change": "change_repository",
            "settlement": "settlement_repository",
        }
        super().__init__({key: getattr(app_state, attr) for key, attr in mapping.items()})


def _new_section(key: str, title: str, period: PeriodFilter) -> SectionReport:
    return SectionReport(
        key=key,
        title=title,
        generated_at=datetime.now(UTC),
        period=period,
        period_rule=period.rule(),
        notes=[period.rule()],
    )


def _add_metric(
    report: SectionReport,
    key: str,
    name: str,
    value: Any,
    *,
    scope: str,
    source: str,
    unit: str = "",
    note: str | None = None,
    detail_url: str | None = None,
    status: str = "available",
) -> None:
    if value is None:
        value = "暂无数据"
        if status == "available":
            status = "no_data"
    report.metrics.append(
        Metric(
            key=key,
            name=name,
            value=value,
            unit=unit,
            status=status,  # type: ignore[arg-type]
            scope=scope,
            source=source,
            updated_at=report.generated_at,
            note=note,
            detail_url=detail_url,
        )
    )


def _add_breakdown(
    report: SectionReport,
    name: str,
    items: list[Any] | dict[str, Any] | None,
    *,
    source: str,
    scope: str,
    period: PeriodFilter,
    note: str | None = None,
    monthly: bool = False,
) -> None:
    if items is None:
        return
    normalized = _filter_monthly(items, period.date_from, period.date_to) if monthly else items
    payload = _payload(normalized)
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = [{"name": key, "count": value} for key, value in payload.items()]
    else:
        rows = []
    if not rows:
        return
    report.breakdowns.append(
        Breakdown(name=name, source=source, scope=scope, items=rows, note=note)
    )


def _add_record(
    report: SectionReport,
    module: str,
    record_type: str,
    record: Any,
    link: str,
    *,
    name_keys: tuple[str, ...] = ("name", "title", "material_name", "task_name"),
    date_keys: tuple[str, ...] = RECORD_DATE_KEYS,
    status_keys: tuple[str, ...] = ("status", "level", "severity", "risk_level"),
    summary: str = "",
) -> None:
    data = _as_dict(record)
    record_id = _first(data, RECORD_ID_KEYS)
    code = _first(data, RECORD_CODE_KEYS)
    name = _first(data, name_keys)
    status = _first(data, status_keys)
    occurred_at = _first(data, date_keys)
    detail = _first(data, ("message", "detail", "description", "note"))
    report.records.append(
        SourceRecord(
            module=module,
            record_type=record_type,
            record_id=str(record_id) if record_id is not None else "暂无数据",
            code=str(code) if code is not None else "暂无数据",
            name=str(name) if name is not None else "暂无数据",
            status=str(status) if status is not None else "未标注",
            occurred_at=str(occurred_at) if occurred_at is not None else "暂无数据",
            link=link,
            summary=summary or (str(detail) if detail is not None else ""),
        )
    )


def _add_alert(
    report: SectionReport,
    seen: set[str],
    *,
    module: str,
    category: str,
    record: Any,
    link: str,
    source: str,
    level: str = "medium",
    handling_status: str | None = None,
    occurred_at: Any = None,
    title: str = "",
    detail: str = "",
) -> None:
    data = _as_dict(record)
    record_id = _first(data, RECORD_ID_KEYS)
    code = _first(data, RECORD_CODE_KEYS)
    dedupe_key = f"{module}:{category}:{record_id or code or title}"
    if dedupe_key in seen:
        return
    seen.add(dedupe_key)
    when = occurred_at if occurred_at not in (None, "") else _first(data, RECORD_DATE_KEYS)
    raw_status = handling_status or _first(data, ("status", "handling_status", "level"))
    detail_value = detail or str(_first(data, ("message", "detail", "description")) or "")
    report.alerts.append(
        RiskAlert(
            module=module,
            module_label=MODULE_LABELS.get(module, module),
            source=source,
            category=category,
            record_id=str(record_id) if record_id is not None else "暂无数据",
            record_code=str(code) if code is not None else "暂无数据",
            title=title or str(_first(data, ("message", "name", "detail")) or category),
            level=LEVEL_MAP.get(str(level).lower(), "medium"),  # type: ignore[arg-type]
            occurred_at=str(when) if when not in (None, "") else "暂无数据",
            handling_status=str(raw_status) if raw_status not in (None, "") else "未标注",
            link=link,
            detail=detail_value,
            dedupe_key=dedupe_key,
        )
    )


class ReportingService:
    """跨模块只读聚合服务；所有查询均按 project_id 隔离。"""

    def __init__(self, repository: ReportingRepository) -> None:
        self._repository = repository

    def _call(
        self,
        report: SectionReport,
        module: str,
        method: str,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        try:
            repository = self._repository.repository(module)
            if repository is None:
                raise LookupError("上游模块未接入")
            function = getattr(repository, method)
            return function(*args, **kwargs)
        except Exception as exc:
            label = MODULE_LABELS.get(module, module)
            if module not in report.degraded_modules:
                report.degraded_modules.append(module)
            report.notes.append(f"{label}查询失败，已局部降级：{type(exc).__name__}")
            return None

    @staticmethod
    def _finalize(report: SectionReport) -> SectionReport:
        report.status = "partial" if report.degraded_modules else "ok"
        return report

    @staticmethod
    def _degraded(report: SectionReport, module: str) -> bool:
        """判断模块查询是否已失败（已登记为降级模块），用于区分未知与真实零值。"""
        return module in report.degraded_modules

    @staticmethod
    def _metric_failed(
        report: SectionReport, module: str, value: Any
    ) -> tuple[Any, str]:
        """查询失败时返回 (None, 'degraded')，查询成功时返回 (value, 'available')。

        避免查询失败被当作真实零值：值统一交给 _add_metric 以"暂无数据"+degraded 呈现。
        """
        if report.degraded_modules and module in report.degraded_modules:
            return None, "degraded"
        return value, "available"

    @staticmethod
    def _link(project_id: str, path: str) -> str:
        return f"/api/v1/projects/{project_id}/{path}"

    def dashboard(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("dashboard", "项目经营驾驶舱", period)
        project = self._call(report, "projects", "get", project_id)
        if project is None:
            report.status = "unavailable"
            return report
        info = _as_dict(project)
        for key, name, field in (
            ("project_code", "项目编号", "code"),
            ("project_name", "项目名称", "name"),
            ("project_status", "项目当前状态", "status"),
        ):
            _add_metric(
                report,
                key,
                name,
                info.get(field),
                scope="项目主数据当前状态",
                source="projects.get",
                detail_url=self._link(project_id, ""),
            )
        _add_breakdown(
            report,
            "项目基本信息",
            [info],
            source="projects.get",
            scope="项目主数据当前快照",
            period=period,
        )

        for builder in (
            self.progress,
            self.cost,
            self.procurement,
            self.materials,
            self.quality,
            self.safety,
            self.equipment,
            self.labor,
            self.contracts,
            self.changes,
            self.settlements,
            self.documents,
            self.alerts,
        ):
            part = builder(project_id, period)
            for note in part.notes:
                if note != period.rule():
                    report.notes.append(f"{part.title}：{note}")
            for module in part.degraded_modules:
                if module not in report.degraded_modules:
                    report.degraded_modules.append(module)
            for metric in part.metrics:
                metric.key = f"{part.key}.{metric.key}"
                metric.name = f"{part.title}·{metric.name}"
                report.metrics.append(metric)
            for group in part.breakdowns:
                group.name = f"{part.title}·{group.name}"
                report.breakdowns.append(group)
            report.records.extend(part.records)
            report.alerts.extend(part.alerts)

        logistics = self._call(report, "logistics", "overview", project_id)
        if logistics is not None:
            data = _as_dict(logistics)
            for key, name in (
                ("resource_count", "后勤资源数"),
                ("facility_count", "设施数"),
                ("pending_task_count", "待处理后勤任务数"),
                ("pending_maintenance_count", "待处理维修数"),
            ):
                _add_metric(
                    report,
                    f"logistics.{key}",
                    name,
                    data.get(key),
                    scope="后勤模块当前快照",
                    source="logistics.overview",
                    unit="项",
                    detail_url=self._link(project_id, "logistics/overview"),
                )
        return self._finalize(report)

    def progress(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("progress", "项目进度分析", period)
        progress = self._call(report, "wbs", "summary", project_id, today=period.date_to)
        stats = self._call(report, "schedule", "statistics", project_id)
        plans = self._call(report, "schedule", "list_plans", project_id)
        warnings: list[Any] = []
        for plan in plans or []:
            plan_data = _as_dict(plan)
            plan_id = plan_data.get("id")
            if plan_id is not None:
                found = self._call(report, "schedule", "warnings", project_id, str(plan_id))
                warnings.extend(found or [])
        p = _as_dict(progress)
        s = _as_dict(stats)
        url = self._link(project_id, "wbs/summary")
        for key, name, source_key in (
            ("planned_percent", "计划进度", "planned_percent"),
            ("actual_percent", "实际进度", "actual_percent"),
            ("variance", "进度偏差", "variance"),
            ("not_started", "未开始任务数", "not_started"),
            ("in_progress", "进行中任务数", "in_progress"),
            ("completed", "已完成的任务数", "completed"),
            ("lagging_count", "延期任务数", "lagging_count"),
        ):
            _add_metric(
                report,
                key,
                name,
                p.get(source_key),
                scope="WBS 任务当前快照",
                source="wbs.summary",
                unit="%" if key.endswith("percent") or key == "variance" else "项",
                detail_url=url,
            )
        for key, name, source_key in (
            ("critical_task_count", "关键线路任务数", "critical_task_count"),
            ("critical_overdue_task_count", "关键线路逾期任务数", "critical_overdue_task_count"),
            ("milestone_total", "里程碑总数", "milestone_total"),
            ("completed_milestone", "已完成里程碑数", "completed_milestone"),
        ):
            _add_metric(
                report,
                key,
                name,
                s.get(source_key),
                scope="施工计划当前快照",
                source="schedule.statistics",
                unit="项",
                detail_url=self._link(project_id, "schedule/overview"),
            )

        levels: dict[str, dict[str, Any]] = {}
        tasks = _payload(p.get("tasks") or [])
        for task in tasks if isinstance(tasks, list) else []:
            data = task if isinstance(task, dict) else {}
            level = str(data.get("level", "未标注"))
            group = levels.setdefault(
                level,
                {
                    "level": level,
                    "total": 0,
                    "completed": 0,
                    "in_progress": 0,
                    "lagging": 0,
                    "_sum": 0.0,
                },
            )
            group["total"] += 1
            if data.get("status") == "completed":
                group["completed"] += 1
            if data.get("status") == "in_progress":
                group["in_progress"] += 1
            if data.get("lagging"):
                group["lagging"] += 1
            actual = data.get("actual_percent")
            if isinstance(actual, (int, float)):
                group["_sum"] += actual
        for group in levels.values():
            total = group.pop("total")
            group["average_actual_percent"] = round(group.pop("_sum") / total, 2) if total else 0
            group["total"] = total
        _add_breakdown(
            report,
            "按 WBS 层级汇总进度",
            list(levels.values()),
            source="wbs.summary",
            scope="按任务 level 分组，实际进度取组内算术平均",
            period=period,
        )
        _add_breakdown(
            report,
            "施工计划按月统计",
            s.get("monthly_trend"),
            source="schedule.statistics",
            scope="计划任务按月份统计",
            period=period,
            monthly=True,
        )
        for task in _filter_records(
            p.get("lagging_tasks"), period.date_from, period.date_to, ("planned_end", "updated_at")
        ):
            _add_record(
                report,
                "wbs",
                "延期任务",
                task,
                self._link(project_id, "wbs/tasks"),
                name_keys=("name", "task_name"),
                date_keys=("planned_end", "updated_at"),
                summary="计划结束日期已过但未完成",
            )
        for warning in _filter_records(warnings, period.date_from, period.date_to):
            _add_record(
                report,
                "schedule",
                "进度预警",
                warning,
                self._link(project_id, "schedule/warnings"),
                name_keys=("message", "name"),
                summary="施工计划模块登记预警",
            )
        return self._finalize(report)

    def cost(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("cost", "项目成本分析", period)
        analysis = self._call(report, "cost", "analysis", project_id)
        alerts = self._call(report, "cost", "alerts", project_id)
        data = _as_dict(analysis)
        url = self._link(project_id, "cost/summary")
        rule = (
            "仅 status=confirmed 的支出计入已确认成本；draft/cancelled 不计入。"
            "合同金额为合同口径，不与实际支出直接相加。"
        )
        for key, name, field, unit in (
            ("budget_total", "预算总额", "budget_total", ""),
            ("confirmed_expense_total", "已确认成本", "confirmed_expense_total", ""),
            ("remaining_budget", "成本余额", "remaining_budget", ""),
            ("execution_rate", "成本执行率", "execution_rate", "%"),
            ("unconfirmed_expense_total", "未确认草稿支出", "unconfirmed_expense_total", ""),
            ("contract_current_total", "合同当前金额", "contract_current_total", ""),
        ):
            value = data.get(field)
            if key not in {"execution_rate"} and value is not None:
                value = _money(value)
            _add_metric(
                report,
                key,
                name,
                value,
                scope="成本模块当前快照",
                source="cost.analysis",
                unit=unit,
                note=rule if key != "unconfirmed_expense_total" else "草稿支出，不属于实际成本。",
                detail_url=url,
            )
        cost_failed = self._degraded(report, "cost")
        subjects = _payload(data.get("by_subject") or [])
        contracts = _payload(data.get("by_contract") or [])
        if cost_failed:
            over_subjects = over_contracts = None
        else:
            over_subjects = sum(
                1 for item in subjects if isinstance(item, dict) and item.get("over_budget")
            )
            over_contracts = sum(
                1 for item in contracts if isinstance(item, dict) and item.get("over_contract")
            )
        _add_metric(
            report,
            "over_budget_subject_count",
            "超预算科目数",
            over_subjects,
            scope="成本科目超预算判定",
            source="cost.analysis.by_subject",
            unit="项",
            note="成本分析查询失败，超预算科目数未知。" if cost_failed else rule,
            detail_url=self._link(project_id, "cost/analysis"),
            status="degraded" if cost_failed else "available",
        )
        _add_metric(
            report,
            "over_budget_contract_count",
            "合同超支数",
            over_contracts,
            scope="合同已确认成本与合同当前金额比较",
            source="cost.analysis.by_contract",
            unit="项",
            note="成本分析查询失败，合同超支数未知。" if cost_failed else rule,
            detail_url=self._link(project_id, "cost/analysis"),
            status="degraded" if cost_failed else "available",
        )
        _add_breakdown(
            report,
            "按成本科目汇总",
            data.get("by_subject"),
            source="cost.analysis.by_subject",
            scope=rule,
            period=period,
        )
        _add_breakdown(
            report,
            "按合同汇总",
            data.get("by_contract"),
            source="cost.analysis.by_contract",
            scope=rule,
            period=period,
        )
        _add_breakdown(
            report,
            "按月成本趋势",
            data.get("by_month"),
            source="cost.analysis.by_month",
            scope="仅 confirmed 支出计入趋势；draft 单列",
            period=period,
            monthly=True,
        )
        alert_data = _as_dict(alerts)
        _add_breakdown(
            report,
            "成本超预算预警",
            alert_data.get("alerts"),
            source="cost.alerts",
            scope="成本模块既有预警规则",
            period=period,
        )
        for item in subjects:
            if isinstance(item, dict) and item.get("over_budget"):
                _add_record(
                    report,
                    "cost",
                    "超预算科目",
                    item,
                    self._link(project_id, "cost/analysis"),
                    name_keys=("subject_name", "name"),
                    summary="科目已确认成本超过预算",
                )
        return self._finalize(report)

    def procurement(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("procurement", "采购分析", period)
        ledger = self._call(
            report,
            "procurement",
            "ledger",
            project_id,
            date_from=period.date_from,
            date_to=period.date_to,
        )
        data = _as_dict(ledger)
        totals = _as_dict(data.get("totals"))
        raw_totals = getattr(ledger, "totals", None) if ledger is not None else None
        url = self._link(project_id, "procurement/orders")
        rule = "到货验收数量只取采购台账确认数量，不与验收单据重复累计；金额均为采购模块登记口径。"
        failed = self._degraded(report, "procurement")
        for key, name, field in (
            ("request_count", "采购申请数", "request_count"),
            ("inquiry_count", "询价数", "inquiry_count"),
            ("order_count", "采购订单数", "order_count"),
            ("receipt_count", "到货单数量", "receipt_count"),
            ("accepted_quantity", "已验收数量", "accepted_quantity"),
            ("pending_quantity", "待验收数量", "pending_quantity"),
            ("rejected_quantity", "拒收数量", "rejected_quantity"),
        ):
            value, metric_status = (
                (None, "degraded") if failed else (totals.get(field), "available")
            )
            _add_metric(
                report,
                key,
                name,
                value,
                scope="采购台账按所选期间筛选",
                source="procurement.ledger",
                unit="项" if "quantity" not in key else "",
                note="采购台账查询失败，数量未知，不显示为零。" if failed else rule,
                detail_url=url,
                status=metric_status,
            )
        for key, name, field in (
            ("order_amount", "采购订单金额", "order_total"),
            ("received_amount", "已到货金额", "received_order_total"),
        ):
            amount_value = None if failed else totals.get(field)
            _add_metric(
                report,
                key,
                name,
                _money(amount_value) if amount_value is not None else None,
                scope="采购台账金额",
                source="procurement.ledger.totals",
                note="采购台账查询失败，金额未知，不显示为零。" if failed else rule,
                detail_url=url,
                status="degraded" if failed else "available",
            )
        # 未到货金额 = 订单总额 - 已到货金额（上游口径）
        if failed or raw_totals is None:
            unreceived: Any = None
        else:
            order_total = getattr(raw_totals, "order_total", None)
            received_total = getattr(raw_totals, "received_order_total", None)
            unreceived = (
                order_total - received_total
                if order_total is not None and received_total is not None
                else None
            )
        _add_metric(
            report,
            "unreceived_amount",
            "未到货金额",
            _money(unreceived) if unreceived is not None else None,
            scope="采购台账金额（订单总额减已到货）",
            source="procurement.ledger.totals",
            note="采购台账查询失败，金额未知，不显示为零。" if failed else rule,
            detail_url=url,
            status="degraded" if failed else "available",
        )
        today = period.date_to or date.today()
        terminal = {"received", "completed", "closed", "cancelled", "canceled", "rejected"}
        orders = _payload(data.get("orders") or [])
        overdue = []
        if not failed:
            for order in orders:
                if not isinstance(order, dict):
                    continue
                expected = _parse_date(
                    order.get("expected_delivery_date") or order.get("expected_on")
                )
                status = str(order.get("status", "")).lower()
                if expected is not None and expected < today and status not in terminal:
                    overdue.append(order)
        _add_metric(
            report,
            "overdue_order_count",
            "逾期订单数",
            None if failed else len(overdue),
            scope=f"预计交付日期早于 {today.isoformat()} 且未处于完结状态",
            source="procurement.ledger.orders",
            unit="项",
            note="采购台账查询失败，逾期订单数未知。" if failed else rule,
            detail_url=url,
            status="degraded" if failed else "available",
        )
        _add_breakdown(
            report,
            "按供应商采购金额",
            data.get("suppliers"),
            source="procurement.ledger.suppliers",
            scope=rule,
            period=period,
        )
        _add_breakdown(
            report,
            "按订单到货情况",
            data.get("orders"),
            source="procurement.ledger.orders",
            scope=rule,
            period=period,
        )
        for order in overdue:
            _add_record(
                report,
                "procurement",
                "逾期采购订单",
                order,
                url,
                name_keys=("supplier_name", "name"),
                date_keys=("expected_delivery_date", "expected_on"),
                summary="预计交付日期已过且订单未完结",
            )
        return self._finalize(report)

    def materials(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("materials", "物料库存分析", period)
        overview = self._call(report, "materials", "overview", project_id)
        alerts = self._call(report, "materials", "list_alerts", project_id)
        requisition = self._call(
            report,
            "materials",
            "requisition_summary",
            project_id,
            date_from=period.date_from,
            date_to=period.date_to,
        )
        receipts = self._call(report, "materials", "list_receipts", project_id)
        issues = self._call(report, "materials", "list_issues", project_id)
        transfers = self._call(report, "materials", "list_transfers", project_id)
        stocktakes = self._call(report, "materials", "list_stocktakes", project_id)
        stocks = self._call(report, "materials", "list_stocks", project_id)
        o = _as_dict(overview)
        r = _as_dict(requisition)
        url = self._link(project_id, "materials/overview")
        for key, name, field in (
            ("material_count", "物料档案数", "material_count"),
            ("warehouse_count", "仓库数", "warehouse_count"),
            ("stock_record_count", "库存记录数", "stock_count"),
            ("stock_quantity", "库存数量", "total_quantity"),
            ("available_quantity", "可用库存数量", "available_quantity"),
            ("locked_quantity", "锁定库存数量", "locked_quantity"),
            ("low_stock_count", "库存预警数", "low_stock_count"),
        ):
            _add_metric(
                report,
                key,
                name,
                o.get(field),
                scope="物料模块当前库存快照",
                source="materials.overview",
                unit="项",
                detail_url=url,
            )
        _add_metric(
            report,
            "stock_amount",
            "库存金额",
            None,
            scope="库存金额未由物料模块登记",
            source="materials.overview",
            note="暂无数据：现有物料模块未登记库存单价/金额，无法计算。",
            detail_url=url,
            status="no_data",
        )
        material_failed = self._degraded(report, "materials")
        for key, name, value in (
            ("receipt_count", "入库单数", receipts),
            ("issue_count", "出库单数", issues),
            ("transfer_count", "调拨单数", transfers),
            ("stocktake_count", "盘点单数", stocktakes),
        ):
            _add_metric(
                report,
                key,
                name,
                None if material_failed else len(value or []),
                scope="物料模块当前单据快照",
                source="materials.list_documents",
                unit="项",
                note="物料台账查询失败，单据数未知，不显示为零。" if material_failed else None,
                detail_url=url,
                status="degraded" if material_failed else "available",
            )
        for key, name, field in (
            ("requisition_total", "领料申请数", "total_requests"),
            ("requisition_completed", "已完成领料数", "completed_requests"),
            ("requisition_rejected", "已拒绝领料数", "rejected_requests"),
        ):
            _add_metric(
                report,
                key,
                name,
                r.get(field),
                scope="按所选期间筛选的领料申请",
                source="materials.requisition_summary",
                unit="项",
                detail_url=url,
            )
        alert_items = (
            _filter_records(alerts, period.date_from, period.date_to)
            if alerts is not None
            else []
        )
        overstock: int | None = 0
        shortage: int | None = 0
        if not material_failed:
            overstock = sum(1 for item in alert_items if "超储" in str(item.get("message", "")))
            shortage = sum(1 for item in alert_items if "超储" not in str(item.get("message", "")))
        else:
            overstock = shortage = None
        _add_metric(
            report,
            "shortage_alert_count",
            "库存不足预警数",
            shortage,
            scope="物料模块预警按消息分类",
            source="materials.list_alerts",
            unit="项",
            note="物料预警查询失败，数量未知。" if material_failed else None,
            detail_url=url,
            status="degraded" if material_failed else "available",
        )
        _add_metric(
            report,
            "overstock_alert_count",
            "超储预警数",
            overstock,
            scope="物料模块预警按消息分类",
            source="materials.list_alerts",
            unit="项",
            note="物料预警查询失败，数量未知。" if material_failed else None,
            detail_url=url,
            status="degraded" if material_failed else "available",
        )
        _add_breakdown(
            report,
            "库存明细",
            stocks,
            source="materials.list_stocks",
            scope="物料库存当前快照",
            period=period,
        )
        _add_breakdown(
            report,
            "领料按月统计",
            r.get("by_month"),
            source="materials.requisition_summary",
            scope="按所选期间筛选",
            period=period,
            monthly=True,
        )
        for item in alert_items:
            _add_record(
                report,
                "materials",
                "库存预警",
                item,
                self._link(project_id, "materials/alerts"),
                name_keys=("material_name", "name"),
                summary=item.get("message", ""),
            )
        return self._finalize(report)

    def quality(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("quality", "质量分析", period)
        stats = self._call(report, "quality", "statistics", project_id)
        issues = self._call(report, "quality", "list_issues", project_id, status="escalated")
        rectifications = self._call(
            report, "quality", "list_rectifications", project_id, overdue=True
        )
        s = _as_dict(stats)
        view = _as_dict(s.get("overview"))
        url = self._link(project_id, "quality/statistics")
        note = "质量问题与整改为项目内部登记，不代表法定认证或外部监管结论。"
        for key, name, field in (
            ("inspection_lots", "检验批数量", "lot_total"),
            ("qualified_lots", "合格检验批数", "lot_qualified"),
            ("unqualified_lots", "不合格检验批数", "lot_unqualified"),
            ("issue_total", "质量问题数量", "issue_total"),
            ("open_issues", "未关闭问题数", "open_issues"),
            ("escalated_issues", "升级问题数", "escalated_issues"),
            ("rectification_total", "整改总数", "rectification_total"),
            ("pending_rectification", "待整改数", "pending_rectification"),
            ("rectifying", "整改中数", "rectifying"),
            ("pending_review", "待复查数", "pending_review"),
            ("closed_issues", "已关闭问题数", "closed_issues"),
            ("overdue_rectifications", "逾期整改数", "overdue_rectifications"),
            ("acceptance_total", "验收记录数", "acceptance_total"),
            ("acceptance_qualified", "验收合格数", "acceptance_qualified"),
        ):
            _add_metric(
                report,
                key,
                name,
                view.get(field),
                scope="质量模块当前统计快照",
                source="quality.statistics.overview",
                unit="项",
                note=note,
                detail_url=url,
            )
        _add_breakdown(
            report,
            "按专业分布",
            s.get("by_specialty"),
            source="quality.statistics.by_specialty",
            scope="质量模块既有统计口径",
            period=period,
        )
        _add_breakdown(
            report,
            "按月度趋势",
            s.get("monthly_trend"),
            source="quality.statistics.monthly_trend",
            scope="按所选期间筛选",
            period=period,
            monthly=True,
        )
        for item in _filter_records(
            rectifications, period.date_from, period.date_to, ("due_on", "created_at")
        ):
            _add_record(
                report,
                "quality",
                "逾期整改",
                item,
                self._link(project_id, "quality/rectifications"),
                name_keys=("title", "name"),
                date_keys=("due_on", "created_at"),
                summary="整改超过要求完成日期",
            )
        for item in _filter_records(issues, period.date_from, period.date_to):
            _add_record(
                report,
                "quality",
                "升级质量问题",
                item,
                self._link(project_id, "quality/issues"),
                name_keys=("title", "name"),
                summary="质量模块登记为升级问题",
            )
        return self._finalize(report)

    def safety(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("safety", "安全分析", period)
        stats = self._call(report, "safety", "statistics", project_id)
        issues = self._call(report, "safety", "list_issues", project_id, status="escalated")
        rectifications = self._call(
            report, "safety", "list_rectifications", project_id, overdue=True
        )
        s = _as_dict(stats)
        view = _as_dict(s.get("overview"))
        url = self._link(project_id, "safety/statistics")
        note = "风险、隐患与事件均为项目内部登记，不代表法定认证或外部监管结论。"
        for key, name, field in (
            ("risk_total", "风险与危险源数量", "risk_total"),
            ("hazard_total", "危险源数量", "hazard_total"),
            ("hazard_active", "在控危险源数", "hazard_active"),
            ("inspection_total", "安全检查次数", "inspection_total"),
            ("issue_total", "安全隐患数量", "issue_total"),
            ("pending_rectification", "待整改隐患数", "pending_rectification"),
            ("rectifying", "整改中隐患数", "rectifying"),
            ("pending_review", "待复查隐患数", "pending_review"),
            ("closed_issues", "已关闭隐患数", "closed_issues"),
            ("overdue_rectifications", "逾期隐患数", "overdue_rectifications"),
            ("scheme_total", "专项方案数", "scheme_total"),
            ("scheme_review_pending", "待审核专项方案数", "scheme_review_pending"),
            ("event_total", "安全事件数", "event_total"),
            ("event_open", "未关闭安全事件数", "event_open"),
            ("drill_total", "应急演练数", "drill_total"),
            ("drill_completed", "已完成演练数", "drill_completed"),
        ):
            _add_metric(
                report,
                key,
                name,
                view.get(field),
                scope="安全模块当前统计快照",
                source="safety.statistics.overview",
                unit="项",
                note=note,
                detail_url=url,
            )
        _add_breakdown(
            report,
            "按风险等级",
            s.get("by_risk_level"),
            source="safety.statistics.by_risk_level",
            scope="安全模块既有风险等级口径",
            period=period,
        )
        _add_breakdown(
            report,
            "按月度趋势",
            s.get("monthly_trend"),
            source="safety.statistics.monthly_trend",
            scope="按所选期间筛选",
            period=period,
            monthly=True,
        )
        for item in _filter_records(
            rectifications, period.date_from, period.date_to, ("due_on", "created_at")
        ):
            _add_record(
                report,
                "safety",
                "逾期隐患整改",
                item,
                self._link(project_id, "safety/rectifications"),
                name_keys=("title", "name"),
                date_keys=("due_on", "created_at"),
                summary="隐患整改超过要求完成日期",
            )
        for item in _filter_records(issues, period.date_from, period.date_to):
            _add_record(
                report,
                "safety",
                "升级安全隐患",
                item,
                self._link(project_id, "safety/issues"),
                name_keys=("title", "name"),
                summary="安全模块登记为升级问题",
            )
        return self._finalize(report)

    def equipment(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("equipment", "设备分析", period)
        overview = self._call(report, "equipment", "overview", project_id)
        warnings = self._call(report, "equipment", "warnings", project_id)
        stats = self._call(report, "equipment", "statistics", project_id)
        o = _as_dict(overview)
        s = _as_dict(stats)
        url = self._link(project_id, "equipment/overview")
        note = "设备运行、维修与保养情况为项目内部登记。"
        for key, name, field in (
            ("total", "设备总数", "total"),
            ("on_site", "在场设备数", "on_site"),
            ("in_use", "在用设备数", "in_use"),
            ("idle", "闲置设备数", "idle"),
            ("fault", "故障设备数", "fault"),
            ("maintenance", "维修保养中设备数", "maintenance"),
            ("maintenance_due", "到期保养设备数", "maintenance_due"),
            ("maintenance_overdue", "逾期保养设备数", "maintenance_overdue"),
            ("pending_repair", "待修设备数", "pending_repair"),
            ("repair_count", "维修次数", "repair_count"),
            ("repair_completed", "维修完成次数", "repair_completed_count"),
        ):
            _add_metric(
                report,
                key,
                name,
                o.get(field)
                if field != "repair_completed_count"
                else s.get("repair_completed_count"),
                scope="设备模块当前统计快照",
                source="equipment.overview/statistics",
                unit="项",
                note=note,
                detail_url=url,
            )
        _add_metric(
            report,
            "total_cost",
            "设备总成本",
            _money(o.get("total_cost")) if o.get("total_cost") is not None else None,
            scope="设备成本登记口径",
            source="equipment.overview",
            unit="元",
            note="内部登记成本，非财务确认金额。",
            detail_url=url,
        )
        _add_breakdown(
            report,
            "按状态分布",
            s.get("by_status"),
            source="equipment.statistics.by_status",
            scope="设备模块既有状态口径",
            period=period,
        )
        _add_breakdown(
            report,
            "按月度成本趋势",
            s.get("by_month_cost"),
            source="equipment.statistics.by_month_cost",
            scope="按所选期间筛选",
            period=period,
            monthly=True,
        )
        _add_breakdown(
            report,
            "维修统计",
            s.get("repair_stats"),
            source="equipment.statistics.repair_stats",
            scope="设备模块既有维修口径",
            period=period,
        )
        _add_breakdown(
            report,
            "保养到期设备",
            s.get("maintenance_due"),
            source="equipment.statistics.maintenance_due",
            scope="设备模块既有保养到期口径",
            period=period,
        )
        for item in _filter_records(warnings, period.date_from, period.date_to):
            _add_record(
                report,
                "equipment",
                "设备预警",
                item,
                self._link(project_id, "equipment/warnings"),
                name_keys=("equipment_name", "message"),
                summary=item.get("message", "") if isinstance(item, dict) else "",
            )
        return self._finalize(report)

    def labor(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("labor", "劳务分析", period)
        overview = self._call(report, "labor", "overview", project_id)
        warnings = self._call(report, "labor", "warnings", project_id)
        o = _as_dict(overview)
        url = self._link(project_id, "labor/overview")
        for key, name, field in (
            ("total_persons", "劳务人员总数", "total_persons"),
            ("active_persons", "在场劳务人员", "active_persons"),
            ("team_count", "劳务班组数", "team_count"),
            ("today_attendance", "今日出勤人数", "today_attendance"),
            ("absent_count", "缺勤人数", "absent_count"),
            ("late_count", "迟到人数", "late_count"),
            ("early_leave_count", "早退人数", "early_leave_count"),
            ("cert_expiring_count", "证书即将到期人数", "cert_expiring_count"),
            ("cert_expired_count", "证书已到期人数", "cert_expired_count"),
            ("wage_pending_count", "待发工资人数", "wage_pending_count"),
        ):
            _add_metric(
                report,
                key,
                name,
                o.get(field),
                scope="劳务模块当前统计快照",
                source="labor.overview",
                unit="人",
                detail_url=url,
            )
        _add_metric(
            report,
            "wage_total",
            "工资总额",
            _money(o.get("wage_total_amount")) if o.get("wage_total_amount") is not None else None,
            scope="劳务模块工资登记口径",
            source="labor.overview",
            unit="元",
            note="内部登记工资，非银行实际到账。",
            detail_url=url,
        )
        _add_breakdown(
            report,
            "按工种分布",
            o.get("trade_distribution"),
            source="labor.overview.trade_distribution",
            scope="劳务模块既有口径",
            period=period,
        )
        _add_breakdown(
            report,
            "按班组分布",
            o.get("team_distribution"),
            source="labor.overview.team_distribution",
            scope="劳务模块既有口径",
            period=period,
        )
        _add_breakdown(
            report,
            "入场离场趋势",
            o.get("entry_exit_trend"),
            source="labor.overview.entry_exit_trend",
            scope="按所选期间筛选",
            period=period,
            monthly=True,
        )
        for item in _filter_records(warnings, period.date_from, period.date_to):
            _add_record(
                report,
                "labor",
                "劳务预警",
                item,
                self._link(project_id, "labor/warnings"),
                name_keys=("person_name", "message", "name"),
                summary=item.get("message", "") if isinstance(item, dict) else "",
            )
        return self._finalize(report)

    def contracts(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("contracts", "合同履约分析", period)
        sub = self._call(report, "subcontract", "statistics", project_id)
        cost_analysis = self._call(report, "cost", "analysis", project_id)
        s = _as_dict(sub)
        contract_summary = _as_dict(s.get("contract_summary"))
        measurement_summary = _as_dict(s.get("measurement_summary"))
        payment_summary = _as_dict(s.get("payment_summary"))
        cost_data = _as_dict(cost_analysis)
        url = self._link(project_id, "subcontract/overview")
        rule = "分包合同金额与成本模块合同口径不同，不直接相加；支付金额为内部登记，非银行到账。"
        for key, name, field in (
            ("contract_count", "分包合同数", "contract_count"),
            ("active_contract_count", "履行中分包合同数", "active_contract_count"),
            ("measurement_count", "计量单数", "measurement_count"),
            ("confirmed_quantity", "已确认工程量", "confirmed_quantity"),
            ("confirmed_amount", "已确认计量金额", "confirmed_amount"),
            ("pending_count", "待确认计量数", "pending_count"),
            ("payment_count", "支付登记数", "payment_count"),
            ("approved_payment", "已批准支付金额", "approved_amount"),
            ("unpaid_amount", "未支付金额", "unpaid_amount"),
        ):
            source_map = (
                "subcontract.statistics.contract_summary"
                if "contract" in key or key == "contract_count"
                else "subcontract.statistics.measurement_summary"
                if key
                in {"measurement_count", "confirmed_quantity", "confirmed_amount", "pending_count"}
                else "subcontract.statistics.payment_summary"
            )
            bucket = (
                contract_summary
                if "contract" in key or key == "contract_count"
                else measurement_summary
                if key
                in {"measurement_count", "confirmed_quantity", "confirmed_amount", "pending_count"}
                else payment_summary
            )
            value = bucket.get(field)
            _add_metric(
                report,
                key,
                name,
                value,
                scope="分包合同模块当前统计快照",
                source=source_map,
                unit="项" if "count" in key or "pending" in key else "",
                note=rule,
                detail_url=url,
            )
        _add_metric(
            report,
            "contract_amount",
            "分包合同金额",
            (
                _money(contract_summary.get("effective_amount"))
                if contract_summary.get("effective_amount") is not None
                else None
            ),
            scope="分包合同有效金额口径",
            source="subcontract.statistics.contract_summary",
            unit="元",
            note=rule,
            detail_url=url,
        )
        _add_metric(
            report,
            "paid_amount",
            "已支付金额",
            (
                _money(payment_summary.get("paid_amount"))
                if payment_summary.get("paid_amount") is not None
                else None
            ),
            scope="内部登记支付口径",
            source="subcontract.statistics.payment_summary",
            unit="元",
            note="内部登记支付，非银行实际到账。",
            detail_url=url,
        )
        _add_breakdown(
            report,
            "分包合同履约情况",
            s.get("contract_performance"),
            source="subcontract.statistics.contract_performance",
            scope=rule,
            period=period,
        )
        _add_breakdown(
            report,
            "分包单位履约情况",
            s.get("party_performance"),
            source="subcontract.statistics.party_performance",
            scope=rule,
            period=period,
        )
        _add_breakdown(
            report,
            "成本模块合同汇总",
            cost_data.get("by_contract"),
            source="cost.analysis.by_contract",
            scope="成本模块合同口径",
            period=period,
        )
        return self._finalize(report)

    def changes(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("changes", "变更与签证分析", period)
        stats = self._call(report, "change", "statistics", project_id)
        changes = self._call(report, "change", "list_changes", project_id)
        visits = self._call(report, "change", "list_visits", project_id)
        s = _as_dict(stats)
        visits_stats = _as_dict(s.get("visits"))
        url = self._link(project_id, "changes")
        rule = (
            "仅 approved/implemented/archived 计入批准变更；"
            "签证确认要求 approved/archived 且费用已确认。"
        )
        for key, name, field in (
            ("total", "变更总数", "total"),
            ("pending_approval", "待审批变更数", "pending_approval"),
            ("approved", "已批准变更数", "approved"),
            ("implemented", "已实施变更数", "implemented"),
            ("archived", "已归档变更数", "archived"),
            ("rejected", "已拒绝变更数", "rejected"),
            ("delay_days", "影响工期天数", "delay_days"),
            ("critical_path_count", "关键线路影响数", "critical_path_count"),
        ):
            _add_metric(
                report,
                key,
                name,
                s.get(field),
                scope="变更模块当前统计快照",
                source="change.statistics",
                unit="项"
                if "count" not in key and key != "delay_days"
                else "天"
                if key == "delay_days"
                else "项",
                note=rule,
                detail_url=url,
            )
        _add_metric(
            report,
            "approved_net_amount",
            "已批准变更净额",
            (
                _money(s.get("approved_net_amount"))
                if s.get("approved_net_amount") is not None
                else None
            ),
            scope="批准变更口径",
            source="change.statistics",
            unit="元",
            note=rule,
            detail_url=url,
        )
        _add_metric(
            report,
            "confirmed_visit_amount",
            "已确认现场签证金额",
            (
                _money(s.get("confirmed_visit_amount"))
                if s.get("confirmed_visit_amount") is not None
                else None
            ),
            scope="签证确认口径",
            source="change.statistics.visits",
            unit="元",
            note=rule,
            detail_url=url,
        )
        for key, name, field in (
            ("visit_total", "现场签证总数", "total"),
            ("visit_pending_verify", "待核实签证数", "pending_verify"),
            ("visit_pending_review", "待复核签证数", "pending_review"),
            ("visit_pending_approval", "待审批签证数", "pending_approval"),
            ("visit_approved", "已批准签证数", "approved"),
        ):
            _add_metric(
                report,
                key,
                name,
                visits_stats.get(field),
                scope="签证模块当前统计快照",
                source="change.statistics.visits",
                unit="项",
                note=rule,
                detail_url=url,
            )
        _add_breakdown(
            report,
            "按变更类型",
            s.get("by_type"),
            source="change.statistics.by_type",
            scope="变更模块既有口径",
            period=period,
        )
        _add_breakdown(
            report,
            "按月度趋势",
            s.get("by_month"),
            source="change.statistics.by_month",
            scope="按所选期间筛选",
            period=period,
            monthly=True,
        )
        for item in _filter_records(changes, period.date_from, period.date_to):
            data = item if isinstance(item, dict) else {}
            if data.get("status") in {"pending_approval", "pending", "submitted", "reviewing"}:
                _add_record(
                    report,
                    "change",
                    "待审批变更",
                    item,
                    self._link(project_id, "changes"),
                    name_keys=("title", "name"),
                    summary="变更尚未完成批准",
                )
        for item in _filter_records(visits, period.date_from, period.date_to):
            data = item if isinstance(item, dict) else {}
            if data.get("status") in {
                "pending_approval",
                "pending",
                "submitted",
                "reviewing",
                "verifying",
            }:
                _add_record(
                    report,
                    "change",
                    "待审批签证",
                    item,
                    self._link(project_id, "changes/visits"),
                    name_keys=("title", "name"),
                    summary="现场签证尚未完成批准",
                )
        return self._finalize(report)

    def settlements(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("settlements", "计量结算分析", period)
        stats = self._call(report, "settlement", "statistics", project_id)
        warnings = self._call(report, "settlement", "warnings", project_id)
        s = _as_dict(stats)
        url = self._link(project_id, "settlement/statistics")
        rule = (
            "计量确认=confirmed；批准结算=approved；支付申请与人工登记支付严格分离，"
            "人工登记支付非银行到账。"
        )
        for key, name, field in (
            ("contract_amount", "合同金额", "contract_amount"),
            ("confirmed_quantity", "已确认工程量", "cumulative_confirmed_quantity"),
            ("confirmed_amount", "已确认计量金额", "cumulative_confirmed_amount"),
            ("applied_amount", "结算申请金额", "cumulative_applied_amount"),
            ("approved_amount", "已批准结算金额", "cumulative_approved_amount"),
            ("payment_applied_amount", "支付申请金额", "cumulative_payment_applied_amount"),
            ("paid_amount", "人工登记支付金额", "cumulative_paid_amount"),
            ("unpaid_balance", "未支付余额", "unpaid_balance"),
            ("advance_balance", "预付款余额", "advance_balance"),
            ("retention_balance", "质保金余额", "retention_balance"),
            ("invoice_total", "发票登记金额", "invoice_total_amount"),
        ):
            value = s.get(field)
            _add_metric(
                report,
                key,
                name,
                _money(value) if value is not None else None,
                scope="计量结算模块当前统计快照",
                source="settlement.statistics",
                unit="元",
                note=rule if key != "paid_amount" else "人工登记支付金额，非银行实际到账。",
                detail_url=url,
            )
        for key, name, field in (
            ("measurement_count", "计量单数", "measurement_count"),
            ("settlement_count", "结算单数", "settlement_count"),
            ("payment_count", "支付登记数", "payment_count"),
            ("over_contract_item_count", "超合同清单项数", "over_contract_item_count"),
        ):
            _add_metric(
                report,
                key,
                name,
                s.get(field),
                scope="计量结算模块当前统计快照",
                source="settlement.statistics",
                unit="项",
                note=rule,
                detail_url=url,
            )
        for item in _filter_records(warnings, period.date_from, period.date_to):
            _add_record(
                report,
                "settlement",
                "结算预警",
                item,
                self._link(project_id, "settlement/warnings"),
                name_keys=("message", "name"),
                summary=item.get("detail", "") if isinstance(item, dict) else "",
            )
        return self._finalize(report)

    def documents(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("documents", "资料归档分析", period)
        stats = self._call(report, "document", "statistics", project_id)
        warnings = self._call(report, "document", "warnings", project_id)
        s = _as_dict(stats)
        url = self._link(project_id, "document/statistics")
        note = "资料状态为系统内部登记；归档完成度不代表法定归档。"
        for key, name, field in (
            ("total_documents", "资料总数", "total_documents"),
            ("pending_review", "待审核资料数", "pending_review"),
            ("pending_incoming", "待收文数", "pending_incoming"),
            ("pending_outgoing", "待发文数", "pending_outgoing"),
            ("pending_archive", "待归档资料数", "pending_archive"),
            ("overdue_borrows", "逾期借阅数", "overdue_borrows"),
            ("version_files", "版本文件数", "version_files"),
            ("archive_completeness", "归档完整率", "archive_completeness"),
        ):
            _add_metric(
                report,
                key,
                name,
                s.get(field),
                scope="资料模块当前统计快照",
                source="document.statistics",
                unit="%" if key == "archive_completeness" else "项",
                note=note,
                detail_url=url,
            )
        _add_breakdown(
            report,
            "按资料状态",
            s.get("by_status"),
            source="document.statistics.by_status",
            scope="资料模块既有口径",
            period=period,
        )
        _add_breakdown(
            report,
            "按资料类别",
            s.get("by_category"),
            source="document.statistics.by_category",
            scope="资料模块既有口径",
            period=period,
        )
        for item in _filter_records(warnings, period.date_from, period.date_to):
            _add_record(
                report,
                "document",
                "资料预警",
                item,
                self._link(project_id, "document/warnings"),
                name_keys=("message", "name"),
                summary=item.get("message", "") if isinstance(item, dict) else "",
            )
        return self._finalize(report)

    def alerts(self, project_id: str, period: PeriodFilter) -> SectionReport:
        report = _new_section("alerts", "风险预警中心", period)
        seen: set[str] = set()

        progress = self.progress(project_id, period)
        for item in progress.records:
            if item.record_type == "延期任务":
                _add_alert(
                    report,
                    seen,
                    module="wbs",
                    category="进度延期",
                    record={
                        "id": item.record_id,
                        "code": item.code,
                        "name": item.name,
                        "status": item.status,
                        "message": item.summary,
                    },
                    link=item.link,
                    source="wbs.summary",
                    level="high",
                    occurred_at=item.occurred_at,
                    handling_status="未完成",
                )

        cost_alerts = self._call(report, "cost", "alerts", project_id)
        cost_alert_items = (
            cost_alerts.get("alerts", []) if isinstance(cost_alerts, dict) else []
        )
        for item in cost_alert_items:
            data = item if isinstance(item, dict) else {}
            level = data.get("level", "warning")
            _add_alert(
                report,
                seen,
                module="cost",
                category="成本超预算",
                record=data,
                link=self._link(project_id, "cost/alerts"),
                source="cost.alerts",
                level=str(level),
                handling_status="未处理",
            )

        procurement = self.procurement(project_id, period)
        for item in procurement.records:
            if item.record_type == "逾期采购订单":
                _add_alert(
                    report,
                    seen,
                    module="procurement",
                    category="采购逾期",
                    record={
                        "id": item.record_id,
                        "code": item.code,
                        "name": item.name,
                        "status": item.status,
                        "message": item.summary,
                    },
                    link=item.link,
                    source="procurement.ledger",
                    level="medium",
                    occurred_at=item.occurred_at,
                )

        material_alerts = self._call(report, "materials", "list_alerts", project_id)
        for item in material_alerts or []:
            data = item if isinstance(item, dict) else {}
            category = "库存不足" if "超储" not in str(data.get("message", "")) else "库存超储"
            _add_alert(
                report,
                seen,
                module="materials",
                category=category,
                record=data,
                link=self._link(project_id, "materials/alerts"),
                source="materials.list_alerts",
                level=str(data.get("level", "warning")),
                handling_status=str(data.get("status", "未处理")),
            )

        quality = self.quality(project_id, period)
        for item in quality.records:
            if item.record_type == "逾期整改":
                _add_alert(
                    report,
                    seen,
                    module="quality",
                    category="质量整改逾期",
                    record={
                        "id": item.record_id,
                        "code": item.code,
                        "name": item.name,
                        "status": item.status,
                        "message": item.summary,
                    },
                    link=item.link,
                    source="quality.list_rectifications",
                    level="high",
                    occurred_at=item.occurred_at,
                    handling_status="逾期",
                )

        safety = self.safety(project_id, period)
        for item in safety.records:
            if item.record_type == "逾期隐患整改":
                _add_alert(
                    report,
                    seen,
                    module="safety",
                    category="安全隐患逾期",
                    record={
                        "id": item.record_id,
                        "code": item.code,
                        "name": item.name,
                        "status": item.status,
                        "message": item.summary,
                    },
                    link=item.link,
                    source="safety.list_rectifications",
                    level="high",
                    occurred_at=item.occurred_at,
                    handling_status="逾期",
                )

        equipment_warnings = self._call(report, "equipment", "warnings", project_id)
        for item in equipment_warnings or []:
            data = item if isinstance(item, dict) else {}
            _add_alert(
                report,
                seen,
                module="equipment",
                category="设备故障",
                record=data,
                link=self._link(project_id, "equipment/warnings"),
                source="equipment.warnings",
                level="high",
                handling_status=str(data.get("status", "未处理")),
            )

        labor_warnings = self._call(report, "labor", "warnings", project_id)
        for item in labor_warnings or []:
            data = item if isinstance(item, dict) else {}
            _add_alert(
                report,
                seen,
                module="labor",
                category="劳务证书到期",
                record=data,
                link=self._link(project_id, "labor/warnings"),
                source="labor.warnings",
                level="medium",
                handling_status=str(data.get("status", "未处理")),
            )

        sub_warnings = self._call(report, "subcontract", "warnings", project_id)
        for item in sub_warnings or []:
            data = item if isinstance(item, dict) else {}
            _add_alert(
                report,
                seen,
                module="subcontract",
                category="合同履约风险",
                record=data,
                link=self._link(project_id, "subcontract/warnings"),
                source="subcontract.warnings",
                level="medium",
                handling_status=str(data.get("status", "未处理")),
            )

        change = self.changes(project_id, period)
        for item in change.records:
            if item.record_type == "待审批变更":
                _add_alert(
                    report,
                    seen,
                    module="change",
                    category="变更待审批",
                    record={
                        "id": item.record_id,
                        "code": item.code,
                        "name": item.name,
                        "status": item.status,
                        "message": item.summary,
                    },
                    link=item.link,
                    source="change.list_changes",
                    level="medium",
                    occurred_at=item.occurred_at,
                    handling_status="待审批",
                )
            if item.record_type == "待审批签证":
                _add_alert(
                    report,
                    seen,
                    module="change",
                    category="签证待审批",
                    record={
                        "id": item.record_id,
                        "code": item.code,
                        "name": item.name,
                        "status": item.status,
                        "message": item.summary,
                    },
                    link=item.link,
                    source="change.list_visits",
                    level="medium",
                    occurred_at=item.occurred_at,
                    handling_status="待审批",
                )

        settlements = self.settlements(project_id, period)
        for item in settlements.records:
            if item.record_type == "结算预警":
                _add_alert(
                    report,
                    seen,
                    module="settlement",
                    category="结算待审核",
                    record={
                        "id": item.record_id,
                        "code": item.code,
                        "name": item.name,
                        "status": item.status,
                        "message": item.summary,
                    },
                    link=item.link,
                    source="settlement.warnings",
                    level="medium",
                    occurred_at=item.occurred_at,
                )

        documents = self.documents(project_id, period)
        for doc_record in documents.records:
            if doc_record.record_type == "资料预警":
                _add_alert(
                    report,
                    seen,
                    module="document",
                    category="资料归档缺失",
                    record={
                        "id": doc_record.record_id,
                        "code": doc_record.code,
                        "name": doc_record.name,
                        "status": doc_record.status,
                        "message": doc_record.summary,
                    },
                    link=doc_record.link,
                    source="document.warnings",
                    level="medium",
                    occurred_at=doc_record.occurred_at,
                )

        for sched_item in _filter_records(
            self._call(report, "schedule", "warnings", project_id) or [],
            period.date_from,
            period.date_to,
        ):
            data = sched_item if isinstance(sched_item, dict) else {}
            _add_alert(
                report,
                seen,
                module="schedule",
                category="进度预警",
                record=data,
                link=self._link(project_id, "schedule/warnings"),
                source="schedule.warnings",
                level="medium",
                handling_status=str(data.get("status", "未处理")),
            )

        report.alerts.sort(
            key=lambda alert: (
                alert.level != "critical",
                alert.level != "high",
                alert.occurred_at or "",
            )
        )
        return self._finalize(report)
