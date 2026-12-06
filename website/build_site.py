"""Build the static docs website (ticket 09) from the markdown sources.

Run: python build_site.py   (from the website/ directory)
Output: index.html, spec.html, research.html, adr.html, tickets.html
"""
from __future__ import annotations

import os
import re
import sys

import markdown

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

NAV = [
    ("index", "概览"),
    ("spec", "工程规格书"),
    ("research", "调研报告"),
    ("adr", "架构决策 ADR"),
    ("tickets", "工单"),
]

MD = markdown.Markdown(extensions=["tables", "fenced_code"])


def render_md(text: str) -> str:
    text = text.replace("- [ ]", "- [X-MARKER]")
    html = MD.convert(text)
    html = html.replace("[X-MARKER]", '<span class="box"></span>')
    html = html.replace("**Status:** ready-for-agent",
                        "<strong>Status:</strong> <span class=\"badge\">ready-for-agent</span>")
    MD.reset()
    return html


def template(title: str, page: str, body: str) -> str:
    nav = []
    for key, label in NAV:
        cls = " active" if key == page else ""
        nav.append(f'<a href="{key}.html" class="{cls.strip()}">{label}</a>')
    sidebar = '\n'.join(nav)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title} · 口琴谱转换引擎</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<header class="topbar">
  <span class="mark"></span>
  <span class="brand">Harmonica Tab Engine</span>
  <span class="brand-sub">口琴谱转换引擎</span>
  <span class="spacer"></span>
  <span class="docs-tag">工程文档</span>
</header>
<nav class="sidebar">
  <div class="sec">文档</div>
{sidebar}
  <div class="foot">v1 工程规格 · 2026-08-08<br>data verified against primary sources</div>
</nav>
<main><div class="content">
{body}
</div></main>
</body>
</html>"""


def read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def build_index() -> str:
    decisions = [
        ("D1", "文档定位", "工程规格书；音频识别仅简版预留"),
        ("D2", "架构", "统一管线 + 三个目标后端，各配独立查表"),
        ("D3", "弯音等级", "十孔默认 L2，L1 可配置，L3 关闭"),
        ("D4", "缺音处理", "四级决策链：八度移位→换把位/换琴→改音→硬告警，改音必高亮"),
        ("D5", "旋律提取", "默认最高声部、用户可点选；伴奏可选加入"),
        ("D6", "转调语义", "「转调」与「换琴/换把位」为两个独立功能"),
        ("D7", "输入格式", "MusicXML 主 + MIDI 辅 + ABC 可选；OMR/吉他 tab v2"),
        ("D8", "文档形态", "含数据模型、管线伪代码、函数签名，核心数据结构为可达性矩阵"),
        ("D9", "验证", "不变式清单 + 金标准用例表 + 边界用例 + 复核流程"),
    ]
    rows = "\n".join(
        f"<tr><td><code>{d}</code></td><td>{t}</td><td>{c}</td></tr>"
        for d, t, c in decisions)

    tickets = [
        ("01", "查表数据层", "三套可达性矩阵与查询 API", "None — 可立即开始"),
        ("02", "输入解析层", "MusicXML/MIDI/ABC → 音符流", "None — 可立即开始"),
        ("03", "半音阶后端", "端到端转换（第一条垂直切片）", "01, 02"),
        ("04", "高亮列表与复核", "改音/弯音/拆解三表 + 确认流程", "03"),
        ("05", "十孔后端", "弯音表 + 缺音四级决策链", "01, 04"),
        ("06", "复音后端", "音集校验 + 换琴决策", "01, 04"),
        ("07", "转调与换琴引擎", "转调 + 琴键×把位候选排序", "03, 05, 06"),
        ("08", "验证基建", "金标准 T1–T10 + 不变式 I1–I4", "03, 05, 06, 07"),
        ("09", "工程文档网站", "绿色简洁主题静态站", "None — 可立即开始"),
    ]
    cards = "\n".join(
        f"""<div class="ticket-card card">
          <div class="tno">工单 {n}</div>
          <h3>{t}</h3>
          <p style="font-size:13px;color:var(--text-soft)">{d}</p>
          <div class="blocked">Blocked by: {b}</div>
          <div style="margin-top:8px"><span class="badge">ready-for-agent</span></div>
        </div>"""
        for n, t, d, b in tickets)

    docs = "\n".join(
        f"""<a class="doc-card" href="{href}">
          <div class="dname">{name}</div>
          <div class="ddesc">{desc}</div>
          <div class="dmeta">{meta}</div>
        </a>"""
        for href, name, desc, meta in [
            ("spec.html", "工程规格书 v1", "管线、三大后端查表、转调引擎、缺音决策链、验证方案",
             "docs/research/harmonica-tab-engine-spec.md"),
            ("research.html", "乐理与工程可行性调研", "一手来源核实的事实与风险分析", "调研报告"),
            ("adr.html", "架构决策记录", "转调拆分 / 弯音等级 / 显式告警", "docs/adr/0001–0003"),
            ("tickets.html", "工单 01–09", "垂直切片 + 阻塞关系 + 验收标准", "docs/plan"),
        ])

    body = f"""
<div class="hero">
  <h1>口琴谱转换引擎</h1>
  <div class="lead">把钢琴谱/吉他谱（MusicXML / MIDI / ABC）确定性转换为三种目标口琴谱：半音阶、十孔、复音。符号到符号的确定性映射，查表驱动，无需机器学习。</div>
  <div class="accent-line"></div>
</div>

<div class="note">状态：规格书评审定稿 · 引擎 v1 已实现（86 项测试通过）· 工单已发布 · 本文档站为工单 09 交付物</div>

<h2>设计决策</h2>
<table>
<thead><tr><th>编号</th><th>决策点</th><th>结论</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>

<h2>工单（垂直切片）</h2>
<div class="grid">
{cards}
</div>

<h2>文档</h2>
<div class="docs-grid">
{docs}
</div>
"""
    return body


def build_spec() -> str:
    md_text = read(os.path.join(ROOT, "docs", "research", "harmonica-tab-engine-spec.md"))
    return render_md(md_text)


def build_research() -> str:
    md_text = read(os.path.join(ROOT, "docs", "research", "harmonica-tab-conversion-research.md"))
    return render_md(md_text)


def build_adr() -> str:
    parts = []
    for i in (1, 2, 3):
        path = os.path.join(ROOT, "docs", "adr", f"000{i}-")
        files = [f for f in os.listdir(os.path.dirname(path)) if f.startswith(f"000{i}-")]
        if not files:
            continue
        text = read(os.path.join(ROOT, "docs", "adr", files[0])).strip()
        if text.startswith("# "):
            text = "## " + text[2:]
        parts.append(text)
    return render_md("\n\n---\n\n".join(parts))


def build_tickets() -> str:
    issues_dir = os.path.join(ROOT, "docs", "plan", "issues")
    files = sorted(f for f in os.listdir(issues_dir) if f.endswith(".md"))
    parts = []
    for f in files:
        text = read(os.path.join(issues_dir, f)).strip()
        if text.startswith("# "):
            text = "## " + text[2:]
        parts.append(text)
    return render_md("\n\n---\n\n".join(parts))


def main() -> None:
    pages = {
        "index": ("概览", build_index()),
        "spec": ("工程规格书", build_spec()),
        "research": ("调研报告", build_research()),
        "adr": ("架构决策 ADR", build_adr()),
        "tickets": ("工单", build_tickets()),
    }
    for key, (label, body) in pages.items():
        out = os.path.join(HERE, f"{key}.html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(template(f"{label} - " if key != "index" else "", key, body))
        print(f"wrote {out} ({os.path.getsize(out)} bytes)")


if __name__ == "__main__":
    sys.exit(main())
