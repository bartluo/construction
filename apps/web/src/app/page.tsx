import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function HomePage() {
  const env = process.env.NEXT_PUBLIC_APP_ENV ?? "development";

  return (
    <div className="space-y-6">
      <section className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Construction PM</h1>
        <p className="text-muted-foreground">工程建设项目管理系统</p>
      </section>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>当前环境</CardTitle>
          </CardHeader>
          <CardContent>
            <p data-testid="env" className="font-medium">
              {env}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>当前阶段</CardTitle>
          </CardHeader>
          <CardContent>
            <p data-testid="stage" className="font-medium">
              P0-A 工程基线
            </p>
          </CardContent>
        </Card>
      </div>

      <Button variant="outline" disabled>
        业务功能将在后续阶段开放
      </Button>
    </div>
  );
}
