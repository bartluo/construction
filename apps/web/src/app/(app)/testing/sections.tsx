/** 工程试验与检测管理前端分区。
 * 检测结果等数字字段后端返回字符串（DecimalText），前端只展示、不计算；表单输入以字符串提交。
 * 本模块不替代第三方检测机构；检测机构资质仅记录用户提供信息，不自动声称已完成官方核验。
 * 检测结果必须由用户录入或来自委托机构，不得编造；未录入报告不得视为合格。
 */

"use client";

import type { ComponentType, FormEvent, ReactNode } from "react";
import { cloneElement, isValidElement, useEffect, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { FormField, formFieldInputClassName } from "@/components/ui/form-field";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";

/** 自动生成唯一 id 的表单字段包装，避免重复输入 FormField id。 */
function Field({
  label,
  required,
  children,
  className,
}: {
  label: string;
  required?: boolean;
  children: ReactNode;
  className?: string;
}) {
  const id = useId();
  const control = isValidElement<{ id?: string }>(children)
    ? cloneElement(children, { id })
    : children;
  return (
    <FormField id={id} label={label} required={required} className={className}>
      {control}
    </FormField>
  );
}
import {
  advanceOrder,
  advanceSample,
  cancelTestingPlan,
  closeNonconformity,
  createCategory,
  createNonconformity,
  createOrder,
  createReport,
  createSample,
  createStandard,
  createTestingPlan,
  listCategories,
  listNonconformities,
  listOrders,
  listReports,
  listSamples,
  listStandards,
  listTestingPlans,
  startRecheck,
  updateNonconformity,
  type Nonconformity,
  type OrderStatus,
  type ReportConclusion,
  type Sample,
  type SampleStatus,
  type StandardCategory,
  type SubmitOrder,
  type SubmitOrderInput,
  type TestReport,
  type TestStandard,
  type TestingListQuery,
  type TestingPlan,
  type TestingStatistics,
} from "@/lib/testing-api";
import { listQualityIssues, type QualityIssue } from "@/lib/api-client";

export const TESTING_SECTIONS = [
  "试验检测总览",
  "检测计划",
  "检测项目与标准",
  "取样管理",
  "送检委托",
  "检测过程跟踪",
  "检测报告",
  "检测结果登记",
  "不合格检测处理",
  "复检与闭环",
  "检测档案",
  "统计分析",
] as const;

export type TestingSection = (typeof TESTING_SECTIONS)[number];
export type Runner = (task: () => Promise<unknown>) => Promise<void>;

export interface TestingListData {
  items: TestingPlan[];
  page: {
    total: number;
    page: number;
    limit: number;
    total_pages: number;
    has_more: boolean;
    next_cursor: string | null;
  };
}

export interface SectionProps {
  projectId: string;
  list: TestingListData;
  statistics: TestingStatistics | null;
  listQuery: TestingListQuery;
  onListQueryChange: (patch: Partial<TestingListQuery>) => void;
  saving: boolean;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onRefresh: () => void;
  run: Runner;
  highlightSampleId?: string | null;
}

const PLAN_STATUS_LABELS: Record<string, string> = {
  active: "进行中",
  cancelled: "已取消",
};
const PLAN_STATUS_TONES: Record<string, StatusTone> = {
  active: "success",
  cancelled: "danger",
};

const SAMPLE_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  sampled: "已取样",
  submitted: "已送检",
  testing: "检测中",
  reported: "已报告",
  cancelled: "已取消",
  returned: "已退回",
};
const SAMPLE_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  sampled: "info",
  submitted: "info",
  testing: "warning",
  reported: "success",
  cancelled: "danger",
  returned: "danger",
};

const ORDER_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  submitted: "已送检",
  testing: "检测中",
  reported: "已报告",
  cancelled: "已取消",
  returned: "已退回",
};
const ORDER_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  submitted: "info",
  testing: "warning",
  reported: "success",
  cancelled: "danger",
  returned: "danger",
};

const CONCLUSION_LABELS: Record<string, string> = {
  pass: "合格",
  fail: "不合格",
  undetermined: "无法判定",
};
const CONCLUSION_TONES: Record<string, StatusTone> = {
  pass: "success",
  fail: "danger",
  undetermined: "warning",
};

const NC_STATUS_LABELS: Record<string, string> = {
  open: "待处理",
  rechecking: "复检中",
  closed: "已闭环",
};
const NC_STATUS_TONES: Record<string, StatusTone> = {
  open: "warning",
  rechecking: "info",
  closed: "success",
};

function statusNode(status: string) {
  return (
    <StatusBadge
      label={PLAN_STATUS_LABELS[status] ?? SAMPLE_STATUS_LABELS[status] ?? ORDER_STATUS_LABELS[status] ?? NC_STATUS_LABELS[status] ?? status}
      tone={PLAN_STATUS_TONES[status] ?? SAMPLE_STATUS_TONES[status] ?? ORDER_STATUS_TONES[status] ?? NC_STATUS_TONES[status] ?? "neutral"}
      className="whitespace-nowrap"
    />
  );
}

function conclusionNode(conclusion: string) {
  return (
    <StatusBadge
      label={CONCLUSION_LABELS[conclusion] ?? conclusion}
      tone={CONCLUSION_TONES[conclusion] ?? "neutral"}
      className="whitespace-nowrap"
    />
  );
}

function textOrEmpty(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "";
  return String(value);
}

function toInput(value: string): string | undefined {
  const text = value.trim();
  return text === "" ? undefined : text;
}

function SummaryCard({ title, value }: { title: string; value: ReactNode }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm text-muted-foreground">{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-lg font-semibold">{value}</CardContent>
    </Card>
  );
}

function SimpleField({
  label,
  value,
  multiline = false,
}: {
  label: string;
  value: ReactNode;
  multiline?: boolean;
}) {
  return (
    <div className="text-sm">
      <span className="text-muted-foreground">{label}：</span>
      <span className={multiline ? "whitespace-pre-wrap" : ""}>{value}</span>
    </div>
  );
}

function EmptyHint() {
  return <p className="text-sm text-muted-foreground">暂无数据。请先在对应分区创建记录。</p>;
}

/* ---------------------------------------------------------------------------
 * 1. 试验检测总览
 * ------------------------------------------------------------------------- */

function OverviewSection({ statistics, onRefresh, saving }: SectionProps) {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">试验检测总览</h2>
        <Button type="button" variant="outline" disabled={saving} onClick={onRefresh}>
          刷新
        </Button>
      </div>
      {statistics === null ? (
        <EmptyHint />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <SummaryCard title="检测计划" value={statistics.plan_count} />
            <SummaryCard title="待取样" value={statistics.pending_sample} />
            <SummaryCard title="待送检" value={statistics.pending_submit} />
            <SummaryCard title="检测中" value={statistics.testing_count} />
            <SummaryCard title="已报告" value={statistics.reported_count} />
            <SummaryCard title="合格" value={statistics.pass_count} />
            <SummaryCard title="不合格" value={statistics.fail_count} />
            <SummaryCard
              title="合格率"
              value={statistics.pass_rate === null ? "—" : `${statistics.pass_rate}%`}
            />
            <SummaryCard title="逾期未检" value={statistics.overdue_count} />
            <SummaryCard title="未闭环不合格" value={statistics.open_nonconformity_count} />
          </div>
          <div className="text-xs text-muted-foreground">
            说明：合格率仅基于已判定为合格/不合格的报告；「无法判定」不计入合格，也不视为合格。
          </div>
        </>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 2. 检测计划
 * ------------------------------------------------------------------------- */

interface PlanForm {
  test_category: string;
  test_item: string;
  material_name: string;
  component: string;
  location: string;
  planned_sample_date: string;
  planned_submit_date: string;
  frequency: string;
  sample_quantity: string;
  responsible_team: string;
  responsible_unit: string;
  remark: string;
}

const EMPTY_PLAN: PlanForm = {
  test_category: "",
  test_item: "",
  material_name: "",
  component: "",
  location: "",
  planned_sample_date: "",
  planned_submit_date: "",
  frequency: "",
  sample_quantity: "",
  responsible_team: "",
  responsible_unit: "",
  remark: "",
};

function PlansSection({ projectId, list, listQuery, onListQueryChange, run, saving }: SectionProps) {
  const [form, setForm] = useState<PlanForm>(EMPTY_PLAN);
  const [categoryFilter, setCategoryFilter] = useState("");

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await createTestingPlan(projectId, {
        test_category: form.test_category.trim(),
        test_item: form.test_item.trim(),
        material_name: form.material_name,
        component: form.component,
        location: form.location,
        planned_sample_date: toInput(form.planned_sample_date),
        planned_submit_date: toInput(form.planned_submit_date),
        frequency: form.frequency,
        sample_quantity: toInput(form.sample_quantity),
        responsible_team: form.responsible_team,
        responsible_unit: form.responsible_unit,
        remark: form.remark,
      });
      setForm(EMPTY_PLAN);
    });
  }

  const filtered = list.items.filter(
    (item) => !categoryFilter || item.test_category === categoryFilter,
  );

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">检测计划</h2>
      <Card>
        <CardHeader>
          <CardTitle className="text-base">新建检测计划</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="grid grid-cols-2 gap-3">
            <Field label="检测项目分类" required>
              <input
                className={formFieldInputClassName}
                value={form.test_category}
                onChange={(e) => setForm({ ...form, test_category: e.target.value })}
                required
              />
            </Field>
            <Field label="检测项目/内容" required>
              <input
                className={formFieldInputClassName}
                value={form.test_item}
                onChange={(e) => setForm({ ...form, test_item: e.target.value })}
                required
              />
            </Field>
            <Field label="材料名称">
              <input
                className={formFieldInputClassName}
                value={form.material_name}
                onChange={(e) => setForm({ ...form, material_name: e.target.value })}
              />
            </Field>
            <Field label="部位/构件">
              <input
                className={formFieldInputClassName}
                value={form.component}
                onChange={(e) => setForm({ ...form, component: e.target.value })}
              />
            </Field>
            <Field label="检测位置">
              <input
                className={formFieldInputClassName}
                value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
              />
            </Field>
            <Field label="计划取样日期">
              <input
                type="date"
                className={formFieldInputClassName}
                value={form.planned_sample_date}
                onChange={(e) => setForm({ ...form, planned_sample_date: e.target.value })}
              />
            </Field>
            <Field label="计划送检日期">
              <input
                type="date"
                className={formFieldInputClassName}
                value={form.planned_submit_date}
                onChange={(e) => setForm({ ...form, planned_submit_date: e.target.value })}
              />
            </Field>
            <Field label="检测频次">
              <input
                className={formFieldInputClassName}
                value={form.frequency}
                onChange={(e) => setForm({ ...form, frequency: e.target.value })}
              />
            </Field>
            <Field label="数量">
              <input
                className={formFieldInputClassName}
                value={form.sample_quantity}
                onChange={(e) => setForm({ ...form, sample_quantity: e.target.value })}
              />
            </Field>
            <Field label="责任单位">
              <input
                className={formFieldInputClassName}
                value={form.responsible_unit}
                onChange={(e) => setForm({ ...form, responsible_unit: e.target.value })}
              />
            </Field>
            <Field label="责任班组">
              <input
                className={formFieldInputClassName}
                value={form.responsible_team}
                onChange={(e) => setForm({ ...form, responsible_team: e.target.value })}
              />
            </Field>
            <Field label="备注">
              <input
                className={formFieldInputClassName}
                value={form.remark}
                onChange={(e) => setForm({ ...form, remark: e.target.value })}
              />
            </Field>
            <div className="col-span-2">
              <Button type="submit" disabled={saving}>
                {saving ? "提交中…" : "创建计划"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <div className="flex flex-wrap items-center gap-2">
        <Field label="按分类筛选">
          <input
            className={formFieldInputClassName}
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          />
        </Field>
        <Button
          type="button"
          variant="outline"
          onClick={() => onListQueryChange({ test_category: categoryFilter || undefined })}
        >
          应用筛选
        </Button>
      </div>

      {filtered.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {filtered.map((plan) => (
            <PlanRow key={plan.id} plan={plan} projectId={projectId} run={run} saving={saving} />
          ))}
        </div>
      )}
      {list.page.total > list.page.limit ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <span>
            共 {list.page.total} 条，当前显示 {list.items.length} 条
          </span>
          <Button
            type="button"
            variant="outline"
            disabled={saving || listQuery.page === 1}
            onClick={() => onListQueryChange({ page: Math.max(1, (listQuery.page ?? 1) - 1) })}
          >
            上一页
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={saving || !list.page.has_more}
            onClick={() => onListQueryChange({ page: (listQuery.page ?? 1) + 1 })}
          >
            下一页
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function PlanRow({
  plan,
  projectId,
  run,
  saving,
}: {
  plan: TestingPlan;
  projectId: string;
  run: Runner;
  saving: boolean;
}) {
  const [cancelling, setCancelling] = useState(false);
  async function handleCancel(event: FormEvent) {
    event.preventDefault();
    setCancelling(true);
    await run(async () => {
      await cancelTestingPlan(projectId, plan.id, "计划取消");
    });
    setCancelling(false);
  }
  return (
    <Card>
      <CardContent className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="font-medium">{plan.plan_no}</span>
            {statusNode(plan.status)}
          </div>
          <SimpleField label="检测项目" value={plan.test_item} />
          <SimpleField label="分类" value={plan.test_category} />
          <SimpleField label="材料" value={plan.material_name} />
          <SimpleField label="位置" value={plan.location} />
          <SimpleField label="计划取样" value={plan.planned_sample_date} />
          <SimpleField label="计划送检" value={plan.planned_submit_date} />
        </div>
        {plan.status === "active" ? (
          <form onSubmit={handleCancel}>
            <Button type="submit" variant="outline" disabled={saving || cancelling}>
              {cancelling ? "处理中…" : "取消计划"}
            </Button>
          </form>
        ) : null}
      </CardContent>
    </Card>
  );
}

/* ---------------------------------------------------------------------------
 * 3. 检测项目与标准
 * ------------------------------------------------------------------------- */

function StandardsSection({ projectId, run, saving }: SectionProps) {
  const [categories, setCategories] = useState<StandardCategory[]>([]);
  const [standards, setStandards] = useState<TestStandard[]>([]);
  const [catCode, setCatCode] = useState("");
  const [catName, setCatName] = useState("");
  const [stdCode, setStdCode] = useState("");
  const [stdName, setStdName] = useState("");
  const [stdCategoryId, setStdCategoryId] = useState("");
  const [stdNo, setStdNo] = useState("");
  const [stdDesc, setStdDesc] = useState("");

  useEffect(() => {
    let current = true;
    Promise.all([listCategories(projectId), listStandards(projectId)])
      .then(([cats, stds]) => {
        if (!current) return;
        setCategories(cats.data.items);
        setStandards(stds.data.items);
      })
      .catch(() => {
        // 列表加载失败由统一错误状态呈现，此处静默。
      });
    return () => {
      current = false;
    };
  }, [projectId, saving]);

  async function handleAddCategory(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await createCategory(projectId, { code: catCode.trim(), name: catName.trim() });
      setCatCode("");
      setCatName("");
    });
  }

  async function handleAddStandard(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await createStandard(projectId, {
        code: stdCode.trim(),
        name: stdName.trim(),
        category_id: toInput(stdCategoryId),
        standard_no: stdNo,
        standard_desc: stdDesc,
      });
      setStdCode("");
      setStdName("");
      setStdCategoryId("");
      setStdNo("");
      setStdDesc("");
    });
  }

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">检测项目与标准</h2>
      <div className="grid grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">检测项目分类</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <form onSubmit={handleAddCategory} className="grid grid-cols-2 gap-2">
              <Field label="分类编码" required>
                <input
                  className={formFieldInputClassName}
                  value={catCode}
                  onChange={(e) => setCatCode(e.target.value)}
                  required
                />
              </Field>
              <Field label="分类名称" required>
                <input
                  className={formFieldInputClassName}
                  value={catName}
                  onChange={(e) => setCatName(e.target.value)}
                  required
                />
              </Field>
              <div className="col-span-2">
                <Button type="submit" disabled={saving}>
                  {saving ? "提交中…" : "添加分类"}
                </Button>
              </div>
            </form>
            {categories.length === 0 ? (
              <EmptyHint />
            ) : (
              <ul className="space-y-1 text-sm">
                {categories.map((cat) => (
                  <li key={cat.id} className="flex justify-between border-b py-1">
                    <span>
                      {cat.code} · {cat.name}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">检测标准</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <form onSubmit={handleAddStandard} className="grid grid-cols-2 gap-2">
              <Field label="标准编码" required>
                <input
                  className={formFieldInputClassName}
                  value={stdCode}
                  onChange={(e) => setStdCode(e.target.value)}
                  required
                />
              </Field>
              <Field label="标准名称" required>
                <input
                  className={formFieldInputClassName}
                  value={stdName}
                  onChange={(e) => setStdName(e.target.value)}
                  required
                />
              </Field>
              <Field label="所属分类">
                <select
                  className={formFieldInputClassName}
                  value={stdCategoryId}
                  onChange={(e) => setStdCategoryId(e.target.value)}
                >
                  <option value="">未分类</option>
                  {categories.map((cat) => (
                    <option key={cat.id} value={cat.id}>
                      {cat.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="标准号">
                <input
                  className={formFieldInputClassName}
                  value={stdNo}
                  onChange={(e) => setStdNo(e.target.value)}
                />
              </Field>
              <Field label="标准说明">
                <input
                  className={formFieldInputClassName}
                  value={stdDesc}
                  onChange={(e) => setStdDesc(e.target.value)}
                />
              </Field>
              <div className="col-span-2">
                <Button type="submit" disabled={saving}>
                  {saving ? "提交中…" : "添加标准"}
                </Button>
              </div>
            </form>
            {standards.length === 0 ? (
              <EmptyHint />
            ) : (
              <ul className="space-y-1 text-sm">
                {standards.map((std) => (
                  <li key={std.id} className="border-b py-1">
                    <div className="flex justify-between">
                      <span>
                        {std.code} · {std.name}
                      </span>
                      <span className="text-muted-foreground">{std.standard_no}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 4. 取样管理
 * ------------------------------------------------------------------------- */

function SamplesSection({ projectId, run, saving, list, highlightSampleId }: SectionProps) {
  const [plans, setPlans] = useState<TestingPlan[]>([]);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [sampleName, setSampleName] = useState("");
  const [sampleDate, setSampleDate] = useState("");
  const [location, setLocation] = useState("");
  const [planId, setPlanId] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState("组");

  useEffect(() => {
    let current = true;
    Promise.all([
      listTestingPlans(projectId, { limit: 100 }),
      listSamples(projectId, { limit: 100 }),
    ])
      .then(([plansEnvelope, samplesEnvelope]) => {
        if (!current) return;
        setPlans(plansEnvelope.data.items);
        setSamples(samplesEnvelope.data.items);
      })
      .catch(() => {
        // 静默。
      });
    return () => {
      current = false;
    };
  }, [projectId, saving]);

  async function handleCreateSample(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await createSample(projectId, {
        plan_id: toInput(planId),
        sample_date: sampleDate,
        sample_location: location,
        sample_name: sampleName.trim(),
        sample_quantity: toInput(quantity),
        unit,
      });
      setSampleName("");
      setSampleDate("");
      setLocation("");
      setPlanId("");
      setQuantity("");
    });
  }

  async function handleAdvance(sample: Sample, target: SampleStatus) {
    await run(async () => {
      await advanceSample(projectId, sample.id, target, "推进状态");
    });
  }

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">取样管理</h2>
      <Card>
        <CardHeader>
          <CardTitle className="text-base">新建取样记录</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreateSample} className="grid grid-cols-2 gap-3">
            <Field label="取样名称" required>
              <input
                className={formFieldInputClassName}
                value={sampleName}
                onChange={(e) => setSampleName(e.target.value)}
                required
              />
            </Field>
            <Field label="取样日期" required>
              <input
                type="date"
                className={formFieldInputClassName}
                value={sampleDate}
                onChange={(e) => setSampleDate(e.target.value)}
                required
              />
            </Field>
            <Field label="取样位置">
              <input
                className={formFieldInputClassName}
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              />
            </Field>
            <Field label="关联检测计划">
              <select
                className={formFieldInputClassName}
                value={planId}
                onChange={(e) => setPlanId(e.target.value)}
              >
                <option value="">未关联</option>
                {plans.map((plan) => (
                  <option key={plan.id} value={plan.id}>
                    {plan.plan_no} · {plan.test_item}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="取样数量">
              <input
                className={formFieldInputClassName}
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
              />
            </Field>
            <Field label="单位">
              <input
                className={formFieldInputClassName}
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
              />
            </Field>
            <div className="col-span-2">
              <Button type="submit" disabled={saving}>
                {saving ? "提交中…" : "创建取样"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {highlightSampleId ? (
        <p className="text-sm text-muted-foreground" data-testid="linked-sample-hint">
          已定位来源施工日志关联的取样记录：{highlightSampleId}
        </p>
      ) : null}

      {samples.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {samples.map((sample) => (
            <Card
              key={sample.id}
              data-sample-id={sample.id}
              className={sample.id === highlightSampleId ? "border-primary" : undefined}
            >
              <CardContent className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{sample.sample_no}</span>
                    {statusNode(sample.status)}
                  </div>
                  <SimpleField label="名称" value={sample.sample_name} />
                  <SimpleField label="日期" value={sample.sample_date} />
                  <SimpleField label="位置" value={sample.sample_location} />
                  <SimpleField
                    label="数量"
                    value={
                      sample.sample_quantity === null
                        ? "—"
                        : `${sample.sample_quantity} ${sample.unit}`
                    }
                  />
                </div>
                <div className="flex flex-wrap gap-2">
                  {sample.status === "draft" ? (
                    <Button
                      type="button"
                      variant="outline"
                      disabled={saving}
                      onClick={() => handleAdvance(sample, "sampled")}
                    >
                      确认取样
                    </Button>
                  ) : null}
                  {sample.status === "returned" ? (
                    <Button
                      type="button"
                      variant="outline"
                      disabled={saving}
                      onClick={() => handleAdvance(sample, "submitted")}
                    >
                      重新送检
                    </Button>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 5. 送检委托
 * ------------------------------------------------------------------------- */

function OrdersSection({ projectId, run, saving }: SectionProps) {
  const [orders, setOrders] = useState<SubmitOrder[]>([]);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [agencyName, setAgencyName] = useState("");
  const [agencyQual, setAgencyQual] = useState("");
  const [orderDate, setOrderDate] = useState("");
  const [selectedSampleIds, setSelectedSampleIds] = useState<string[]>([]);
  const [testItems, setTestItems] = useState("");
  const [testParams, setTestParams] = useState("");

  useEffect(() => {
    let current = true;
    Promise.all([listOrders(projectId, { limit: 100 }), listSamples(projectId, { limit: 100 })])
      .then(([ordersEnvelope, samplesEnvelope]) => {
        if (!current) return;
        setOrders(ordersEnvelope.data.items);
        setSamples(samplesEnvelope.data.items);
      })
      .catch(() => {
        // 静默。
      });
    return () => {
      current = false;
    };
  }, [projectId, saving]);

  function toggleSample(id: string) {
    setSelectedSampleIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  }

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    const chosen = samples.filter((item) => selectedSampleIds.includes(item.id));
    const input: SubmitOrderInput = {
      agency_name: agencyName.trim(),
      agency_qualification: agencyQual,
      order_date: orderDate,
      items: chosen.map((item) => ({
        sample_id: item.id,
        sample_name: item.sample_name,
        specification: item.specification,
        batch_no: item.batch_no,
        sample_quantity: item.sample_quantity ?? undefined,
        unit: item.unit,
      })),
      test_items: testItems,
      test_parameters: testParams,
      submit_date: orderDate,
    };
    await run(async () => {
      await createOrder(projectId, input);
      setAgencyName("");
      setAgencyQual("");
      setOrderDate("");
      setSelectedSampleIds([]);
      setTestItems("");
      setTestParams("");
    });
  }

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">送检委托</h2>
      <Card>
        <CardHeader>
          <CardTitle className="text-base">新建委托</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="grid grid-cols-2 gap-3">
            <Field label="检测机构名称" required>
              <input
                className={formFieldInputClassName}
                value={agencyName}
                onChange={(e) => setAgencyName(e.target.value)}
                required
              />
            </Field>
            <Field label="机构资质（用户提供）">
              <input
                className={formFieldInputClassName}
                value={agencyQual}
                onChange={(e) => setAgencyQual(e.target.value)}
              />
            </Field>
            <Field label="委托日期" required>
              <input
                type="date"
                className={formFieldInputClassName}
                value={orderDate}
                onChange={(e) => setOrderDate(e.target.value)}
                required
              />
            </Field>
            <Field label="检测项目">
              <input
                className={formFieldInputClassName}
                value={testItems}
                onChange={(e) => setTestItems(e.target.value)}
              />
            </Field>
            <Field label="检测参数">
              <input
                className={formFieldInputClassName}
                value={testParams}
                onChange={(e) => setTestParams(e.target.value)}
              />
            </Field>
            <div className="col-span-2">
              <div className="text-sm font-medium">选择样品</div>
              <div className="mt-2 grid grid-cols-2 gap-2">
                {samples.length === 0 ? (
                  <span className="text-sm text-muted-foreground">
                    暂无可选样品，请先在取样管理中创建。
                  </span>
                ) : (
                  samples.map((sample) => (
                    <label
                      key={sample.id}
                      className="flex items-center gap-2 rounded border px-2 py-1 text-sm"
                    >
                      <input
                        type="checkbox"
                        checked={selectedSampleIds.includes(sample.id)}
                        onChange={() => toggleSample(sample.id)}
                      />
                      <span>
                        {sample.sample_no} · {sample.sample_name}
                      </span>
                    </label>
                  ))
                )}
              </div>
            </div>
            <div className="col-span-2">
              <Button type="submit" disabled={saving || selectedSampleIds.length === 0}>
                {saving ? "提交中…" : "创建委托"}
              </Button>
              <span className="ml-2 text-xs text-muted-foreground">
                已选 {selectedSampleIds.length} 个样品
              </span>
            </div>
          </form>
        </CardContent>
      </Card>

      {orders.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {orders.map((order) => (
            <Card key={order.id}>
              <CardContent className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{order.order_no}</span>
                    {statusNode(order.status)}
                  </div>
                  <SimpleField label="机构" value={order.agency_name} />
                  <SimpleField label="委托日期" value={order.order_date} />
                  <SimpleField label="样品数" value={order.items.length} />
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 6. 检测过程跟踪
 * ------------------------------------------------------------------------- */

function TrackingSection({ projectId, run, saving }: SectionProps) {
  const [orders, setOrders] = useState<SubmitOrder[]>([]);

  useEffect(() => {
    let current = true;
    listOrders(projectId, { limit: 100 })
      .then((envelope) => {
        if (current) setOrders(envelope.data.items);
      })
      .catch(() => {
        // 静默。
      });
    return () => {
      current = false;
    };
  }, [projectId, saving]);

  async function handleAdvance(order: SubmitOrder, target: OrderStatus) {
    await run(async () => {
      await advanceOrder(projectId, order.id, target, "推进检测状态");
    });
  }

  const active = orders.filter((order) => order.status !== "cancelled");

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">检测过程跟踪</h2>
      {active.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {active.map((order) => (
            <Card key={order.id}>
              <CardContent className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{order.order_no}</span>
                    {statusNode(order.status)}
                  </div>
                  <SimpleField label="机构" value={order.agency_name} />
                  <SimpleField label="样品数" value={order.items.length} />
                  <SimpleField label="预计报告日期" value={order.expected_report_date} />
                </div>
                <div className="flex flex-wrap gap-2">
                  {order.status === "submitted" ? (
                    <Button
                      type="button"
                      variant="outline"
                      disabled={saving}
                      onClick={() => handleAdvance(order, "testing")}
                    >
                      开始检测
                    </Button>
                  ) : null}
                  {order.status === "testing" ? (
                    <Button
                      type="button"
                      variant="outline"
                      disabled={saving}
                      onClick={() => handleAdvance(order, "reported")}
                    >
                      报告完成
                    </Button>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 7. 检测报告
 * ------------------------------------------------------------------------- */

function ReportsSection({ projectId, run, saving }: SectionProps) {
  const [reports, setReports] = useState<TestReport[]>([]);
  const [orders, setOrders] = useState<SubmitOrder[]>([]);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [orderId, setOrderId] = useState("");
  const [sampleId, setSampleId] = useState("");
  const [reportDate, setReportDate] = useState("");
  const [agencyName, setAgencyName] = useState("");
  const [testItem, setTestItem] = useState("");
  const [parameter, setParameter] = useState("");
  const [resultValue, setResultValue] = useState("");
  const [conclusion, setConclusion] = useState<ReportConclusion>("pass");

  useEffect(() => {
    let current = true;
    Promise.all([
      listReports(projectId, { limit: 100 }),
      listOrders(projectId, { limit: 100 }),
      listSamples(projectId, { limit: 100 }),
    ])
      .then(([reportsEnvelope, ordersEnvelope, samplesEnvelope]) => {
        if (!current) return;
        setReports(reportsEnvelope.data.items);
        setOrders(ordersEnvelope.data.items);
        setSamples(samplesEnvelope.data.items);
      })
      .catch(() => {
        // 静默。
      });
    return () => {
      current = false;
    };
  }, [projectId, saving]);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await createReport(projectId, {
        order_id: orderId,
        sample_id: sampleId,
        agency_name: agencyName,
        report_date: reportDate,
        test_item: testItem,
        conclusion,
        parameters:
          parameter.trim() === ""
            ? []
            : [
                {
                  parameter: parameter.trim(),
                  result_value: toInput(resultValue),
                  conclusion,
                },
              ],
      });
      setOrderId("");
      setSampleId("");
      setReportDate("");
      setAgencyName("");
      setTestItem("");
      setParameter("");
      setResultValue("");
      setConclusion("pass");
    });
  }

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">检测报告</h2>
      <Card>
        <CardHeader>
          <CardTitle className="text-base">登记检测报告</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="grid grid-cols-2 gap-3">
            <Field label="关联委托" required>
              <select
                className={formFieldInputClassName}
                value={orderId}
                onChange={(e) => setOrderId(e.target.value)}
                required
              >
                <option value="">请选择</option>
                {orders.map((order) => (
                  <option key={order.id} value={order.id}>
                    {order.order_no} · {order.agency_name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="关联样品" required>
              <select
                className={formFieldInputClassName}
                value={sampleId}
                onChange={(e) => setSampleId(e.target.value)}
                required
              >
                <option value="">请选择</option>
                {samples.map((sample) => (
                  <option key={sample.id} value={sample.id}>
                    {sample.sample_no} · {sample.sample_name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="报告日期" required>
              <input
                type="date"
                className={formFieldInputClassName}
                value={reportDate}
                onChange={(e) => setReportDate(e.target.value)}
                required
              />
            </Field>
            <Field label="检测机构">
              <input
                className={formFieldInputClassName}
                value={agencyName}
                onChange={(e) => setAgencyName(e.target.value)}
              />
            </Field>
            <Field label="检测项目">
              <input
                className={formFieldInputClassName}
                value={testItem}
                onChange={(e) => setTestItem(e.target.value)}
              />
            </Field>
            <Field label="检测参数">
              <input
                className={formFieldInputClassName}
                value={parameter}
                onChange={(e) => setParameter(e.target.value)}
              />
            </Field>
            <Field label="检测结果数值">
              <input
                className={formFieldInputClassName}
                value={resultValue}
                onChange={(e) => setResultValue(e.target.value)}
              />
            </Field>
            <Field label="报告结论">
              <select
                className={formFieldInputClassName}
                value={conclusion}
                onChange={(e) => setConclusion(e.target.value as ReportConclusion)}
              >
                <option value="pass">合格</option>
                <option value="fail">不合格</option>
                <option value="undetermined">无法判定</option>
              </select>
            </Field>
            <div className="col-span-2">
              <Button type="submit" disabled={saving}>
                {saving ? "提交中…" : "登记报告"}
              </Button>
              <span className="ml-2 text-xs text-muted-foreground">
                未录入检测结果不得视为合格；「无法判定」不计入合格。
              </span>
            </div>
          </form>
        </CardContent>
      </Card>

      {reports.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {reports.map((report) => (
            <Card key={report.id}>
              <CardContent className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{report.report_no}</span>
                    {conclusionNode(report.conclusion)}
                  </div>
                  <SimpleField label="机构" value={report.agency_name} />
                  <SimpleField label="日期" value={report.report_date} />
                  <SimpleField
                    label="参数"
                    value={
                      report.parameters.length === 0
                        ? "—"
                        : report.parameters
                            .map((p) => `${p.parameter}=${p.result_value ?? "未录入"}`)
                            .join("；")
                    }
                  />
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 8. 检测结果登记
 * ------------------------------------------------------------------------- */

function ResultsSection({ projectId, run, saving }: SectionProps) {
  const [reports, setReports] = useState<TestReport[]>([]);

  useEffect(() => {
    let current = true;
    listReports(projectId, { limit: 100 })
      .then((envelope) => {
        if (current) setReports(envelope.data.items);
      })
      .catch(() => {
        // 静默。
      });
    return () => {
      current = false;
    };
  }, [projectId, saving]);

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">检测结果登记</h2>
      {reports.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {reports.map((report) => (
            <Card key={report.id}>
              <CardContent className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{report.report_no}</span>
                  {conclusionNode(report.conclusion)}
                  <span className="text-xs text-muted-foreground">{report.report_date}</span>
                </div>
                <SimpleField label="检测项目" value={report.test_item} />
                <SimpleField
                  label="结果"
                  value={
                    report.parameters.length === 0
                      ? "未录入结果数值"
                      : report.parameters
                          .map(
                            (p) =>
                              `${p.parameter}=${p.result_value ?? "未录入"}${p.unit ? p.unit : ""}`,
                          )
                          .join("；")
                  }
                />
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 9. 不合格检测处理
 * ------------------------------------------------------------------------- */

function NonconformitySection({ projectId, run, saving }: SectionProps) {
  const [items, setItems] = useState<Nonconformity[]>([]);
  const [reports, setReports] = useState<TestReport[]>([]);
  const [qualityIssues, setQualityIssues] = useState<QualityIssue[]>([]);
  const [reportId, setReportId] = useState("");
  const [qualityIssueId, setQualityIssueId] = useState("");
  const [reason, setReason] = useState("");
  const [materialName, setMaterialName] = useState("");
  const [location, setLocation] = useState("");
  const [measure, setMeasure] = useState("");

  useEffect(() => {
    let current = true;
    Promise.all([
      listNonconformities(projectId),
      listReports(projectId, { limit: 100 }),
      listQualityIssues(projectId),
    ])
      .then(([ncEnvelope, reportsEnvelope, issuesEnvelope]) => {
        if (!current) return;
        setItems(ncEnvelope.data.items);
        setReports(reportsEnvelope.data.items);
        setQualityIssues(issuesEnvelope.data);
      })
      .catch(() => {
        // 静默。
      });
    return () => {
      current = false;
    };
  }, [projectId, saving]);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await createNonconformity(projectId, {
        report_id: reportId,
        reason: reason.trim(),
        material_name: materialName,
        location,
        measure,
        ...(qualityIssueId ? { quality_issue_id: qualityIssueId } : {}),
      });
      setReportId("");
      setQualityIssueId("");
      setReason("");
      setMaterialName("");
      setLocation("");
      setMeasure("");
    });
  }

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">不合格检测处理</h2>
      <Card>
        <CardHeader>
          <CardTitle className="text-base">登记不合格</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="grid grid-cols-2 gap-3">
            <Field label="关联报告（不合格）" required>
              <select
                className={formFieldInputClassName}
                value={reportId}
                onChange={(e) => setReportId(e.target.value)}
                required
              >
                <option value="">请选择</option>
                {reports
                  .filter((report) => report.conclusion === "fail")
                  .map((report) => (
                    <option key={report.id} value={report.id}>
                      {report.report_no}
                    </option>
                  ))}
              </select>
            </Field>
            <Field label="材料名称">
              <input
                className={formFieldInputClassName}
                value={materialName}
                onChange={(e) => setMaterialName(e.target.value)}
              />
            </Field>
            <Field label="关联质量问题（当前项目）">
              <select
                className={formFieldInputClassName}
                value={qualityIssueId}
                onChange={(e) => setQualityIssueId(e.target.value)}
              >
                <option value="">不关联</option>
                {qualityIssues.map((issue) => (
                  <option key={issue.id} value={issue.id}>
                    {issue.code} · {issue.title}（{issue.status}）
                  </option>
                ))}
              </select>
            </Field>
            <Field label="部位/位置">
              <input
                className={formFieldInputClassName}
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              />
            </Field>
            <Field label="不合格原因" required>
              <input
                className={formFieldInputClassName}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                required
              />
            </Field>
            <Field label="处理措施">
              <input
                className={formFieldInputClassName}
                value={measure}
                onChange={(e) => setMeasure(e.target.value)}
              />
            </Field>
            <div className="col-span-2">
              <Button type="submit" disabled={saving}>
                {saving ? "提交中…" : "登记不合格"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {items.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {items.map((item) => (
            <Card key={item.id}>
              <CardContent className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{item.report_id}</span>
                    {statusNode(item.status)}
                  </div>
                  <SimpleField label="原因" value={item.reason} />
                  <SimpleField label="材料" value={item.material_name} />
                  {item.quality_issue ? (
                    <SimpleField
                      label="关联质量问题"
                      value={`${item.quality_issue.code} · ${item.quality_issue.title}（${item.quality_issue.status}）`}
                    />
                  ) : null}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 10. 复检与闭环
 * ------------------------------------------------------------------------- */

function RecheckSection({ projectId, run, saving }: SectionProps) {
  const [items, setItems] = useState<Nonconformity[]>([]);
  const [planById, setPlanById] = useState<Record<string, string>>({});
  const [resultById, setResultById] = useState<Record<string, string>>({});
  const [conclusionById, setConclusionById] = useState<Record<string, "" | "pass" | "fail">>({});

  useEffect(() => {
    let current = true;
    listNonconformities(projectId)
      .then((envelope) => {
        if (current) setItems(envelope.data.items);
      })
      .catch(() => {
        // 静默。
      });
    return () => {
      current = false;
    };
  }, [projectId, saving]);

  function planFor(item: Nonconformity) {
    return planById[item.id] ?? item.recheck_plan ?? "";
  }
  function resultFor(item: Nonconformity) {
    return resultById[item.id] ?? item.recheck_result ?? "";
  }
  function conclusionFor(item: Nonconformity): "" | "pass" | "fail" {
    return conclusionById[item.id] ?? item.recheck_conclusion ?? "";
  }

  async function handleStartRecheck(item: Nonconformity) {
    await run(async () => {
      const plan = planFor(item).trim();
      await startRecheck(projectId, item.id, plan || "启动复检");
      if (plan) {
        await updateNonconformity(projectId, item.id, { recheck_plan: plan });
      }
      setPlanById((prev) => ({ ...prev, [item.id]: "" }));
    });
  }

  async function handleSaveRecheck(item: Nonconformity) {
    await run(async () => {
      const result = resultFor(item).trim();
      const conclusion = conclusionFor(item);
      await updateNonconformity(projectId, item.id, {
        ...(result ? { recheck_result: result } : {}),
        ...(conclusion ? { recheck_conclusion: conclusion } : {}),
      });
      setResultById((prev) => ({ ...prev, [item.id]: "" }));
      setConclusionById((prev) => ({ ...prev, [item.id]: "" }));
    });
  }

  async function handleClose(item: Nonconformity) {
    await run(async () => {
      const result = resultFor(item).trim();
      await updateNonconformity(projectId, item.id, {
        ...(result ? { recheck_result: result } : {}),
        recheck_conclusion: "pass",
      });
      await closeNonconformity(projectId, item.id, result || "闭环");
      setResultById((prev) => ({ ...prev, [item.id]: "" }));
      setConclusionById((prev) => ({ ...prev, [item.id]: "" }));
    });
  }

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">复检与闭环</h2>
      {items.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {items.map((item) => {
            const conclusion = conclusionFor(item);
            const canClose = item.status === "rechecking" && conclusion === "pass";
            return (
              <Card key={item.id}>
                <CardContent className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{item.report_id}</span>
                        {statusNode(item.status)}
                      </div>
                      <SimpleField label="原因" value={item.reason} />
                      {item.quality_issue ? (
                        <SimpleField
                          label="关联质量问题"
                          value={`${item.quality_issue.code} · ${item.quality_issue.title}（${item.quality_issue.status}）`}
                        />
                      ) : null}
                    </div>
                    {item.status === "open" ? (
                      <Button
                        type="button"
                        variant="outline"
                        disabled={saving}
                        onClick={() => handleStartRecheck(item)}
                      >
                        启动复检
                      </Button>
                    ) : null}
                  </div>
                  {item.status !== "closed" ? (
                    <div className="grid grid-cols-3 gap-3">
                      <Field label="复检计划">
                        <input
                          className={formFieldInputClassName}
                          value={planFor(item)}
                          onChange={(e) =>
                            setPlanById((prev) => ({ ...prev, [item.id]: e.target.value }))
                          }
                          disabled={saving}
                        />
                      </Field>
                      <Field label="复检结果">
                        <input
                          className={formFieldInputClassName}
                          value={resultFor(item)}
                          onChange={(e) =>
                            setResultById((prev) => ({ ...prev, [item.id]: e.target.value }))
                          }
                          disabled={saving}
                        />
                      </Field>
                      <Field label="复检结论">
                        <select
                          className={formFieldInputClassName}
                          value={conclusion}
                          onChange={(e) =>
                            setConclusionById((prev) => ({
                              ...prev,
                              [item.id]: e.target.value as "" | "pass" | "fail",
                            }))
                          }
                          disabled={saving}
                        >
                          <option value="">未定</option>
                          <option value="pass">通过</option>
                          <option value="fail">未通过</option>
                        </select>
                      </Field>
                    </div>
                  ) : null}
                  {item.status === "rechecking" ? (
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        disabled={saving}
                        onClick={() => handleSaveRecheck(item)}
                      >
                        保存复检结果
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        disabled={saving || !canClose}
                        onClick={() => handleClose(item)}
                      >
                        {canClose ? "闭环" : "复检通过后闭环"}
                      </Button>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 11. 检测档案
 * ------------------------------------------------------------------------- */

function ArchiveSection({ projectId }: SectionProps) {
  const [reports, setReports] = useState<TestReport[]>([]);

  useEffect(() => {
    let current = true;
    listReports(projectId, { limit: 100 })
      .then((envelope) => {
        if (current) setReports(envelope.data.items);
      })
      .catch(() => {
        // 静默。
      });
    return () => {
      current = false;
    };
  }, [projectId]);

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">检测档案</h2>
      {reports.length === 0 ? (
        <EmptyHint />
      ) : (
        <div className="space-y-2">
          {reports.map((report) => (
            <Card key={report.id}>
              <CardContent className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{report.report_no}</span>
                  {conclusionNode(report.conclusion)}
                </div>
                <SimpleField label="报告日期" value={report.report_date} />
                <SimpleField label="检测机构" value={report.agency_name} />
                <SimpleField label="检测项目" value={report.test_item} />
                <SimpleField
                  label="审核状态"
                  value={report.review_status === "reviewed" ? "已审核" : "待审核"}
                />
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 12. 统计分析
 * ------------------------------------------------------------------------- */

function StatisticsSection({ statistics }: SectionProps) {
  if (statistics === null) {
    return (
      <div className="space-y-4">
        <h2 className="text-lg font-semibold">统计分析</h2>
        <EmptyHint />
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">统计分析</h2>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <SummaryCard title="检测计划" value={statistics.plan_count} />
        <SummaryCard title="已报告" value={statistics.reported_count} />
        <SummaryCard title="合格" value={statistics.pass_count} />
        <SummaryCard title="不合格" value={statistics.fail_count} />
        <SummaryCard
          title="合格率"
          value={statistics.pass_rate === null ? "—" : `${statistics.pass_rate}%`}
        />
        <SummaryCard
          title="不合格率"
          value={statistics.fail_rate === null ? "—" : `${statistics.fail_rate}%`}
        />
      </div>

      {statistics.by_category.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">按检测项目分类</CardTitle>
          </CardHeader>
          <CardContent>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-1">分类</th>
                  <th>总数</th>
                  <th>合格</th>
                  <th>不合格</th>
                </tr>
              </thead>
              <tbody>
                {statistics.by_category.map((row) => (
                  <tr key={row.name} className="border-b">
                    <td className="py-1">{row.name}</td>
                    <td>{row.total}</td>
                    <td>{row.pass_count}</td>
                    <td>{row.fail_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : null}

      {statistics.overdue.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">逾期未检计划</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {statistics.overdue.map((plan) => (
                <li key={plan.id}>
                  {plan.plan_no} · {plan.test_item}（计划送检 {plan.planned_submit_date}）
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {statistics.unreported.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">已送检未报告</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {statistics.unreported.map((order) => (
                <li key={order.id}>
                  {order.order_no} · {order.agency_name}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {statistics.nonconformity_open.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">未闭环不合格</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {statistics.nonconformity_open.map((item) => (
                <li key={item.id}>
                  {item.report_id} · {item.reason}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      <div className="text-xs text-muted-foreground">
        统计仅基于真实登记记录；未检测、未报告、无法判定均不计入合格。检测结果不得伪造，未录入报告不得视为合格。
      </div>
    </div>
  );
}

export const SECTION_COMPONENTS: Record<TestingSection, ComponentType<SectionProps>> = {
  试验检测总览: OverviewSection,
  检测计划: PlansSection,
  检测项目与标准: StandardsSection,
  取样管理: SamplesSection,
  送检委托: OrdersSection,
  检测过程跟踪: TrackingSection,
  检测报告: ReportsSection,
  检测结果登记: ResultsSection,
  不合格检测处理: NonconformitySection,
  复检与闭环: RecheckSection,
  检测档案: ArchiveSection,
  统计分析: StatisticsSection,
};
