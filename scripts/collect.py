#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
collect.py —— 阶段一：列表页解析 + 详情页采集（零第三方依赖）

数据源：中华人民共和国最高人民法院「指导案例」栏目
        https://www.court.gov.cn/shenpan/gengduo/77.html

方法：
  1. 按栏目分页规则构造列表页 URL（77.html / 77_2.html / ...）；
  2. 用 urllib 发起带 UA 的 HTTP GET，限速 + 重试 + 超时；
  3. 正则解析列表条目（详情页 URL、完整标题、列表日期），按 doc_id 去重；
  4. 逐条抓取详情页，原始 HTML 落盘至 raw/，并生成 manifest.json 采集清单。

用法：
  python3 scripts/collect.py --pages 15 --limit 300 --delay 0.6   # 首次全量（293 篇）
  python3 scripts/collect.py --pages 3 --incremental                # 每 2 个月增量采集
"""

import argparse
import hashlib
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
REPORTS = ROOT / "reports"

BASE = "https://www.court.gov.cn"
LIST_FIRST = BASE + "/shenpan/gengduo/77.html"
LIST_N = BASE + "/shenpan/gengduo/77_{page}.html"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

# 列表条目：<a title="..." target="_blank" href="/shenpan/xiangqing/490521.html">...</a><i class="date">2026-02-28</i>
ITEM_RE = re.compile(
    r'<a\s+title="(?P<title>[^"]+)"[^>]*?href="(?P<path>/shenpan/xiangqing/\d+\.html)"'
    r'[^>]*>.*?</a>\s*<i\s+class="date">(?P<date>\d{4}-\d{2}-\d{2})</i>',
    re.S,
)
DETAIL_ID_RE = re.compile(r"/shenpan/xiangqing/(\d+)\.html")
COUNT_RE = re.compile(r'共<span class="num">(\d+)</span>篇文章')

CST = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def fetch(url: str, retries: int = 3, timeout: int = 25) -> bytes:
    """带 UA、重试与指数退避的 HTTP GET。"""
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": UA,
                    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status}")
                return resp.read()
        except (urllib.error.URLError, OSError, RuntimeError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(1.2 * attempt + random.random() * 0.4)
    raise RuntimeError(f"抓取失败（重试 {retries} 次）：{url} -> {last_err}")


def decode(data: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_list(html: str) -> list:
    items = []
    for m in ITEM_RE.finditer(html):
        path = m.group("path")
        doc_id = DETAIL_ID_RE.search(path).group(1)
        items.append({
            "doc_id": doc_id,
            "title": m.group("title").strip(),
            "url": BASE + path,
            "list_date": m.group("date"),
        })
    return items


def list_url(page: int) -> str:
    return LIST_FIRST if page == 1 else LIST_N.format(page=page)


def main() -> int:
    ap = argparse.ArgumentParser(description="最高人民法院指导案例采集器")
    ap.add_argument("--pages", type=int, default=2, help="采集列表页数（共 15 页）")
    ap.add_argument("--limit", type=int, default=40, help="最多抓取详情页数量")
    ap.add_argument("--delay", type=float, default=0.6, help="相邻请求间隔（秒）")
    ap.add_argument("--incremental", action="store_true",
                    help="增量模式：仅采集较上一次（reports/manifest.json）新增的案例")
    args = ap.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    # 增量模式：以已有采集台账为基线，只抓取尚未收录的详情页
    known_ids, old_items = set(), []
    mf_path = REPORTS / "manifest.json"
    if args.incremental and mf_path.exists():
        old = json.loads(mf_path.read_text(encoding="utf-8"))
        old_items = old.get("items", [])
        known_ids = {x["doc_id"] for x in old_items if x["fetch_status"] == "ok"}
        print(f"[增量] 基线已收录 {len(known_ids)} 篇", flush=True)

    total_articles = None
    entries = []
    seen = set()

    for page in range(1, args.pages + 1):
        url = list_url(page)
        print(f"[列表] 第 {page}/{args.pages} 页 {url}", flush=True)
        html = decode(fetch(url))
        (RAW / f"list_{page}.html").write_text(html, encoding="utf-8")
        if total_articles is None:
            m = COUNT_RE.search(html)
            total_articles = int(m.group(1)) if m else None
        for it in parse_list(html):
            if it["doc_id"] not in seen:
                seen.add(it["doc_id"])
                it["list_page"] = page
                entries.append(it)
        time.sleep(args.delay)

    print(f"[列表] 共 {total_articles} 篇文章；解析到 {len(entries)} 条不重复详情链接", flush=True)
    if args.incremental:
        entries = [x for x in entries if x["doc_id"] not in known_ids]
        print(f"[增量] 新增 {len(entries)} 篇，其余跳过", flush=True)
    entries = entries[: args.limit]

    manifest = []
    for idx, it in enumerate(entries, 1):
        raw_path = RAW / f"{it['doc_id']}.html"
        try:
            data = fetch(it["url"])
            raw_path.write_bytes(data)
            status, err = "ok", ""
            print(f"[详情] ({idx}/{len(entries)}) {it['doc_id']} {len(data)}B  {it['title'][:42]}", flush=True)
        except RuntimeError as exc:
            status, err, data = "failed", str(exc), b""
            print(f"[详情] ({idx}/{len(entries)}) {it['doc_id']} 失败：{err}", flush=True)
        manifest.append({
            **it,
            "fetch_status": status,
            "error": err,
            "http_bytes": len(data),
            "raw_file": f"raw/{it['doc_id']}.html",
            "raw_sha256": hashlib.sha256(data).hexdigest(),
            "fetched_at": now_iso(),
        })
        time.sleep(args.delay)

    out = {
        "source_name": "中华人民共和国最高人民法院 - 指导案例",
        "source_entry": LIST_FIRST,
        "source_pages": args.pages,
        "source_total_articles": total_articles,
        "collector": "scripts/collect.py",
        "pipeline_version": "1.0",
        "mode": "incremental" if args.incremental else "full",
        "collected_at": now_iso(),
        "request_policy": {
            "method": "HTTP GET (urllib, stdlib)",
            "user_agent": UA,
            "retries": 3,
            "timeout_seconds": 25,
            "delay_seconds": args.delay,
        },
        "items": old_items + manifest if args.incremental else manifest,
        "new_items_this_run": len(manifest),
    }
    (REPORTS / "manifest.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    ok = sum(1 for x in manifest if x["fetch_status"] == "ok")
    print(f"[完成] 成功 {ok}/{len(manifest)}；清单 reports/manifest.json；原始页 raw/", flush=True)
    return 0 if ok == len(manifest) else 1


if __name__ == "__main__":
    sys.exit(main())
