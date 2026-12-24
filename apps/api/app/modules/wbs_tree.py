"""WBS 任务层级归一化与循环检测（P1-INTEGRATION-022 建立，P1-INTEGRATION-023 复用）。

人工费成本树形汇总（022）与项目实际成本综合树（023）必须使用同一套层级规则，避免维护
两套互相偏离的循环检测算法：

* 父指针归一化：父任务 ID 不属于本项目任务集合（跨项目或悬空）时按顶层任务处理，
  不猜测、不跨项目混合；
* 全量循环检测：三色 DFS 覆盖任务集合中的每个连通分量，包括没有顶层入口的独立循环链，
  以及自引用、两节点互引等结构；发现循环统一抛出 ``BusinessRuleError``；
* 子节点索引：按 ``(level, order_index, code)`` 稳定排序，保证多次查询结果一致。

本模块只读、无状态，不写任何仓储。
"""

from __future__ import annotations

from collections.abc import Iterable

from app.core.exceptions import BusinessRuleError
from app.modules.wbs import WbsTask

REASON_TREE_CYCLE = "WBS 任务层级存在循环引用，无法计算 WBS 成本树形汇总"


def _reject_cycles(parents: dict[str, str | None]) -> None:
    """对本项目全部任务的父指针关系做三色 DFS 循环检测，覆盖每个连通分量。

    父指针已归一化（跨项目或悬空父 ID 视为 None，即顶层任务），因此只需沿 parent 方向
    逐链上溯：链路上遇到当前遍历栈内的节点即为循环（含自引用），整体 O(n)。
    没有顶层入口的独立循环链同样会被检测到，不会被当作无后代任务返回。
    """
    # 0=未访问 1=当前链路上 2=已确认可达顶层
    state: dict[str, int] = {}

    def resolve(task_id: str) -> None:
        chain: list[str] = []
        current: str | None = task_id
        while current is not None and state.get(current, 0) == 0:
            state[current] = 1
            chain.append(current)
            current = parents.get(current)
        if current is not None and state.get(current) == 1:
            raise BusinessRuleError(REASON_TREE_CYCLE)
        for node in chain:
            state[node] = 2

    for task_id in parents:
        if state.get(task_id, 0) == 0:
            resolve(task_id)


def wbs_hierarchy(
    tasks: Iterable[WbsTask],
) -> tuple[list[WbsTask], dict[str, str | None], dict[str | None, list[WbsTask]]]:
    """归一化本项目任务层级并做全量循环检测。

    返回 ``(有序任务列表, 归一化父指针, 按父 ID 分组的子节点索引)``；子节点索引中
    ``None`` 键存放顶层任务。层级关系异常（循环）时直接抛出业务错误，调用方不得
    吞掉异常或强行按顶层节点返回。
    """
    ordered = sorted(tasks, key=lambda task: (task.level, task.order_index, task.code))
    known = {task.id for task in ordered}
    normalized: dict[str, str | None] = {}
    by_parent: dict[str | None, list[WbsTask]] = {}
    for task in ordered:
        parent = task.parent_id if task.parent_id in known else None
        normalized[task.id] = parent
        by_parent.setdefault(parent, []).append(task)
    _reject_cycles(normalized)
    return ordered, normalized, by_parent
