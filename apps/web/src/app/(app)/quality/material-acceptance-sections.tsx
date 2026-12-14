/** 材料质量检查与工程质量验收分区。 */

"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  convertQualityMaterialCheck,
  createQualityAcceptance,
  createQualityMaterialCheck,
  recordQualityMaterialCheckResult,
  type QualityAcceptance,
  type QualityMaterialCheck,
  type QualityMaterialCheckInput,
} from "@/lib/api-client";

import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  StatusPill,
  type SectionProps,
} from "./types";
import { ISSUE_SEVERITY_LABELS } from "./checks-issues-sections";
import { LOT_STATUS_LABELS } from "./standards-lots-sections";

const MATERIAL_STATUS_LABELS: Record<string, string> = {
  pending: "待检",
  qualified: "合格",
  unqualified: "不合格",
};
const MATERIAL_STATUS_TONES = {
  pending: "warning",
  qualified: "success",
  unqualified: "danger",
} as const;

const ACCEPTANCE_LEVELS = [
  { value: "subitem", label: "分项工程验收" },
  { value: "subdivision", label: "分部工程验收" },
  { value: "unit", label: "单位工程验收" },
];

const ACCEPTANCE_RESULT_LABELS: Record<string, string> = {
  qualified: "合格",
  unqualified: "不合格",
};
const ACCEPTANCE_RESULT_TONES = { qualified: "success", unqualified: "danger" } as const;

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function inDays(days: number) {
  const value = new Date();
  value.setDate(value.getDate() + days);
  return value.toISOString().slice(0, 10);
}

export function QualityMaterialChecksSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const [materialId, setMaterialId] = useState("");
  const [materialName, setMaterialName] = useState("");
  const [specification, setSpecification] = useState("");
  const [batchNo, setBatchNo] = useState("");
  const [supplierSource, setSupplierSource] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState("");
  const [arrivedAt, setArrivedAt] = useState(todayIso());
  const [certificateNo, setCertificateNo] = useState("");
  const [testReportNo, setTestReportNo] = useState("");
  const [formError, setFormError] = useState("");
  const [resultTarget, setResultTarget] = useState<QualityMaterialCheck | null>(null);
  const [result, setResult] = useState("qualified");
  const [inspector, setInspector] = useState("");
  const [opinion, setOpinion] = useState("");
  const [convertTarget, setConvertTarget] = useState<QualityMaterialCheck | null>(null);
  const [convertSeverity, setConvertSeverity] = useState("major");
  const [convertUnit, setConvertUnit] = useState("");
  const [convertPerson, setConvertPerson] = useState("");
  const [convertDeadline, setConvertDeadline] = useState(inDays(7));
  const [detail, setDetail] = useState<QualityMaterialCheck | null>(null);

  const submit = async () => {
    setFormError("");
    if (!materialId && !materialName.trim()) {
      setFormError("请选择物料档案或填写材料名称。");
      return;
    }
    if (!batchNo.trim()) {
      setFormError("请填写材料批次。");
      return;
    }
    const payload: QualityMaterialCheckInput = {
      material_id: materialId || null,
      material_name: materialName.trim(),
      specification,
      batch_no: batchNo.trim(),
      supplier_source: supplierSource,
      quantity: quantity || "0",
      unit,
      arrived_at: arrivedAt,
      certificate_no: certificateNo,
      test_report_no: testReportNo,
    };
    const ok = await run(async () => {
      await createQualityMaterialCheck(projectId, payload);
      setBatchNo("");
      setCertificateNo("");
      setTestReportNo("");
      onReload();
    }, "材料进场检查记录已创建");
    if (ok) {
      setBatchNo("");
    }
  };

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-4">
        <h3 className="font-medium">材料进场检查</h3>
        <p className="text-xs text-muted-foreground">
          材料档案只读引用既有物料模块，本模块不修改物料库存，也不访问采购数据。
        </p>
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">关联物料档案</span>
            <select
              aria-label="关联物料档案"
              className="w-full rounded border px-2 py-1"
              value={materialId}
              onChange={(event) => {
                setMaterialId(event.target.value);
                const material = data.materials.find((item) => item.id === event.target.value);
                if (material) {
                  setMaterialName(material.name);
                  setSpecification(material.specification ?? "");
                }
              }}
            >
              <option value="">不关联</option>
              {data.materials.map((material) => (
                <option key={material.id} value={material.id}>
                  {material.code} {material.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">材料名称</span>
            <input
              aria-label="材料名称"
              className="w-full rounded border px-2 py-1"
              value={materialName}
              onChange={(event) => setMaterialName(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">规格型号</span>
            <input
              aria-label="材料规格"
              className="w-full rounded border px-2 py-1"
              value={specification}
              onChange={(event) => setSpecification(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">批次号</span>
            <input
              aria-label="材料批次"
              className="w-full rounded border px-2 py-1"
              value={batchNo}
              onChange={(event) => setBatchNo(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">供应来源</span>
            <input
              aria-label="供应来源"
              className="w-full rounded border px-2 py-1"
              value={supplierSource}
              onChange={(event) => setSupplierSource(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">进场日期</span>
            <input
              aria-label="进场日期"
              type="date"
              className="w-full rounded border px-2 py-1"
              value={arrivedAt}
              onChange={(event) => setArrivedAt(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">进场数量</span>
            <input
              aria-label="进场数量"
              className="w-full rounded border px-2 py-1"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
              placeholder="0.000"
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">单位</span>
            <input
              aria-label="材料单位"
              className="w-full rounded border px-2 py-1"
              value={unit}
              onChange={(event) => setUnit(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">合格证编号</span>
            <input
              aria-label="合格证编号"
              className="w-full rounded border px-2 py-1"
              value={certificateNo}
              onChange={(event) => setCertificateNo(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">检测报告编号</span>
            <input
              aria-label="检测报告编号"
              className="w-full rounded border px-2 py-1"
              value={testReportNo}
              onChange={(event) => setTestReportNo(event.target.value)}
            />
          </label>
        </div>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "创建材料检查记录"}
        </Button>
      </div>

      {loading && data.materialChecks.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载材料检查记录…</p>
      ) : data.materialChecks.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有材料质量检查记录。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="材料检查列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">材料</th>
                <th className="p-2">批次</th>
                <th className="p-2">进场数量</th>
                <th className="p-2">资料编号</th>
                <th className="p-2">结果</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.materialChecks.map((item) => (
                <tr key={item.id} className="border-t">
                  <td className="p-2">{item.code}</td>
                  <td className="p-2">
                    {item.material_name} {item.specification}
                  </td>
                  <td className="p-2">{item.batch_no}</td>
                  <td className="p-2">
                    {item.quantity} {item.unit}
                  </td>
                  <td className="p-2">{item.certificate_no || item.test_report_no || "-"}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={MATERIAL_STATUS_TONES}
                      labelMap={MATERIAL_STATUS_LABELS}
                      status={item.status}
                    />
                  </td>
                  <td className="space-x-2 p-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setDetail(item)}
                    >
                      详情
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={saving || item.status !== "pending"}
                      onClick={() => {
                        setResultTarget(item);
                        setResult("qualified");
                        setInspector("");
                        setOpinion("");
                      }}
                    >
                      登记结果
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={saving || item.status !== "unqualified" || Boolean(item.issue_id)}
                      onClick={() => {
                        setConvertTarget(item);
                        setConvertUnit(item.supplier || "材料供应单位");
                        setConvertPerson("");
                        setConvertDeadline(inDays(7));
                      }}
                    >
                      转质量问题
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {detail ? (
        <DetailPanel title={`材料检查详情 ${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="材料">{detail.material_name}</DetailRow>
          <DetailRow label="规格">{detail.specification || "-"}</DetailRow>
          <DetailRow label="批次">{detail.batch_no}</DetailRow>
          <DetailRow label="供应来源">{detail.supplier_source || "-"}</DetailRow>
          <DetailRow label="进场数量">
            {detail.quantity} {detail.unit}
          </DetailRow>
          <DetailRow label="合格证">{detail.certificate_no || "-"}</DetailRow>
          <DetailRow label="检测报告">{detail.test_report_no || "-"}</DetailRow>
          <DetailRow label="结果">
            <StatusPill
              toneMap={MATERIAL_STATUS_TONES}
              labelMap={MATERIAL_STATUS_LABELS}
              status={detail.status}
            />
          </DetailRow>
          <DetailRow label="检查人">{detail.inspector || "-"}</DetailRow>
          <DetailRow label="检查意见">{detail.opinion || "-"}</DetailRow>
          <DetailRow label="关联质量问题">{detail.issue_id ?? "未关联"}</DetailRow>
          <div>
            <h4 className="mb-1 text-sm font-medium">检查事件</h4>
            <EventTimeline
              events={detail.events.map((event, index) => ({
                key: `${event.created_at}-${index}`,
                action: event.action,
                from: event.from_status,
                to: event.to_status,
                operator: event.operator,
                note: event.note,
                at: event.created_at,
              }))}
            />
          </div>
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={resultTarget !== null}
        title={`登记材料检查结果 ${resultTarget?.code ?? ""}`}
        description="结果一经登记不可覆盖；不合格材料不能标记为合格。"
        confirmText="确认登记"
        isConfirming={saving}
        onCancel={() => setResultTarget(null)}
        onConfirm={() => {
          const target = resultTarget;
          if (!target) return;
          if (!inspector.trim()) {
            setFormError("请填写检查人。");
            return;
          }
          void run(async () => {
            await recordQualityMaterialCheckResult(projectId, target.id, {
              result: result === "qualified" ? "qualified" : "unqualified",
              inspector: inspector.trim(),
              inspected_at: new Date().toISOString(),
              opinion,
            });
            setResultTarget(null);
            onReload();
          }, "材料检查结果已登记");
        }}
      >
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">检查结果</span>
          <select
            aria-label="材料检查结果"
            className="w-full rounded border px-2 py-1"
            value={result}
            onChange={(event) => setResult(event.target.value)}
          >
            <option value="qualified">合格</option>
            <option value="unqualified">不合格</option>
          </select>
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">检查人</span>
          <input
            aria-label="材料检查人"
            className="w-full rounded border px-2 py-1"
            value={inspector}
            onChange={(event) => setInspector(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">检查意见</span>
          <textarea
            aria-label="材料检查意见"
            className="h-16 w-full rounded border px-2 py-1"
            value={opinion}
            onChange={(event) => setOpinion(event.target.value)}
          />
        </label>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
      </ConfirmDialog>

      <ConfirmDialog
        open={convertTarget !== null}
        title="转为质量问题整改"
        description={`将材料检查 ${convertTarget?.code ?? ""} 转为质量问题并进入整改流程，物料库存不会改变。`}
        confirmText="确认转换"
        isConfirming={saving}
        onCancel={() => setConvertTarget(null)}
        onConfirm={() => {
          const target = convertTarget;
          if (!target) return;
          if (!convertUnit.trim()) {
            setFormError("请填写责任单位。");
            return;
          }
          void run(async () => {
            await convertQualityMaterialCheck(projectId, target.id, {
              severity: convertSeverity,
              responsible_unit: convertUnit.trim(),
              responsible_person: convertPerson,
              rectification_deadline: convertDeadline,
            });
            setConvertTarget(null);
            onReload();
          }, "已生成质量问题，可在整改通知中处理");
        }}
      >
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">问题等级</span>
          <select
            aria-label="转换问题等级"
            className="w-full rounded border px-2 py-1"
            value={convertSeverity}
            onChange={(event) => setConvertSeverity(event.target.value)}
          >
            {Object.entries(ISSUE_SEVERITY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">责任单位</span>
          <input
            aria-label="转换责任单位"
            className="w-full rounded border px-2 py-1"
            value={convertUnit}
            onChange={(event) => setConvertUnit(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">责任人</span>
          <input
            aria-label="转换责任人"
            className="w-full rounded border px-2 py-1"
            value={convertPerson}
            onChange={(event) => setConvertPerson(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">整改期限</span>
          <input
            aria-label="转换整改期限"
            type="date"
            className="w-full rounded border px-2 py-1"
            value={convertDeadline}
            onChange={(event) => setConvertDeadline(event.target.value)}
          />
        </label>
      </ConfirmDialog>
    </div>
  );
}

export function QualityAcceptanceSection({
  projectId,
  data,
  loading,
  saving,
  run,
  onReload,
}: SectionProps & { data: import("./types").QualityData; onReload: () => void }) {
  const [level, setLevel] = useState("subitem");
  const [name, setName] = useState("");
  const [subdivision, setSubdivision] = useState("");
  const [subitem, setSubitem] = useState("");
  const [lotIds, setLotIds] = useState<string[]>([]);
  const [inspector, setInspector] = useState("");
  const [acceptedAt, setAcceptedAt] = useState(todayIso());
  const [result, setResult] = useState("qualified");
  const [opinion, setOpinion] = useState("");
  const [remainingIssues, setRemainingIssues] = useState("");
  const [formError, setFormError] = useState("");
  const [detail, setDetail] = useState<QualityAcceptance | null>(null);

  const selectedLots = data.lots.filter((lot) => lotIds.includes(lot.id));
  const unqualifiedLots = selectedLots.filter((lot) => lot.status !== "qualified");

  const submit = async () => {
    setFormError("");
    if (!name.trim() || !inspector.trim()) {
      setFormError("请填写验收名称与验收人员。");
      return;
    }
    if (lotIds.length === 0) {
      setFormError("请至少关联一个检验批。");
      return;
    }
    if (!opinion.trim()) {
      setFormError("请填写验收意见。");
      return;
    }
    if (result === "qualified" && unqualifiedLots.length > 0) {
      setFormError("存在未完成检查或未合格的检验批，不能直接验收合格。");
      return;
    }
    await run(async () => {
      const created = await createQualityAcceptance(projectId, {
        level,
        name: name.trim(),
        subdivision,
        subitem,
        lot_ids: lotIds,
        inspector: inspector.trim(),
        accepted_at: acceptedAt,
        result,
        opinion: opinion.trim(),
        remaining_issues: remainingIssues,
      });
      setDetail(created);
      setName("");
      setLotIds([]);
      setOpinion("");
      onReload();
    }, result === "qualified" ? "验收合格记录已保存" : "验收不合格记录已保存");
  };

  return (
    <div className="space-y-4">
      <div className="space-y-3 rounded-lg border p-4">
        <h3 className="font-medium">工程质量验收记录</h3>
        <p className="text-xs text-muted-foreground">
          本模块仅记录业务验收过程，不替代法定工程验收手续。
        </p>
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">验收层级</span>
            <select
              aria-label="验收层级"
              className="w-full rounded border px-2 py-1"
              value={level}
              onChange={(event) => setLevel(event.target.value)}
            >
              {ACCEPTANCE_LEVELS.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">验收名称</span>
            <input
              aria-label="验收名称"
              className="w-full rounded border px-2 py-1"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">分部工程</span>
            <input
              aria-label="验收分部工程"
              className="w-full rounded border px-2 py-1"
              value={subdivision}
              onChange={(event) => setSubdivision(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">分项工程</span>
            <input
              aria-label="验收分项工程"
              className="w-full rounded border px-2 py-1"
              value={subitem}
              onChange={(event) => setSubitem(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">验收人员</span>
            <input
              aria-label="验收人员"
              className="w-full rounded border px-2 py-1"
              value={inspector}
              onChange={(event) => setInspector(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">验收日期</span>
            <input
              aria-label="验收日期"
              type="date"
              className="w-full rounded border px-2 py-1"
              value={acceptedAt}
              onChange={(event) => setAcceptedAt(event.target.value)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-muted-foreground">验收结果</span>
            <select
              aria-label="验收结果"
              className="w-full rounded border px-2 py-1"
              value={result}
              onChange={(event) => setResult(event.target.value)}
            >
              <option value="qualified">合格</option>
              <option value="unqualified">不合格</option>
            </select>
          </label>
        </div>
        <fieldset className="text-sm">
          <legend className="mb-1 text-muted-foreground">关联检验批</legend>
          {data.lots.length === 0 ? (
            <p className="text-muted-foreground">暂无可关联的检验批。</p>
          ) : (
            <div className="flex flex-wrap gap-3">
              {data.lots.map((lot) => (
                <label key={lot.id} className="flex items-center gap-1">
                  <input
                    type="checkbox"
                    aria-label={`验收检验批 ${lot.code}`}
                    checked={lotIds.includes(lot.id)}
                    onChange={(event) =>
                      setLotIds((current) =>
                        event.target.checked
                          ? [...current, lot.id]
                          : current.filter((id) => id !== lot.id),
                      )
                    }
                  />
                  {lot.code} {lot.name}（{LOT_STATUS_LABELS[lot.status]}）
                </label>
              ))}
            </div>
          )}
        </fieldset>
        {unqualifiedLots.length > 0 ? (
          <p className="text-xs text-amber-600">
            有 {unqualifiedLots.length} 个已选检验批未达到合格状态，只能登记为验收不合格。
          </p>
        ) : null}
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">验收意见</span>
          <textarea
            aria-label="验收意见"
            className="h-16 w-full rounded border px-2 py-1"
            value={opinion}
            onChange={(event) => setOpinion(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-muted-foreground">遗留问题</span>
          <textarea
            aria-label="遗留问题"
            className="h-16 w-full rounded border px-2 py-1"
            value={remainingIssues}
            onChange={(event) => setRemainingIssues(event.target.value)}
          />
        </label>
        {formError ? (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        ) : null}
        <Button type="button" size="sm" disabled={saving} onClick={() => void submit()}>
          {saving ? "提交中…" : "保存验收记录"}
        </Button>
      </div>

      {detail ? (
        <DetailPanel title={`验收记录详情 ${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="层级">
            {ACCEPTANCE_LEVELS.find((item) => item.value === detail.level)?.label ?? detail.level}
          </DetailRow>
          <DetailRow label="名称">{detail.name}</DetailRow>
          <DetailRow label="验收人员">{detail.inspector}</DetailRow>
          <DetailRow label="验收日期">{detail.accepted_at}</DetailRow>
          <DetailRow label="验收结果">
            <StatusPill
              toneMap={ACCEPTANCE_RESULT_TONES}
              labelMap={ACCEPTANCE_RESULT_LABELS}
              status={detail.result}
            />
          </DetailRow>
          <DetailRow label="关联检验批">{detail.lot_codes.join("、") || "-"}</DetailRow>
          <DetailRow label="关联问题">{detail.related_issue_ids.join("、") || "无"}</DetailRow>
          <DetailRow label="验收意见">{detail.opinion}</DetailRow>
          <DetailRow label="遗留问题">{detail.remaining_issues || "-"}</DetailRow>
        </DetailPanel>
      ) : null}

      {loading && data.acceptances.length === 0 ? (
        <p className="text-sm text-muted-foreground">正在加载验收记录…</p>
      ) : data.acceptances.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          当前项目还没有工程质量验收记录。
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label="验收记录列表" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">编号</th>
                <th className="p-2">名称</th>
                <th className="p-2">层级</th>
                <th className="p-2">验收日期</th>
                <th className="p-2">结果</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.acceptances.map((item) => (
                <tr key={item.id} className="border-t">
                  <td className="p-2">{item.code}</td>
                  <td className="p-2">{item.name}</td>
                  <td className="p-2">
                    {ACCEPTANCE_LEVELS.find((levelItem) => levelItem.value === item.level)?.label ??
                      item.level}
                  </td>
                  <td className="p-2">{item.accepted_at}</td>
                  <td className="p-2">
                    <StatusPill
                      toneMap={ACCEPTANCE_RESULT_TONES}
                      labelMap={ACCEPTANCE_RESULT_LABELS}
                      status={item.result}
                    />
                  </td>
                  <td className="p-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setDetail(item)}
                    >
                      详情
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
