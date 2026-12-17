#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
parse.py —— 详情页解析与 HTML → Markdown 转换（基础模块，零第三方依赖）

本数据源案例正文写法规范，因此只做必要的格式转换，不改动文字内容、不做脱敏。
供 scripts/to_markdown.py 调用。
"""

import html as html_lib
import re

TITLE_RE = re.compile(r'<div\s+class="title">\s*(.*?)\s*</div>', re.S)
SOURCE_RE = re.compile(r"来源：\s*([^<\r\n]+)")
PUBTIME_RE = re.compile(r"发布时间：\s*(\d{4}-\d{2}-\d{2}[^<\r\n]*)")
TXT_START_RE = re.compile(r'<div\s+class="txt_txt"\s*>')
TAG_RE = re.compile(r"<[^>]+>")
BR_RE = re.compile(r"<br\s*/?>", re.I)
BLOCK_END_RE = re.compile(r"</(?:div|p|li|tr|h[1-6]|table)\s*>", re.I)

SECTION_NAMES = ("关键词", "裁判要点", "基本案情", "裁判结果", "裁判理由",
                 "相关法条", "生效裁判审判人员", "指导案例", "案例注解")
SECTION_LINE_RE = re.compile(r"^(?:" + "|".join(SECTION_NAMES) + r")$")
SECTION_RE = re.compile(r"【([^】]{2,20})】")
NOISE_LINE_RE = re.compile(r"^(?:责任编辑|打印本页|关闭窗口|分享到|字体：|【字体|来源：|发布时间：)\s*")
INVISIBLE = dict.fromkeys(map(ord, "\r\u3000\xa0\u200b\u200e\u200f\ufeff\t"), " ")
BROKEN_SUFFIX = ("有限公司|股份有限公司|有限责任公司|研究所|研究院|设计院|事务所|中心|"
                 "集团|协会|学会|大学|学院|医院|银行|合作社|工作室|人民法院|检察院|知识产权局")
BROKEN_LINE_RE = re.compile(r"([\u4e00-\u9fa5某]{2,24})\n((?:" + BROKEN_SUFFIX + r")[^\n]{0,12})")


def extract_div_block(doc: str, start_pos: int) -> str:
    """按 div 深度截取 <div class="txt_txt"> 的 innerHTML，正确处理嵌套 div。"""
    depth = 1
    div_re = re.compile(r"</?div\b[^>]*>", re.I)
    for m in div_re.finditer(doc, start_pos):
        if m.group(0).lower().startswith("</"):
            depth -= 1
            if depth == 0:
                return doc[start_pos:m.start()]
        else:
            depth += 1
    return doc[start_pos:]


def parse_detail(doc: str) -> dict:
    m = TITLE_RE.search(doc)
    title = html_lib.unescape(TAG_RE.sub("", m.group(1))).strip() if m else ""
    sm = SOURCE_RE.search(doc)
    source = html_lib.unescape(sm.group(1)).strip() if sm else ""
    pm = PUBTIME_RE.search(doc)
    pubtime = pm.group(1).strip() if pm else ""
    tm = TXT_START_RE.search(doc)
    body = extract_div_block(doc, tm.end()) if tm else ""
    return {"title": title, "source": source, "publish_time": pubtime, "body_html": body}


def html_to_text(body_html: str) -> str:
    """HTML → Markdown：去标签、还原实体、规范空白、章节标题化、回接跨行断词。"""
    s = body_html
    s = BR_RE.sub("\n", s)
    s = BLOCK_END_RE.sub("\n", s)
    s = re.sub(r"<script\b.*?</script>|<style\b.*?</style>", "", s, flags=re.S | re.I)
    s = TAG_RE.sub("", s)
    s = html_lib.unescape(s)
    s = s.translate(INVISIBLE).replace("\u00a0", " ")
    lines = []
    for raw in s.split("\n"):
        line = re.sub(r"[ ]{2,}", " ", raw).strip()
        line = SECTION_RE.sub(lambda mm: "\n## " + mm.group(1) + "\n", line)
        for part in line.split("\n"):
            part = part.strip()
            if not part or NOISE_LINE_RE.match(part):
                continue
            if SECTION_LINE_RE.match(part):
                part = "## " + part
            lines.append(part)
    out, prev_blank = [], False
    for line in lines:
        if not line:
            if not prev_blank:
                out.append("")
            prev_blank = True
        else:
            out.append(line)
            prev_blank = False
    text = "\n".join(out).strip()
    for _ in range(2):
        joined = BROKEN_LINE_RE.sub(r"\1\2", text)
        if joined == text:
            break
        text = joined
    return text


def extract_tags(text: str) -> list:
    m = re.search(r"##\s*关键词\s*\n([^\n]{2,120})", text)
    if not m:
        return ["指导性案例"]
    tags = ["指导性案例"]
    for r in re.split(r"[/、，,；;|]", m.group(1)):
        r = r.strip()
        if r and len(r) <= 20 and r not in tags:
            tags.append(r)
        if len(tags) >= 5:
            break
    return tags
