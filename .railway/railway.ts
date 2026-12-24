/**
 * Railway Infrastructure as Code 設定（取代已棄用的 railway.toml / railway.worker.toml，
 * Config as Code 硬截止日為 2027-01-01）。
 *
 * 對應線上專案：amused-laughter（production）
 * - web：Web / LINE Webhook service（公開網域由 Railway 自動管理）
 * - line-class-advisor-bot：背景 RQ Worker service（原綁定 /railway.worker.toml）
 * - Redis：Redis 8.2 與 5000 MB volume（us-east4-eqdc4a）
 *
 * 維運注意事項：
 * 1. 本檔僅在透過 Railway CLI 執行 `railway config plan` / `railway config apply` 時生效，
 *    Railway 部署時不會自動讀取 `.railway/`。
 * 2. 執行 `railway config apply` 前，務必先跑 `railway config plan` 確認 diff 僅套用預期變更。
 * 3. 根目錄 `railway.toml` 已移除；`railway.worker.toml` 僅為過渡檔。
 *    刪除前應確認 `railway config migrate status` 無剩餘 Config File path，
 *    且 `railway config plan` 顯示線上配置已一致。
 */
import { defineRailway, github, preserve, project, redis, service } from "railway/iac";

const REPO = "ludy2099201/line-class-advisor-bot";
const REGION = "us-east4-eqdc4a";

export default defineRailway((ctx) => {
  const cache = redis("Redis", {
    region: REGION,
    volume: {
      region: REGION,
      sizeMB: 5000,
    },
  });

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
    replicas: {
      [REGION]: 1,
    },
    env: {
      ADMIN_LINE_USER_ID: preserve(),
      APP_ENV: preserve(),
      GEMINI_API_KEY: preserve(),
      LINE_CHANNEL_ACCESS_TOKEN: preserve(),
      LINE_CHANNEL_SECRET: preserve(),
      LLM_MODEL: preserve(),
      NOTION_API_TOKEN: preserve(),
      NOTION_DB_CLASSES: preserve(),
      NOTION_DB_EXAMS: preserve(),
      NOTION_DB_FAQ: preserve(),
      NOTION_DB_HOMEWORK: preserve(),
      NOTION_DB_LINE_GROUPS: preserve(),
      NOTION_DB_NOTES: preserve(),
      NOTION_DB_SCHEDULE: preserve(),
      REDIS_URL: preserve(),
    },
  });

  const worker = service("line-class-advisor-bot", {
    source: github(REPO, { branch: "main" }),
    build: {
      builder: "RAILPACK",
    },
    deploy: {
      startCommand: "python worker.py",
      restartPolicyType: "ON_FAILURE",
      restartPolicyMaxRetries: 3,
    },
    replicas: {
      [REGION]: 1,
    },
    env: {
      ADMIN_LINE_USER_ID: preserve(),
      ADMIN_LINE_USER_IDS: preserve(),
      APP_ENV: preserve(),
      BOT_NAME: preserve(),
      CLASS_LIST_CACHE_TTL_SECONDS: preserve(),
      CRAM_SCHOOL_NAME: preserve(),
      FAQ_CACHE_TTL_SECONDS: preserve(),
      GEMINI_API_KEY: preserve(),
      LINE_CHANNEL_ACCESS_TOKEN: preserve(),
      LINE_CHANNEL_SECRET: preserve(),
      LLM_MODEL: preserve(),
      NOTION_API_TOKEN: preserve(),
      NOTION_DB_AI_ALERTS: preserve(),
      NOTION_DB_CLASSES: preserve(),
      NOTION_DB_EXAMS: preserve(),
      NOTION_DB_FAQ: preserve(),
      NOTION_DB_HOMEWORK: preserve(),
      NOTION_DB_LEAVES: preserve(),
      NOTION_DB_LINE_GROUPS: preserve(),
      NOTION_DB_NOTES: preserve(),
      NOTION_DB_SCHEDULE: preserve(),
      NOTION_DB_STAFF: preserve(),
      REDIS_URL: preserve(),
      SESSION_TTL_SECONDS: preserve(),
      STAFF_LINE_USER_IDS: preserve(),
      WEBHOOK_JOB_MAX_RETRIES: preserve(),
      WEBHOOK_JOB_RETRY_INTERVALS: preserve(),
      WEBHOOK_JOB_TIMEOUT_SECONDS: preserve(),
      WEBHOOK_QUEUE_NAME: preserve(),
    },
  });

  return project(ctx.projectName ?? "amused-laughter", {
    resources: [cache, web, worker],
  });
});
