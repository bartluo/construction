FROM node:22-bookworm-slim AS deps
# 与本地 packageManager 字段保持同一 pnpm 主版本，避免版本漂移改变构建行为
RUN corepack enable && corepack prepare pnpm@11.25.0 --activate
WORKDIR /app
COPY package.json ./
# 容器内为独立单包，显式允许依赖构建脚本（esbuild），绕过交互式审批
RUN pnpm install --no-frozen-lockfile --config.dangerouslyAllowAllBuilds=true

FROM node:22-bookworm-slim AS builder
RUN corepack enable && corepack prepare pnpm@11.25.0 --activate
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

FROM node:22-bookworm-slim AS runner
WORKDIR /app
ENV NODE_ENV=production
RUN groupadd -g 1001 nodejs && useradd -u 1001 -g nodejs nextjs
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
USER nextjs
EXPOSE 3000
CMD ["node", "server.js"]
