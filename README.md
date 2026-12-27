# LINE Class Advisor Bot — 補習班 AI 班主任

> 部署在 LINE 班級群組的 AI 助理，協助補習班老師維持群組秩序、自動回覆常見問題、查詢課表作業，以及偵測風險訊息。

[![Python](https://img.shields.io/badge/Python-3.11-blue)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-green)](https://flask.palletsprojects.com/)
[![Railway](https://img.shields.io/badge/Deploy-Railway-purple)](https://railway.com/)

---

## 功能特色

| 功能 | 說明 |
| :--- | :--- |
| **FAQ 自動回覆** | 從 Notion 資料庫比對關鍵字；無結果時由 Gemini 語意搜尋；仍無結果則轉真人 |
| **課表查詢** | 查詢今日／明日課程，依群組對應班級 |
| **作業與考試** | 查詢今日作業與近期考試範圍 |
| **請假引導** | 群組中僅給引導，詳細資料透過私訊收集，保護學生個資 |
| **課後筆記** | 僅管理員或授權教職員可在私訊新增、查詢學生課後筆記 |
| **風險偵測** | Gemini structured output 分析風險等級；高風險採固定安全文案並通知人工 |

## 設計原則

- **少說話、說對話**：不主動發言，只在被 @AI班主任 或輸入指令時回應
- **不公開個資**：成績、請假原因、繳費狀態一律不在群組揭露
- **不取代真人老師**：超出能力範圍或高風險事件一律交由人工處理
- **production fail-closed**：缺少 LINE、Notion、Gemini、管理員或 Redis 設定時不接受 production webhook

---

## 系統架構

```text
LINE Platform
  │ POST /linebot
  ▼
web service（Flask / Gunicorn）
  │ 驗證 raw body HMAC 簽章、解析 JSON、以 Redis 宣告 webhookEventId
  │ 成功後快速回覆 200
  ▼
Redis + RQ queue（預設 line_webhooks）
  ▼
worker service（python worker.py）
  │ LineRouter 分派
  ├─→ FAQ / 課表 / 作業 / 考試 / 請假 / 課後筆記 → Notion
  ├─→ FAQ fallback / 風險分類                     → Gemini
  └─→ 群組回覆 / 管理員告警                        → LINE Messaging API
```

web service 不直接在 HTTP request 內執行 Notion、Gemini 或 LINE side effect。`webhookEventId` 去重鎖與 RQ job dedup marker 預設保留 24 小時；整個 webhook job 預設 `WEBHOOK_JOB_MAX_RETRIES=0`，避免未知部分成功後重跑造成重複請假、筆記、警報或 LINE reply。

---

## 目錄結構

```text
line-class-advisor-bot/
├── main.py                    # WSGI 入口（gunicorn main:app）
├── worker.py                  # RQ worker 入口（python worker.py）
├── gunicorn.conf.py           # Gunicorn 設定
├── .railway/railway.ts        # Railway Infrastructure as Code 設定
├── railway.worker.toml        # 舊版 worker 設定；IaC 收尾前的過渡檔，勿再視為來源
├── Procfile                   # 本機/平台相容啟動指令
├── requirements.txt           # 執行依賴
├── requirements-dev.txt       # 測試與開發依賴
├── .env.example               # 環境變數範本
├── app/
│   ├── __init__.py            # Flask Application Factory
│   ├── config.py              # 環境變數設定與 production 必要項
│   ├── routes.py              # LINE Webhook、liveness/readiness/health
│   ├── webhook_jobs.py        # RQ worker job 與失敗審計
│   ├── handlers/              # router、FAQ、課表、作業、請假、筆記、風險 handler
│   ├── services/              # LINE、Notion、Gemini、webhook queue clients
│   └── utils/                 # session、event dedup、cache、安全工具
├── docs/
│   ├── DEPLOYMENT_AND_OPERATIONS_MANUAL.md
│   └── WEBHOOK_WORKER_DESIGN.md
├── scripts/
│   └── validate_notion_schema.py
└── tests/
```

---

## 快速開始（本地開發）

### 1. 建立環境

```bash
cp .env.example .env
# 編輯 .env，本地開發請使用測試用 token；不要填入 production secret
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

### 2. 執行測試與語法檢查

```bash
python -m compileall -q app scripts main.py worker.py
pytest -q
```

### 3. 啟動 web 與 worker

webhook side effect 已移至 RQ worker；若要本機 end-to-end 測試，請啟動 Redis，並讓 web 與 worker 使用相同的 `REDIS_URL` 和 `WEBHOOK_QUEUE_NAME`。

```bash
redis-server --daemonize yes
REDIS_URL=redis://localhost:6379/0 gunicorn main:app --config gunicorn.conf.py
REDIS_URL=redis://localhost:6379/0 python worker.py
```

### 4. 設定 LINE Webhook

使用 [ngrok](https://ngrok.com/) 建立公開 URL：

```bash
ngrok http 5000
```

在 LINE Developers Console 將 Webhook URL 設為：

```text
https://<your-ngrok-url>/linebot
```

---

## Railway production 架構

production 由三個 Railway resource 組成：

| Service / resource | 啟動或映像 | 對外暴露 | 職責 |
| :--- | :--- | :--- | :--- |
| `web` | `gunicorn main:app --config gunicorn.conf.py` | 是 | LINE webhook ingress、驗簽、去重、入列、`/livez` `/readyz` `/health` |
| `line-class-advisor-bot` | `python worker.py` | 否 | RQ worker，執行 router、Notion、Gemini、LINE side effect |
| `Redis` | `redis:8.2` + volume | private network | session、event dedup、RQ queue、低敏感快取 |

`.railway/railway.ts` 是 Railway Infrastructure as Code 的版本化設定。它不會在一般 Git push deploy 時自動套用；必須由授權維運人員使用 Railway CLI 執行：

```bash
railway config plan
# 確認 diff 只包含預期變更後，才能由核准人員執行 apply/cutover
```

根目錄 `railway.worker.toml` 是 IaC 遷移收尾前保留的過渡檔。不要再以它或 Railway Dashboard 手動設定作為長期來源；部署程序與 cutover 注意事項請依 [docs/DEPLOYMENT_AND_OPERATIONS_MANUAL.md](docs/DEPLOYMENT_AND_OPERATIONS_MANUAL.md)。

---

## 環境變數

完整說明見 `.env.example` 與部署手冊。production 核心必要項如下：

| 變數名稱 | 說明 |
| :--- | :--- |
| `APP_ENV` | production 必須為 `production` |
| `LINE_CHANNEL_ACCESS_TOKEN` | LINE Channel Access Token |
| `LINE_CHANNEL_SECRET` | LINE Channel Secret |
| `NOTION_API_TOKEN` | Notion Integration Token |
| `GEMINI_API_KEY` | Gemini API Key |
| `ADMIN_LINE_USER_ID` | 接收風險通知的主要管理員 LINE User ID |
| `REDIS_URL` | Redis 連線字串；production session、去重與 queue 必要 |
| `WEBHOOK_QUEUE_NAME` | web 與 worker 必須一致，預設 `line_webhooks` |
| `NOTION_DB_*` | 各功能使用的 Notion database ID |

其他常用設定：`LLM_MODEL`（預設 `gemini-3.1-flash-lite`）、`ADMIN_LINE_USER_IDS`、`STAFF_LINE_USER_IDS`、`WEBHOOK_JOB_TIMEOUT_SECONDS`、`WEBHOOK_JOB_MAX_RETRIES`、`SESSION_TTL_SECONDS`、低敏感資料快取 TTL。`NOTION_DB_STAFF` 目前是保留/遷移用設定，程式授權判斷使用 `ADMIN_LINE_USER_IDS` 與 `STAFF_LINE_USER_IDS`，不是讀取 Staff 資料庫。

### 健康檢查

| 端點 | 用途 |
| :--- | :--- |
| `/livez` | Flask process 存活檢查 |
| `/readyz` | production readiness；缺少必要設定時回 503，也是 Railway healthcheck 應使用的端點 |
| `/health` | 相容性診斷端點；即使 degraded 仍回 200，不應作為唯一 readiness 依據 |

`/readyz` 只回傳缺少設定的**名稱**，不會揭露 secret 值。

---

## Session 與 Redis 政策

- **development**：Redis 不可用時可使用 process-memory fallback，方便本機開發。
- **production**：Redis 是必要元件；session、event dedup 或 queue 不可用時 fail-closed，避免多實例狀態分裂與重複 side effect。
- Redis 內的低敏感快取只限 FAQ 與開課班級清單；學生筆記、請假、風險與群組識別資料不得進快取。

---

## Notion schema 驗證

`scripts/validate_notion_schema.py` 會以 Notion metadata API 檢查程式直接依賴的欄位名稱與型別；它只讀取 schema，不建立或修改資料。執行前請在受控環境載入 `NOTION_API_TOKEN` 與相關 `NOTION_DB_*` 設定：

```bash
python scripts/validate_notion_schema.py
# 若明確停用某功能，例如課後筆記：
python scripts/validate_notion_schema.py --skip NOTION_DB_NOTES
```

欄位 contract、`--only`/`--skip` 用法與變更流程請以 [docs/DEPLOYMENT_AND_OPERATIONS_MANUAL.md](docs/DEPLOYMENT_AND_OPERATIONS_MANUAL.md) 第 4 節為準。任何欄位名稱、型別或 option 變更都應先在 staging 驗證，再進 production 變更窗口。

---

## 授權

MIT License
