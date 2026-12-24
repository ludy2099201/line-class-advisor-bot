#!/usr/bin/env python3
"""驗證直接依賴的 Notion 資料庫 schema；不建立或修改任何 Notion 資料。"""
import argparse
import os
from typing import Dict, Iterable, Sequence, Tuple

import requests

API_BASE = "https://api.notion.com/v1"
API_VERSION = "2022-06-28"

# (allowed Notion types, required)
# 必填欄位缺失會失敗；選填欄位只有存在但型別錯誤時才失敗。
PropertyContract = Tuple[set[str], bool]

# (environment variable, label, property name -> contract)
CONTRACTS: Iterable[Tuple[str, str, Dict[str, PropertyContract]]] = (
    (
        "NOTION_DB_FAQ",
        "FAQ",
        {
            "啟用": ({"checkbox"}, True),
            "問題": ({"title"}, True),
            "答案": ({"rich_text"}, True),
            "關鍵字": ({"rich_text", "multi_select"}, True),
        },
    ),
    (
        "NOTION_DB_CLASSES",
        "Classes",
        {
            "開課中": ({"checkbox"}, True),
            "班名": ({"title"}, True),
            "時段": ({"rich_text"}, True),
            "上課週幾": ({"multi_select"}, True),
        },
    ),
    (
        "NOTION_DB_LINE_GROUPS",
        "LINE Groups",
        {
            "群組名稱": ({"title"}, True),
            "LINE groupId": ({"rich_text"}, True),
            "對應班級": ({"rich_text"}, True),
            "啟用狀態": ({"select"}, True),
        },
    ),
    (
        "NOTION_DB_SCHEDULE",
        "Schedule",
        {
            "課程標題": ({"title"}, True),
            "上課時段": ({"date"}, True),
            "課程主題": ({"rich_text"}, False),
            "教室": ({"rich_text"}, False),
            "備註": ({"rich_text"}, False),
        },
    ),
    (
        "NOTION_DB_HOMEWORK",
        "Homework",
        {
            "作業名稱": ({"title"}, True),
            "截止日": ({"date"}, True),
            "班級": ({"rich_text"}, True),
            "科目": ({"select"}, False),
            "內容": ({"rich_text"}, False),
        },
    ),
    (
        "NOTION_DB_EXAMS",
        "Exams",
        {
            "考試名稱": ({"title"}, True),
            "考試日期": ({"date"}, True),
            "科目": ({"select"}, False),
            "範圍": ({"rich_text"}, False),
            "班級": ({"rich_text"}, False),
        },
    ),
    (
        "NOTION_DB_LEAVES",
        "Leaves",
        {
            "學生姓名": ({"title"}, True),
            "請假日期": ({"date"}, True),
            "原因": ({"rich_text"}, True),
            "登記來源": ({"select"}, True),
            "狀態": ({"status"}, True),
            "userId_hash": ({"rich_text"}, True),
        },
    ),
    (
        "NOTION_DB_AI_ALERTS",
        "AI Alerts",
        {
            "事件標題": ({"title"}, True),
            "類型": ({"select"}, True),
            "等級": ({"select"}, True),
            "摘要": ({"rich_text"}, True),
            "處理狀態": ({"status"}, True),
        },
    ),
    (
        "NOTION_DB_NOTES",
        "Notes",
        {
            "筆記標題": ({"title"}, True),
            "學生姓名": ({"rich_text"}, True),
            "記錄日期": ({"date"}, True),
            "課程": ({"rich_text"}, False),
            "老師": ({"rich_text"}, True),
            "學習表現": ({"select"}, True),
            "情緒狀態": ({"select"}, True),
            "筆記內容": ({"rich_text"}, True),
            "追蹤事項": ({"rich_text"}, False),
            "LINE 記錄者 userId": ({"rich_text"}, True),
        },
    ),
)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    env_names = [env_name for env_name, _, _ in CONTRACTS]
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--only", nargs="+", choices=env_names, metavar="NOTION_DB_*",
        help="只檢查指定的資料庫環境變數",
    )
    selection.add_argument(
        "--skip", nargs="+", choices=env_names, metavar="NOTION_DB_*",
        help="略過已停用功能的資料庫環境變數",
    )
    return parser.parse_args(argv)


def _selected_contracts(args: argparse.Namespace):
    if args.only:
        wanted = set(args.only)
        return [item for item in CONTRACTS if item[0] in wanted]
    if args.skip:
        skipped = set(args.skip)
        return [item for item in CONTRACTS if item[0] not in skipped]
    return list(CONTRACTS)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    token = os.environ.get("NOTION_API_TOKEN", "")
    if not token:
        print("schema_check status=failed reason=NOTION_API_TOKEN_missing")
        return 2

    headers = {"Authorization": f"Bearer {token}", "Notion-Version": API_VERSION}
    failures = []
    for env_name, label, properties in _selected_contracts(args):
        database_id = os.environ.get(env_name, "")
        if not database_id:
            failures.append(f"{label}:config_missing:{env_name}")
            continue
        try:
            response = requests.get(
                f"{API_BASE}/databases/{database_id}", headers=headers, timeout=15
            )
        except requests.RequestException:
            failures.append(f"{label}:metadata_unavailable")
            continue
        if response.status_code != 200:
            failures.append(f"{label}:metadata_unavailable:status_{response.status_code}")
            continue
        payload = response.json()
        actual = payload.get("properties", {})
        for property_name, (allowed_types, required) in properties.items():
            item = actual.get(property_name)
            if not item:
                if required:
                    failures.append(f"{label}:property_missing:{property_name}")
                continue
            if item.get("type") not in allowed_types:
                allowed = "/".join(sorted(allowed_types))
                failures.append(f"{label}:type_mismatch:{property_name}:expected_{allowed}:actual_{item.get('type')}")

    if failures:
        for failure in failures:
            print(f"schema_check status=failed reason={failure}")
        return 1
    print("schema_check status=passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
