import { PageHeader } from "@/components/ui/page-header";

export interface ModulePlaceholderProps {
  title: string;
  description: string;
  permission: string;
  planned?: readonly string[];
}

/**
 * 业务模块占位框架。
 * 只说明页面已就绪与计划能力，不展示任何虚构业务数据。
 */
export function ModulePlaceholder({
  title,
  description,
  permission,
  planned = [],
}: ModulePlaceholderProps) {
  return (
    <div className="space-y-4">
      <PageHeader title={title} description={description} />

      <div className="rounded-lg border bg-muted/20 p-6">
        <h2 className="text-sm font-semibold">页面框架已就绪</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          本轮只建立可运行的路由、布局与权限守卫，未接入业务接口，也不展示虚构数据。
        </p>
        <p className="mt-2 text-xs text-muted-foreground">
          所需权限点：<code className="rounded bg-muted px-1 py-0.5">{permission}</code>
        </p>

        {planned.length > 0 ? (
          <div className="mt-4">
            <p className="text-xs font-medium text-muted-foreground">计划能力（尚未实现）</p>
            <ul className="mt-1 list-inside list-disc text-sm text-muted-foreground">
              {planned.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </div>
  );
}
