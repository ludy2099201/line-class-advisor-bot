/**
 * Railway Infrastructure as Code 設定（取代已棄用的 railway.toml / railway.worker.toml，
 * Config as Code 硬截止日為 2027-01-01）。
 *
 * 切換前注意事項：
 * 1. 本檔僅在透過 Railway CLI 執行 `railway config plan` / `railway config apply` 時生效，
 *    Railway 部署時不會自動讀取 `.railway/`。
 * 2. 執行 `railway config apply` 前，務必先跑 `railway config plan` 確認
 *    `web`、`worker`、`redis` 名稱與線上 Railway Canvas 一致，避免誤刪或重建既有服務。
 * 3. 完成 `railway config migrate cutover` 前，請勿刪除根目錄的
 *    `railway.toml` 與 `railway.worker.toml`。
 */
import { defineRailway, github, project, redis, service } from "railway/iac";

const REPO = "ludy2099201/line-class-advisor-bot";

export default defineRailway((ctx) => {
  const cache = redis("redis");

  const web = service("web", {
    source: github(REPO, { branch: "main" }),
    build: {
      builder: "RAILPACK",
    },
    deploy: {
      startCommand: "gunicorn main:app --config gunicorn.conf.py",
      healthcheckPath: "/readyz",
      healthcheckTimeout: 30,
      restartPolicyType: "ON_FAILURE",
      restartPolicyMaxRetries: 3,
    },
  });

  const worker = service("worker", {
    source: github(REPO, { branch: "main" }),
    build: {
      builder: "RAILPACK",
    },
    deploy: {
      startCommand: "python worker.py",
      restartPolicyType: "ON_FAILURE",
      restartPolicyMaxRetries: 3,
    },
  });

  return project(ctx.projectName ?? "line-class-advisor-bot", {
    resources: [cache, web, worker],
  });
});
