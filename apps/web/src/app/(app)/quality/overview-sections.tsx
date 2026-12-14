/** 质量管理总览、质量统计、质量档案分区。统计值全部来自后端计算。 */

"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  listQualityArchive,
  type QualityArchiveEntry,
} from "@/lib/api-client";

import { StatCard, type SectionProps } from "./types";

function formatRate(value: number | undefined) {
  if (value === undefined || value === null) {
    return "-";
  }
  return `${value.toFixed(2)}%`;
}

export function QualityOverviewSection({
  projectId,
  data,
  loading,
  run,
  onRetry,
}: SectionProps & { data: import("./types").QualityData }) {
  const overview = data.overview;
  if (loading && !overview) {
    return <p className="text-sm text-muted-foreground">正在加载质量管理总览…</p>;
  }
  if (!overview) {
    return (
      <div className="space-y-2 rounded-lg border p-4 text-sm">
        <p>暂未获取到质量总览数据。</p>
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          重新加载
        </Button>
      </div>
    );
  }

  const tiles: { label: string; value: string }[] = [
    { label: "检验批总数", value: String(overview.lot_total) },
    { label: "合格检验批", value: String(overview.lot_qualified) },
    { label: "不合格检验批", value: String(overview.lot_unqualified) },
    { label: "检查次数", value: String(overview.check_count) },
    { label: "质量问题总数", value: String(overview.issue_total) },
    { label: "待整改", value: String(overview.pending_rectification) },
    { label: "整改中", value: String(overview.rectifying) },
    { label: "待复查", value: String(overview.pending_review) },
    { label: "已关闭问题", value: String(overview.closed_issues) },
    { label: "逾期整改", value: String(overview.overdue_rectifications) },
    { label: "整改完成率", value: formatRate(overview.rectification_rate) },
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
            }, "质量总览已刷新")
          }
        >
          {loading ? "刷新中…" : "刷新总览"}
        </Button>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {tiles.map((tile) => (
          <StatCard key={tile.label} label={tile.label} value={tile.value} />
        ))}
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-lg border p-3">
          <h3 className="mb-2 font-medium">材料与验收</h3>
          <ul className="space-y-1 text-sm">
            <li>材料进场检查：{overview.material_check_total}</li>
            <li>材料不合格：{overview.material_unqualified}</li>
            <li>工程验收记录：{overview.acceptance_total}</li>
            <li>验收合格：{overview.acceptance_qualified}</li>
          </ul>
        </div>
        <div className="rounded-lg border p-3">
          <h3 className="mb-2 font-medium">问题与升级</h3>
          <ul className="space-y-1 text-sm">
            <li>未关闭问题：{overview.open_issues}</li>
            <li>已升级问题：{overview.escalated_issues}</li>
            <li>整改任务总数：{overview.rectification_total}</li>
            <li>整改通过：{overview.rectification_passed}</li>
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

export function QualityStatisticsSection({
  data,
  loading,
  month,
  onMonthChange,
  onRetry,
}: SectionProps & { data: import("./types").QualityData; month: string; onMonthChange: (value: string) => void }) {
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
            <StatCard label="检验批总数" value={String(statistics.overview.lot_total)} />
            <StatCard label="质量问题总数" value={String(statistics.overview.issue_total)} />
            <StatCard label="逾期整改" value={String(statistics.overview.overdue_rectifications)} />
            <StatCard label="复查通过率" value={formatRate(statistics.overview.review_pass_rate)} />
          </div>

          <div className="overflow-x-auto rounded-lg border">
            <table aria-label="按专业统计" className="w-full text-sm">
              <thead className="bg-muted text-left">
                <tr>
                  <th className="p-2">专业</th>
                  <th className="p-2">检验批</th>
                  <th className="p-2">合格</th>
                  <th className="p-2">不合格</th>
                  <th className="p-2">问题</th>
                  <th className="p-2">已关闭</th>
                </tr>
              </thead>
              <tbody>
                {statistics.by_specialty.map((row) => (
                  <tr key={row.key} className="border-t">
                    <td className="p-2">{row.label || row.key}</td>
                    <td className="p-2">{row.lots}</td>
                    <td className="p-2">{row.qualified_lots}</td>
                    <td className="p-2">{row.unqualified_lots}</td>
                    <td className="p-2">{row.issues}</td>
                    <td className="p-2">{row.closed_issues}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div className="overflow-x-auto rounded-lg border">
              <table aria-label="按施工部位统计" className="w-full text-sm">
                <thead className="bg-muted text-left">
                  <tr>
                    <th className="p-2">施工部位</th>
                    <th className="p-2">检验批</th>
                    <th className="p-2">问题</th>
                    <th className="p-2">未关闭</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.by_location.map((row) => (
                    <tr key={row.key} className="border-t">
                      <td className="p-2">{row.key}</td>
                      <td className="p-2">{row.lots}</td>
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
                    <th className="p-2">问题</th>
                    <th className="p-2">已关闭</th>
                    <th className="p-2">逾期</th>
                    <th className="p-2">整改任务</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.by_responsible_unit.map((row) => (
                    <tr key={row.key} className="border-t">
                      <td className="p-2">{row.key}</td>
                      <td className="p-2">{row.issues}</td>
                      <td className="p-2">{row.closed_issues}</td>
                      <td className="p-2">{row.overdue}</td>
                      <td className="p-2">{row.rectifications}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="overflow-x-auto rounded-lg border">
            <table aria-label="质量问题月度趋势" className="w-full text-sm">
              <thead className="bg-muted text-left">
                <tr>
                  <th className="p-2">月份</th>
                  <th className="p-2">新增问题</th>
                  <th className="p-2">关闭问题</th>
                  <th className="p-2">严重问题</th>
                </tr>
              </thead>
              <tbody>
                {statistics.monthly_trend.map((row) => (
                  <tr key={row.month} className="border-t">
                    <td className="p-2">{row.month}</td>
                    <td className="p-2">{row.issues}</td>
                    <td className="p-2">{row.closed_issues}</td>
                    <td className="p-2">{row.severe_issues}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

const ARCHIVE_ENTITIES = [
  { value: "", label: "全部" },
  { value: "standard", label: "质量标准" },
  { value: "lot", label: "检验批" },
  { value: "check", label: "质量检查" },
  { value: "issue", label: "质量问题" },
  { value: "rectification", label: "整改" },
  { value: "review", label: "复查" },
  { value: "material_check", label: "材料检查" },
  { value: "acceptance", label: "工程验收" },
];

export function QualityArchiveSection({
  projectId,
  loading,
  run,
  onRefresh,
}: SectionProps & { onRefresh: () => void }) {
  const [entity, setEntity] = useState("");
  const [entries, setEntries] = useState<QualityArchiveEntry[] | null>(null);
  const [search, setSearch] = useState("");

  const load = () =>
    run(async () => {
      const response = await listQualityArchive(projectId, {
        entity: entity || undefined,
        search: search || undefined,
        limit: 100,
      });
      setEntries(response.data);
    }, "质量档案已更新");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="mr-2 text-muted-foreground">档案类型</span>
          <select
            aria-label="档案类型"
            className="rounded border px-2 py-1"
            value={entity}
            onChange={(event) => setEntity(event.target.value)}
          >
            {ARCHIVE_ENTITIES.map((item) => (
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
            className="rounded border px-2 py-1"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="编号或标题"
          />
        </label>
        <Button type="button" size="sm" disabled={loading} onClick={() => void load()}>
          {loading ? "查询中…" : "查询档案"}
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={onRefresh}>
          刷新全部数据
        </Button>
      </div>
      {entries === null ? (
        <p className="text-sm text-muted-foreground">点击「查询档案」加载质量档案记录。</p>
      ) : entries.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前筛选条件下没有质量档案记录。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="质量档案列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">类型</th>
                <th className="p-2">编号</th>
                <th className="p-2">标题</th>
                <th className="p-2">状态</th>
                <th className="p-2">发生时间</th>
                <th className="p-2">说明</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={`${entry.entity}-${entry.entity_id}`} className="border-t">
                  <td className="p-2">{entry.entity}</td>
                  <td className="p-2">{entry.code}</td>
                  <td className="p-2">{entry.title}</td>
                  <td className="p-2">{entry.status}</td>
                  <td className="p-2">{entry.happened_at}</td>
                  <td className="p-2">{entry.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
