#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
to_markdown.py —— 把采集到的指导案例原始 HTML 直接转存为 Markdown 文件

规则（与本仓库 README 一致）：
  * 案例正文写法已很规范，仅做 HTML → Markdown 的必要格式转换，不改动文字内容；
  * 案件名称保留原来的案例名称（YAML title 与正文一级标题均为原始名称）；
  * 本数据源不需要再脱敏，输出不做任何主体名称替换；
  * 每个文件增加 YAML Front Matter 元信息。

输入：raw/<doc_id>.html、reports/manifest.json
输出：data/GC-<案号>.md、reports/validation.json
零第三方依赖；解析与转换函数复用 scripts/parse.py。
"""

import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse as base  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW, DATA, REPORTS = ROOT / "raw", ROOT / "data", ROOT / "reports"
CST = timezone(timedelta(hours=8))
PIPELINE_VERSION = "2.0"
CASE_NO_RE = re.compile(r"(?:指导性案例|指导案例)\s*(\d+)\s*号")
CAUSE_RE = re.compile(r"([\u4e00-\u9fa5]{2,30}?纠纷)")
IP_WORDS = ("专利", "商标", "著作权", "软件", "植物新品种", "技术秘密", "商业秘密",
            "不正当竞争", "知识产权", "集成电路", "恶意提起知识产权诉讼")


def yaml_quote(v: str) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def front_matter(meta: dict) -> str:
    lines = ["---"]
    for k in ("doc_id", "case_number", "title", "case_cause", "domain", "source_org",
              "source_channel", "source_url", "publish_date", "publish_time", "list_date",
              "collected_at", "pipeline_version", "language", "desensitized",
              "desensitization_scheme", "word_count", "content_sha256"):
        v = meta[k]
        if isinstance(v, bool):
            lines.append(f"{k}: {'true' if v else 'false'}")
        elif isinstance(v, int):
            lines.append(f"{k}: {v}")
        else:
            lines.append(f"{k}: {yaml_quote(v)}")
    lines.append("tags:")
    for t in meta["tags"]:
        lines.append(f"  - {yaml_quote(t)}")
    lines.append("---")
    return "\n".join(lines)


def guess_cause(title: str) -> str:
    cands = CAUSE_RE.findall(title)
    return cands[-1] if cands else ""


def main() -> int:
    for d in (DATA, REPORTS):
        d.mkdir(parents=True, exist_ok=True)
    mf = REPORTS / "manifest.json"
    if not mf.exists():
        print("缺少 reports/manifest.json，请先运行 scripts/collect.py", file=sys.stderr)
        return 1
    manifest = json.loads(mf.read_text(encoding="utf-8"))
    items = [x for x in manifest["items"]
             if x["fetch_status"] == "ok" and (RAW / f"{x['doc_id']}.html").exists()]

    written, hashes, fm_ok = [], [], 0
    for it in items:
        raw_path = RAW / f"{it['doc_id']}.html"
        doc = base.parse_detail(raw_path.read_text(encoding="utf-8", errors="replace"))
        body = base.html_to_text(doc["body_html"])
        if not body:
            print(f"[跳过] {it['doc_id']} 正文为空", flush=True)
            continue
        # 案件名称：保留原来的案例名称
        title = doc["title"] or it["title"]
        case_m = CASE_NO_RE.search(title)
        case_no = case_m.group(1) if case_m else it["doc_id"]
        content = f"# {title}\n\n{body}\n"
        meta = {
            "doc_id": f"GC-{case_no}",
            "case_number": case_no,
            "title": title,
            "case_cause": guess_cause(title),
            "domain": "知识产权" if any(w in title for w in IP_WORDS) else "综合",
            "source_org": doc["source"] or "最高人民法院",
            "source_channel": "最高人民法院官网-指导案例栏目",
            "source_url": it["url"],
            "publish_date": (doc["publish_time"][:10] or it["list_date"]),
            "publish_time": doc["publish_time"],
            "list_date": it["list_date"],
            "collected_at": it["fetched_at"],
            "pipeline_version": PIPELINE_VERSION,
            "language": "zh-CN",
            "desensitized": False,
            "desensitization_scheme": "none",
            "word_count": len(re.sub(r"\s", "", body)),
            "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "tags": base.extract_tags(body),
        }
        out = front_matter(meta) + "\n\n" + content
        path = DATA / f"GC-{case_no}.md"
        path.write_text(out, encoding="utf-8")
        if out.startswith("---\n") and "\n---\n" in out[4:]:
            fm_ok += 1
        written.append({"file": f"data/GC-{case_no}.md", "case_number": case_no,
                        "source_doc_id": it["doc_id"], "word_count": meta["word_count"]})
        hashes.append(meta["content_sha256"])

    report = {
        "pipeline_version": PIPELINE_VERSION,
        "generated_at": datetime.now(CST).isoformat(timespec="seconds"),
        "source": manifest["source_name"],
        "source_entry": manifest["source_entry"],
        "source_total_articles": manifest.get("source_total_articles"),
        "collect_mode": manifest.get("mode", "full"),
        "new_items_this_run": manifest.get("new_items_this_run"),
        "output_files": len(written),
        "yaml_front_matter_complete": fm_ok,
        "unique_content_hashes": len(set(hashes)),
        "desensitized": False,
        "case_names_preserved": True,
        "total_chars": sum(w["word_count"] for w in written),
        "files": written,
    }
    (REPORTS / "validation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[完成] 转存 {len(written)} 个 Markdown 文件；YAML FM {fm_ok}/{len(written)}；"
          f"未脱敏、案件名称保留；报告 reports/validation.json", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
