/** 安全总览、安全统计、安全档案分区。全部数值来自后端计算，前端不构造业务数据。 */

"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { listSafetyArchive, type SafetyArchiveEntry } from "@/lib/api-client";

import {
  ARCHIVE_KINDS,
  DetailPanel,
  DetailRow,
  StatCard,
  formatRate,
  sectionError,
  type DataSectionProps,
} from "./types";

export function SafetyOverviewSection({ projectId, data, loading, run, onRetry }: DataSectionProps) {
  const overview = data.overview;
  if (loading && !overview) {
    return <p className="text-sm text-muted-foreground">正在加载安全总览…</p>;
  }
  if (!overview) {
    return (
      <div className="space-y-2 rounded-lg border p-4 text-sm">
        <p>暂未获取到安全总览数据。</p>
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          重新加载
        </Button>
      </div>
    );
  }

  const tiles: { label: string; value: string }[] = [
    { label: "安全风险总数", value: String(overview.risk_total) },
    { label: "重大风险", value: String(overview.risk_by_level.critical ?? 0) },
    { label: "高风险", value: String(overview.risk_by_level.high ?? 0) },
    { label: "待评估风险", value: String(overview.risk_pending_assessment) },
    { label: "已管控风险", value: String(overview.risk_controlled) },
    { label: "危险源总数", value: String(overview.hazard_total) },
    { label: "管控中危险源", value: String(overview.hazard_active) },
    { label: "安全检查次数", value: String(overview.inspection_total) },
    { label: "检查合格率", value: formatRate(overview.inspection_rate) },
    { label: "安全隐患总数", value: String(overview.issue_total) },
    { label: "未关闭隐患", value: String(overview.issue_total - overview.closed_issues) },
    { label: "已升级隐患", value: String(overview.escalated_issues) },
    { label: "待整改", value: String(overview.pending_rectification) },
    { label: "整改中", value: String(overview.rectifying) },
    { label: "待复查", value: String(overview.pending_review) },
    { label: "已关闭隐患", value: String(overview.closed_issues) },
    { label: "逾期整改", value: String(overview.overdue_rectifications) },
    { label: "整改完成率", value: formatRate(overview.rectification_rate) },
    { label: "复查次数", value: String(overview.review_total) },
    { label: "复查通过率", value: formatRate(overview.review_pass_rate) },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">数据截止：{overview.as_of}</p>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={loading}
          onClick={() =>
            void run(async () => {
              onRetry();
            }, "安全总览已刷新")
          }
        >
          {loading ? "刷新中…" : "刷新总览"}
        </Button>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {tiles.map((tile) => (
          <StatCard key={tile.label} label={tile.label} value={tile.value} />
        ))}
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        <div className="rounded-lg border p-3">
          <h3 className="mb-2 font-medium">专项施工方案与监测</h3>
          <ul className="space-y-1 text-sm">
            <li>方案总数：{overview.scheme_total}</li>
            <li>待内部审查：{overview.scheme_review_pending}</li>
            <li>监测项目：{overview.monitoring_total}</li>
            <li>预警中：{overview.monitoring_warning}</li>
            <li>报警中：{overview.monitoring_alarm}</li>
            <li>异常读数：{overview.monitoring_anomalies}</li>
          </ul>
        </div>
        <div className="rounded-lg border p-3">
          <h3 className="mb-2 font-medium">教育培训与演练</h3>
          <ul className="space-y-1 text-sm">
            <li>培训场次：{overview.training_total}</li>
            <li>培训人次：{overview.training_participants}</li>
            <li>演练场次：{overview.drill_total}</li>
            <li>已完成演练：{overview.drill_completed}</li>
          </ul>
        </div>
        <div className="rounded-lg border p-3">
          <h3 className="mb-2 font-medium">安全检查与事件</h3>
          <ul className="space-y-1 text-sm">
            <li>检查合格：{overview.inspection_qualified}</li>
            <li>检查不合格：{overview.inspection_unqualified}</li>
            <li>安全事件总数：{overview.event_total}</li>
            <li>未关闭事件：{overview.event_open}</li>
          </ul>
        </div>
      </div>
      <p className="text-xs text-muted-foreground">
        全部指标由后端按当前项目实时计算；演示环境使用进程内存存储，服务重启后数据清空。
        项目编号：{projectId}
      </p>
    </div>
  );
}

export function SafetyStatisticsSection({
  data,
  loading,
  month,
  onMonthChange,
  onRetry,
}: DataSectionProps & { month: string; onMonthChange: (value: string) => void }) {
  const statistics = data.statistics;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">统计月份</span>
          <input
            aria-label="统计月份"
            type="month"
            className="rounded border px-2 py-1"
            value={month}
            onChange={(event) => onMonthChange(event.target.value)}
          />
        </label>
        <Button type="button" variant="outline" size="sm" disabled={loading} onClick={onRetry}>
          {loading ? "加载中…" : "应用筛选"}
        </Button>
        <span className="text-xs text-muted-foreground">月份格式 YYYY-MM，留空表示全部月份。</span>
      </div>
      {!statistics ? (
        <p className="text-sm text-muted-foreground">暂无统计数据。</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard label="安全风险总数" value={String(statistics.overview.risk_total)} />
            <StatCard label="安全隐患总数" value={String(statistics.overview.issue_total)} />
            <StatCard
              label="逾期整改"
              value={String(statistics.overview.overdue_rectifications)}
            />
            <StatCard
              label="复查通过率"
              value={formatRate(statistics.overview.review_pass_rate)}
            />
          </div>

          <div className="overflow-x-auto rounded-lg border">
            <table aria-label="按风险等级统计" className="w-full text-sm">
              <thead className="bg-muted text-left">
                <tr>
                  <th className="p-2">风险等级</th>
                  <th className="p-2">风险数</th>
                  <th className="p-2">危险源</th>
                  <th className="p-2">隐患</th>
                </tr>
              </thead>
              <tbody>
                {statistics.by_risk_level.map((row) => (
                  <tr key={row.key} className="border-t">
                    <td className="p-2">{row.label || row.key}</td>
                    <td className="p-2">{row.risks}</td>
                    <td className="p-2">{row.hazards}</td>
                    <td className="p-2">{row.issues}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div className="overflow-x-auto rounded-lg border">
              <table aria-label="按区域统计" className="w-full text-sm">
                <thead className="bg-muted text-left">
                  <tr>
                    <th className="p-2">区域</th>
                    <th className="p-2">检查</th>
                    <th className="p-2">隐患</th>
                    <th className="p-2">未关闭</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.by_area.map((row) => (
                    <tr key={row.key} className="border-t">
                      <td className="p-2">{row.key}</td>
                      <td className="p-2">{row.inspections}</td>
                      <td className="p-2">{row.issues}</td>
                      <td className="p-2">{row.open_issues}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="overflow-x-auto rounded-lg border">
              <table aria-label="按责任单位统计" className="w-full text-sm">
                <thead className="bg-muted text-left">
                  <tr>
                    <th className="p-2">责任单位</th>
                    <th className="p-2">隐患</th>
                    <th className="p-2">已关闭</th>
                    <th className="p-2">整改任务</th>
                    <th className="p-2">逾期</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.by_responsible_unit.map((row) => (
                    <tr key={row.key} className="border-t">
                      <td className="p-2">{row.key}</td>
                      <td className="p-2">{row.issues}</td>
                      <td className="p-2">{row.closed_issues}</td>
                      <td className="p-2">{row.rectifications}</td>
                      <td className="p-2">{row.overdue}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div className="overflow-x-auto rounded-lg border">
              <table aria-label="按危险源统计" className="w-full text-sm">
                <thead className="bg-muted text-left">
                  <tr>
                    <th className="p-2">危险源</th>
                    <th className="p-2">检查</th>
                    <th className="p-2">隐患</th>
                    <th className="p-2">未关闭</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.by_hazard.map((row) => (
                    <tr key={row.hazard_id} className="border-t">
                      <td className="p-2">
                        {row.hazard_code} {row.hazard_name}
                      </td>
                      <td className="p-2">{row.inspections}</td>
                      <td className="p-2">{row.issues}</td>
                      <td className="p-2">{row.open_issues}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="overflow-x-auto rounded-lg border">
              <table aria-label="按培训类型统计" className="w-full text-sm">
                <thead className="bg-muted text-left">
                  <tr>
                    <th className="p-2">培训类型</th>
                    <th className="p-2">场次</th>
                    <th className="p-2">人次</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.by_training_type.map((row) => (
                    <tr key={row.key} className="border-t">
                      <td className="p-2">{row.label || row.key}</td>
                      <td className="p-2">{row.sessions}</td>
                      <td className="p-2">{row.participants}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="overflow-x-auto rounded-lg border">
            <table aria-label="安全隐患月度趋势" className="w-full text-sm">
              <thead className="bg-muted text-left">
                <tr>
                  <th className="p-2">月份</th>
                  <th className="p-2">新增风险</th>
                  <th className="p-2">新增隐患</th>
                  <th className="p-2">关闭隐患</th>
                  <th className="p-2">检查次数</th>
                </tr>
              </thead>
              <tbody>
                {statistics.monthly_trend.map((row) => (
                  <tr key={row.month} className="border-t">
                    <td className="p-2">{row.month}</td>
                    <td className="p-2">{row.risks}</td>
                    <td className="p-2">{row.issues}</td>
                    <td className="p-2">{row.closed_issues}</td>
                    <td className="p-2">{row.inspections}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-lg border p-3 text-sm">
              <h3 className="mb-2 font-medium">按检查类型分布</h3>
              <ul className="space-y-1">
                {Object.entries(statistics.inspection_by_type).map(([key, value]) => (
                  <li key={key}>
                    {key}：{value}
                  </li>
                ))}
              </ul>
              <h3 className="mb-2 mt-3 font-medium">按隐患等级分布</h3>
              <ul className="space-y-1">
                {Object.entries(statistics.issue_by_severity).map(([key, value]) => (
                  <li key={key}>
                    {key}：{value}
                  </li>
                ))}
              </ul>
              <h3 className="mb-2 mt-3 font-medium">按事件类型分布</h3>
              <ul className="space-y-1">
                {Object.entries(statistics.event_by_type).map(([key, value]) => (
                  <li key={key}>
                    {key}：{value}
                  </li>
                ))}
              </ul>
            </div>
            <div className="overflow-x-auto rounded-lg border">
              <table aria-label="监测预警统计" className="w-full text-sm">
                <thead className="bg-muted text-left">
                  <tr>
                    <th className="p-2">监测项目</th>
                    <th className="p-2">状态</th>
                    <th className="p-2">预警</th>
                    <th className="p-2">报警</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.monitoring_warnings.map((row) => (
                    <tr key={row.monitoring_id} className="border-t">
                      <td className="p-2">
                        {row.monitoring_code} {row.name}
                      </td>
                      <td className="p-2">{row.status}</td>
                      <td className="p-2">{row.warnings}</td>
                      <td className="p-2">{row.alarms}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export function SafetyArchiveSection({ projectId, loading, onRetry }: DataSectionProps) {
  const [kind, setKind] = useState("");
  const [keyword, setKeyword] = useState("");
  const [entries, setEntries] = useState<SafetyArchiveEntry[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [searching, setSearching] = useState(false);
  const [selected, setSelected] = useState<SafetyArchiveEntry | null>(null);

  async function search() {
    setSearching(true);
    setError(null);
    try {
      const response = await listSafetyArchive(projectId, {
        kind: kind || undefined,
        keyword: keyword || undefined,
      });
      setEntries(response.data);
    } catch (cause) {
      setError(cause);
      setEntries(null);
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">档案类型</span>
          <select
            aria-label="档案类型"
            className="rounded border px-2 py-1 text-sm"
            value={kind}
            onChange={(event) => setKind(event.target.value)}
          >
            {ARCHIVE_KINDS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">关键字</span>
          <input
            aria-label="档案关键字"
            className="rounded border px-2 py-1 text-sm"
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
        </label>
        <Button
          type="button"
          size="sm"
          disabled={searching || loading}
          onClick={() => void search()}
        >
          {searching ? "查询中…" : "查询档案"}
        </Button>
        <Button type="button" variant="outline" size="sm" disabled={loading} onClick={onRetry}>
          重新加载
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        安全档案汇总全部安全台账记录，仅用于内部检索；不替代法定安全资料归档与事故报告。
      </p>
      {error ? sectionError(error, () => void search()) : null}
      {entries === null ? (
        <p className="text-sm text-muted-foreground">点击“查询档案”加载记录。</p>
      ) : entries.length === 0 ? (
        <p className="text-sm text-muted-foreground">没有符合条件的档案记录。</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="安全档案" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">类型</th>
                <th className="p-2">编号</th>
                <th className="p-2">标题</th>
                <th className="p-2">状态</th>
                <th className="p-2">发生日期</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={`${entry.kind}-${entry.id}`} className="border-t">
                  <td className="p-2">
                    {ARCHIVE_KINDS.find((item) => item.value === entry.kind)?.label ?? entry.kind}
                  </td>
                  <td className="p-2">{entry.code}</td>
                  <td className="p-2">{entry.title}</td>
                  <td className="p-2">{entry.status}</td>
                  <td className="p-2">{entry.occurred_on}</td>
                  <td className="p-2">
                    <button
                      type="button"
                      className="underline"
                      onClick={() => setSelected(entry)}
                    >
                      查看
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {selected ? (
        <DetailPanel title={`档案详情 · ${selected.code}`} onClose={() => setSelected(null)}>
          <DetailRow label="类型">
            {ARCHIVE_KINDS.find((item) => item.value === selected.kind)?.label ?? selected.kind}
          </DetailRow>
          <DetailRow label="标题">{selected.title}</DetailRow>
          <DetailRow label="状态">{selected.status}</DetailRow>
          <DetailRow label="区域">{selected.area || "-"}</DetailRow>
          <DetailRow label="责任单位">{selected.responsible_unit || "-"}</DetailRow>
          <DetailRow label="关联危险源">{selected.hazard_id ?? "-"}</DetailRow>
          <pre className="overflow-x-auto rounded bg-muted p-2 text-xs">
            {JSON.stringify(selected.detail, null, 2)}
          </pre>
        </DetailPanel>
      ) : null}
    </div>
  );
}
