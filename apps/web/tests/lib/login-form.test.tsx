import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoginForm } from "@/components/auth/login-form";

function submitWith(username: string, password: string) {
  fireEvent.change(screen.getByLabelText(/账号/), { target: { value: username } });
  fireEvent.change(screen.getByLabelText(/密码/), { target: { value: password } });
  fireEvent.click(screen.getByRole("button", { name: "登录" }));
}

describe("登录页", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("认证服务不可达时明确显示服务暂不可用", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));

    render(<LoginForm />);
    submitWith("tester", "password123");

    expect(await screen.findByText("认证服务暂不可用")).toBeInTheDocument();
    expect(screen.getByText(/后端登录接口尚未实现或当前不可达/)).toBeInTheDocument();
  });

  it("登录接口 404 时同样显示服务暂不可用", async () => {
    vi.stubGlobal("fetch", () =>
      Promise.resolve(
        new Response(JSON.stringify({ error: { code: "NOT_FOUND" } }), {
          status: 404,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    render(<LoginForm />);
    submitWith("tester", "password123");

    expect(await screen.findByText("认证服务暂不可用")).toBeInTheDocument();
  });

  it("本地校验不通过时不发起请求", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    render(<LoginForm />);
    submitWith("", "123");

    expect(await screen.findByText("请输入账号")).toBeInTheDocument();
    expect(screen.getByText("密码至少 8 位")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
