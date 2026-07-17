from __future__ import annotations

import math
import textwrap
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "competition"
OUT_PATH = OUT_DIR / "作品设计实现方案-正式稿.docx"
MARKDOWN_PATH = OUT_DIR / "作品设计实现方案-正式稿.md"
FIGURE_DIR = OUT_DIR / "figures"


BLUE = RGBColor(46, 116, 181)
DARK_BLUE = RGBColor(31, 77, 120)
INK = RGBColor(0, 0, 0)
MUTED = RGBColor(90, 90, 90)
LIGHT_BLUE = "E8EEF5"
LIGHT_GRAY = "F4F6F9"
TEAL = "138A72"
GOLD = "C08A2E"
RED = "B94A48"
NAVY = "17365D"

EVIDENCE = {
    "profile_dimensions": 8,
    "base_agents": 13,
    "route_domains": 18,
    "api_endpoints": 82,
    "compose_services": 10,
    "test_files": 77,
    "student_profiles": 3,
    "profile_versions": 6,
    "knowledge_points": 51,
    "material_chunks": 236,
    "learning_paths": 13,
    "path_nodes": 149,
    "path_adjustments": 14,
    "resource_items": 108,
    "feedback_events": 43,
    "study_sessions": 281,
}

RESOURCE_COUNTS = {
    "讲解文档": 38,
    "练习题": 16,
    "思维导图": 16,
    "代码案例": 16,
    "教学视频": 16,
    "互动课堂": 6,
}

TEST_RESULTS = {
    "backend": "75/75 通过，1 条 PyPDF2 弃用警告",
    "frontend": "29 个测试文件、114/114 通过",
    "openmaic": "26 个测试文件中 25 个通过；246 项中 245 项通过、1 项失败",
    "build": "vue-tsc 与 Vite 生产构建成功，4666 个模块完成转换",
}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        Path(r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\simsun.ttc"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def _wrap(text: str, width: int) -> str:
    lines: list[str] = []
    for raw in text.split("\n"):
        lines.extend(textwrap.wrap(raw, width=width, break_long_words=True) or [""])
    return "\n".join(lines)


def _box(draw: ImageDraw.ImageDraw, xy, text: str, *, fill="#F7F9FC", outline="#8FA7BF",
         title=False, width=14, radius=16) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=3)
    x1, y1, x2, y2 = xy
    font = _font(35 if title else 30, bold=title)
    value = _wrap(text, width)
    bbox = draw.multiline_textbbox((0, 0), value, font=font, spacing=10, align="center")
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.multiline_text(((x1 + x2 - tw) / 2, (y1 + y2 - th) / 2), value,
                        font=font, fill="#17365D", spacing=10, align="center")


def _arrow(draw: ImageDraw.ImageDraw, start, end, *, fill="#4F6F8F", width=6) -> None:
    draw.line([start, end], fill=fill, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    length = 22
    spread = math.pi / 7
    p1 = (end[0] - length * math.cos(angle - spread), end[1] - length * math.sin(angle - spread))
    p2 = (end[0] - length * math.cos(angle + spread), end[1] - length * math.sin(angle + spread))
    draw.polygon([end, p1, p2], fill=fill)


def _canvas(title: str, subtitle: str = ""):
    image = Image.new("RGB", (2200, 1300), "white")
    draw = ImageDraw.Draw(image)
    draw.text((100, 55), title, font=_font(54, True), fill="#17365D")
    if subtitle:
        draw.text((102, 125), subtitle, font=_font(27), fill="#6B7280")
    draw.line((100, 175, 2100, 175), fill="#D8E0E8", width=3)
    return image, draw


def _save_figure(image: Image.Image, name: str) -> Path:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURE_DIR / name
    image.save(path, "PNG", optimize=True)
    return path


def generate_figures() -> dict[str, Path]:
    figures: dict[str, Path] = {}

    image, draw = _canvas("系统功能结构图", "从学习入口到反馈更新的完整功能域")
    _box(draw, (820, 220, 1380, 340), "个性化学习多智能体系统", fill="#E8F3F0", outline="#138A72", title=True, width=18)
    columns = [
        ("学习入口", "登录注册\n课程空间\n学习目标"),
        ("认知建模", "对话式画像\n知识库\n知识图谱"),
        ("智能决策", "路径规划\n资源蓝图\n动态调整"),
        ("学习执行", "多模态资源\n互动课堂\n智能辅导"),
        ("评价反馈", "节点评估\n补强分支\n画像更新"),
    ]
    for i, (head, body) in enumerate(columns):
        x = 105 + i * 415
        _box(draw, (x, 470, x + 345, 610), head, fill="#EEF4FA", title=True)
        _box(draw, (x, 650, x + 345, 1010), body, width=10)
        _arrow(draw, (1100, 340), (x + 172, 470))
    figures["function"] = _save_figure(image, "01-function-structure.png")

    image, draw = _canvas("系统总体架构图", "前端、业务服务、智能体、AI 能力与数据基础设施分层协同")
    layers = [
        ("交互层", "Vue 3 / TypeScript / Ant Design Vue / ECharts / Markmap / TutorChatWidget", "#EEF4FA"),
        ("业务服务层", "FastAPI 82 个 API 端点：画像、知识库、图谱、路径、资源、课堂、辅导、评估", "#F6F8FB"),
        ("智能体编排层", "LangGraph Supervisor + 13 个 BaseAgent：规划、生成、质量、辅导、评估、课堂", "#E8F3F0"),
        ("AI 能力层", "DeepSeek 兼容接口 / MinerU / BGE-M3 / Remotion / OpenMAIC / 独立质量评估模型", "#FFF7E8"),
        ("数据与基础设施层", "MySQL / Redis / Neo4j / Milvus / MinIO / etcd / Docker Compose / Nginx", "#F7F2F1"),
    ]
    for i, (name, body, fill) in enumerate(layers):
        y = 225 + i * 190
        _box(draw, (120, y, 430, y + 130), name, fill=fill, title=True)
        _box(draw, (485, y, 2080, y + 130), body, fill=fill, width=32)
        if i < len(layers) - 1:
            _arrow(draw, (1100, y + 130), (1100, y + 190))
    figures["architecture"] = _save_figure(image, "02-system-architecture.png")

    image, draw = _canvas("个性化学习闭环", "画像、知识、路径、资源、课堂、评估和反馈形成持续迭代")
    stages = ["画像构建", "知识库搭建", "图谱约束", "路径规划", "资源生成", "课堂/辅导", "学习评估", "画像与路径更新"]
    for i, stage in enumerate(stages):
        x = 80 + i * 260
        fill = "#E8F3F0" if i in {0, 7} else "#EEF4FA"
        _box(draw, (x, 460, x + 205, 620), stage, fill=fill, width=7)
        if i < len(stages) - 1:
            _arrow(draw, (x + 205, 540), (x + 260, 540))
    draw.arc((90, 650, 2100, 1120), start=0, end=180, fill="#138A72", width=8)
    _arrow(draw, (96, 885), (96, 625), fill="#138A72", width=8)
    draw.text((760, 935), "反馈事件、掌握度、资源行为和课堂事件回流", font=_font(34, True), fill="#138A72")
    figures["loop"] = _save_figure(image, "03-learning-loop.png")

    image, draw = _canvas("多智能体协同架构", "Supervisor 负责状态编排，专业 Agent 负责单一教学职责")
    _box(draw, (800, 490, 1400, 760), "LangGraph Supervisor\n任务分解 / 状态路由\n进度聚合 / 失败降级", fill="#E8F3F0", outline="#138A72", title=True, width=20)
    agents = [
        ("Path Planner", 120, 250), ("Path Adjuster", 120, 820),
        ("Doc / Quiz / Mindmap", 520, 205), ("Code / Video", 520, 885),
        ("Quality Evaluator", 1480, 205), ("Tutor", 1480, 885),
        ("Node / Course Evaluator", 1830, 250), ("Classroom Agent", 1830, 820),
    ]
    for label, x, y in agents:
        _box(draw, (x, y, x + 310, y + 155), label, fill="#F6F8FB", width=13)
        cx, cy = x + 155, y + 78
        _arrow(draw, (cx, cy), (1100, 625))
    figures["agents"] = _save_figure(image, "04-multi-agent.png")

    image, draw = _canvas("课程知识库与图谱约束 RAG 流程", "检索证据与课程关系共同约束资源生成")
    nodes = [
        ("课程 PDF/讲义", 60), ("MinerU 解析\nPyPDF2 回退", 330), ("章节识别与\n语义分块", 600),
        ("BGE-M3\n1024 维向量", 870), ("Milvus 召回\nMySQL 原文", 1140),
        ("Neo4j 先修\n关系扩展", 1410), ("Agentic 生成", 1680), ("质量评估与\n证据回写", 1950),
    ]
    for i, (label, x) in enumerate(nodes):
        _box(draw, (x, 450, x + 210, 650), label, fill="#EEF4FA" if i < 6 else "#E8F3F0", width=8)
        if i < len(nodes) - 1:
            _arrow(draw, (x + 210, 550), (x + 270, 550))
    _box(draw, (520, 850, 1680, 1050), "课程级过滤 course_id + 用户级资源归属 user_id\n输出携带 chunk、页码、材料名、知识节点和质量评分", fill="#FFF7E8", outline="#C08A2E", width=34)
    figures["rag"] = _save_figure(image, "05-rag-pipeline.png")

    image, draw = _canvas("资源生成与独立质量评估", "五维评分与阈值决策控制发布质量")
    stages = [
        ("生成 Agent", "#EEF4FA"), ("事实依据", "#F6F8FB"), ("知识对齐", "#F6F8FB"),
        ("个性化", "#F6F8FB"), ("格式有效", "#F6F8FB"), ("学习价值", "#F6F8FB"),
        ("综合评分", "#FFF7E8"), ("发布 / 修订", "#E8F3F0"),
    ]
    for i, (label, fill) in enumerate(stages):
        x = 70 + i * 265
        _box(draw, (x, 420, x + 210, 600), label, fill=fill, width=8)
        if i < len(stages) - 1:
            _arrow(draw, (x + 210, 510), (x + 265, 510))
    _box(draw, (690, 790, 1510, 1020), "评分 >= 75：pass / case_ready\n60-74：needs_revision\n< 60：fail", fill="#FFF7E8", outline="#C08A2E", width=28)
    _arrow(draw, (1785, 600), (1510, 850), fill="#B94A48")
    draw.text((1500, 865), "修订建议回到生成端", font=_font(30, True), fill="#B94A48")
    figures["quality"] = _save_figure(image, "06-quality-loop.png")

    image, draw = _canvas("动态学习路径与补强分支状态", "通过标准：总分不低于 70 且三个维度均不低于 60")
    states = [("locked", 90), ("active", 410), ("evaluating", 730), ("passed", 1050), ("completed", 1370)]
    for i, (label, x) in enumerate(states):
        _box(draw, (x, 350, x + 250, 520), label, fill="#EEF4FA", title=True)
        if i < len(states) - 1:
            _arrow(draw, (x + 250, 435), (x + 320, 435))
    _box(draw, (940, 790, 1260, 980), "branching\n补强材料 + 练习", fill="#FFF7E8", outline="#C08A2E", width=13)
    _box(draw, (1390, 790, 1710, 980), "branch_passed\n回到主路径", fill="#E8F3F0", outline="#138A72", width=13)
    _arrow(draw, (855, 520), (1050, 790), fill="#B94A48")
    draw.text((780, 650), "未达标", font=_font(29, True), fill="#B94A48")
    _arrow(draw, (1260, 885), (1390, 885), fill="#138A72")
    _arrow(draw, (1550, 790), (1175, 520), fill="#138A72")
    figures["path"] = _save_figure(image, "07-path-state.png")

    image, draw = _canvas("OpenMAIC 个性化课堂集成", "本项目构造课堂规格，OpenMAIC 负责互动课堂生成与播放")
    steps = ["NodeStudyView", "POST /api/classroom/generate", "PersonalizedClassroomSpec", "OpenMAIC job", "状态轮询", "课堂资源持久化", "课堂事件回写"]
    for i, label in enumerate(steps):
        x = 75 + i * 300
        _box(draw, (x, 430, x + 245, 620), label, fill="#EEF4FA" if i not in {2, 5} else "#E8F3F0", width=10)
        if i < len(steps) - 1:
            _arrow(draw, (x + 245, 525), (x + 300, 525))
    _box(draw, (420, 790, 1780, 1030), "规格输入：8 维画像 + 当前路径节点 + 薄弱点 + 已发布资源包\n结果输出：openmaic_classroom 资源 + 进度百分比 + 场景数 + FeedbackEvent", fill="#F6F8FB", width=38)
    figures["openmaic"] = _save_figure(image, "08-openmaic-flow.png")

    image, draw = _canvas("生产部署拓扑", "docker-compose.prod.yml 编排 10 个服务")
    _box(draw, (80, 510, 350, 690), "浏览器 / 移动端", fill="#EEF4FA", title=True)
    _box(draw, (470, 510, 760, 690), "Nginx\n统一入口", fill="#E8F3F0", outline="#138A72", title=True)
    _arrow(draw, (350, 600), (470, 600))
    apps = [("Vue 前端", 900, 280), ("FastAPI 后端", 900, 520), ("OpenMAIC", 900, 760)]
    for label, x, y in apps:
        _box(draw, (x, y, x + 360, y + 170), label, fill="#F6F8FB", title=True)
        _arrow(draw, (760, 600), (x, y + 85))
    data = [("MySQL", 1450, 210), ("Redis", 1800, 210), ("Neo4j", 1450, 500), ("Milvus", 1800, 500), ("MinIO", 1450, 790), ("etcd", 1800, 790)]
    for label, x, y in data:
        _box(draw, (x, y, x + 260, y + 150), label, fill="#FFF7E8", width=10)
        _arrow(draw, (1260, 605), (x, y + 75))
    figures["deployment"] = _save_figure(image, "09-deployment-topology.png")

    image, draw = _canvas("自动化测试分层", "仓库静态测试文件与本次实际执行结果")
    pyramid = [
        ((820, 260, 1380, 410), "端到端与交互\nOpenMAIC E2E", "#FFF7E8"),
        ((610, 455, 1590, 640), "接口与编排测试\nFastAPI / Supervisor / Classroom", "#E8F3F0"),
        ((400, 685, 1800, 900), "组件与契约测试\nVue / Remotion / Tutor / Resource Quality", "#EEF4FA"),
        ((190, 950, 2010, 1160), "静态与构建验证\n类型检查 / Vite build / 配置与部署文件", "#F6F8FB"),
    ]
    for xy, label, fill in pyramid:
        _box(draw, xy, label, fill=fill, title=True, width=31)
    figures["tests"] = _save_figure(image, "10-test-pyramid.png")

    image, draw = _canvas("演示数据资源类型分布", "learning_profile.sql 快照：共 108 条 resource_item 记录")
    max_count = max(RESOURCE_COUNTS.values())
    for i, (label, count) in enumerate(RESOURCE_COUNTS.items()):
        y = 270 + i * 150
        draw.text((130, y + 22), label, font=_font(31, True), fill="#17365D")
        bar = int(1450 * count / max_count)
        draw.rounded_rectangle((430, y, 430 + bar, y + 82), radius=12, fill="#138A72" if label == "互动课堂" else "#2E74B5")
        draw.text((455 + bar, y + 20), str(count), font=_font(34, True), fill="#17365D")
    figures["distribution"] = _save_figure(image, "11-resource-distribution.png")

    image, draw = _canvas("AI Coding 使用与人工治理流程", "AI 提供辅助，团队承担需求、事实、安全和交付责任")
    stages = ["需求与证据输入", "AI 生成草稿", "人工代码/文档审查", "自动化测试与构建", "敏感信息检查", "团队验收与提交"]
    for i, label in enumerate(stages):
        x = 75 + i * 350
        fill = "#E8F3F0" if i in {2, 5} else "#EEF4FA"
        _box(draw, (x, 460, x + 285, 650), label, fill=fill, width=11)
        if i < len(stages) - 1:
            _arrow(draw, (x + 285, 555), (x + 350, 555))
    _box(draw, (500, 830, 1700, 1050), "禁止将模型密钥、真实账号、学生隐私和生产凭据提交给外部 AI 工具", fill="#F7F2F1", outline="#B94A48", width=38)
    figures["aicoding"] = _save_figure(image, "12-ai-coding-governance.png")
    return figures


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_width(table, widths: list[int]) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:type"), "dxa")
    tbl_w.set(qn("w:w"), str(sum(widths)))

    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:type"), "dxa")
    tbl_ind.set(qn("w:w"), "120")

    grid = tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)

    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:type"), "dxa")
            tc_w.set(qn("w:w"), str(widths[idx]))
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell)


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_row_cant_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        cant_split = OxmlElement("w:cantSplit")
        cant_split.set(qn("w:val"), "true")
        tr_pr.append(cant_split)


def set_run_font(run, name="SimSun", size=None, color=None, bold=None, italic=None) -> None:
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:ascii"), name)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), name)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = color
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def add_p(doc, text="", style=None, align=None, bold=False, size=None, color=None, font="SimSun", after=8):
    p = doc.add_paragraph(style=style)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.333
    if align is not None:
        p.alignment = align
    if text:
        run = p.add_run(text)
        set_run_font(run, name=font, size=size, color=color or INK, bold=bold)
    return p


def add_bullets(doc, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.208
        run = p.add_run(item)
        set_run_font(run, size=10.5)


def add_numbers(doc, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.208
        run = p.add_run(item)
        set_run_font(run, size=10.5)


def heading(doc, level: int, text: str) -> None:
    p = doc.add_heading(level=level)
    run = p.add_run(text)
    font = "Microsoft YaHei"
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.page_break_before = True
        set_run_font(run, font, 16, DARK_BLUE, True)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(14)
    elif level == 2:
        set_run_font(run, font, 13, BLUE, True)
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(6)
    else:
        set_run_font(run, font, 12, DARK_BLUE, True)
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(4)


def add_caption(doc, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run(text)
    set_run_font(run, size=10, color=MUTED)


def add_table(doc, headers: list[str], rows: list[list[str]], widths: list[int]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    set_table_width(table, widths)
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for idx, text in enumerate(headers):
        cell = hdr.cells[idx]
        set_cell_shading(cell, LIGHT_BLUE)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_together = True
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        set_run_font(run, name="Microsoft YaHei", size=10, bold=True)
    for row in rows:
        table_row = table.add_row()
        set_row_cant_split(table_row)
        cells = table_row.cells
        for idx, text in enumerate(row):
            p = cells[idx].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.keep_together = True
            if len(text) < 10:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(text)
            set_run_font(run, size=9.5)
            set_cell_margins(cells[idx])
    add_p(doc, after=4)


def add_callout(doc, title: str, body: str) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    set_table_width(table, [9360])
    cell = table.cell(0, 0)
    set_cell_shading(cell, LIGHT_GRAY)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(4)
    r1 = p.add_run(title + "：")
    set_run_font(r1, "Microsoft YaHei", 10.5, DARK_BLUE, True)
    r2 = p.add_run(body)
    set_run_font(r2, size=10.5)
    add_p(doc, after=4)


def add_image_if_exists(doc, path: Path, width_inches: float, caption: str) -> None:
    if path.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run()
        picture = run.add_picture(str(path), width=Inches(width_inches))
        picture._inline.docPr.set("descr", caption)
        picture._inline.docPr.set("title", caption)
        add_caption(doc, caption)


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.25)
    section.right_margin = Cm(2.25)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "SimSun"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "SimSun")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for style_name in ["List Bullet", "List Number"]:
        st = styles[style_name]
        st.font.name = "SimSun"
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "SimSun")
        st.font.size = Pt(10.5)


def set_running_header_footer(section) -> None:
    section.different_first_page_header_footer = True
    first_header = section.first_page_header.paragraphs[0]
    first_header.text = ""
    first_footer = section.first_page_footer.paragraphs[0]
    first_footer.text = ""

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.CENTER
    header.paragraph_format.space_after = Pt(0)
    run = header.add_run("第十五届中国软件杯大学生软件设计大赛 - 基于大模型的个性化资源生成与学习多智能体系统开发")
    set_run_font(run, "SimSun", 9, MUTED)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field_begin = OxmlElement("w:fldChar")
    field_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    field_end = OxmlElement("w:fldChar")
    field_end.set(qn("w:fldCharType"), "end")
    r = footer.add_run("-")
    set_run_font(r, size=9, color=MUTED)
    r = footer.add_run()
    r._r.append(field_begin)
    r._r.append(instr)
    r._r.append(field_end)
    r = footer.add_run("-")
    set_run_font(r, size=9, color=MUTED)


def add_cover(doc: Document) -> None:
    add_p(doc, "第十五届中国软件杯大学生软件设计大赛", align=WD_ALIGN_PARAGRAPH.CENTER, size=16, font="Microsoft YaHei", after=24)
    for ch in "作品设计实现方案":
        p = add_p(doc, ch, align=WD_ALIGN_PARAGRAPH.CENTER, size=26, bold=True, font="Microsoft YaHei", after=0)
        p.paragraph_format.line_spacing = 1.0
    add_p(doc, after=28)
    table = doc.add_table(rows=2, cols=2)
    table.style = "Table Grid"
    set_table_width(table, [2100, 6000])
    rows = [
        ("赛题名称", "基于大模型的个性化资源生成与学习多智能体系统开发"),
        ("作品时间", "二零二六年七月"),
    ]
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            p = table.cell(i, j).paragraphs[0]
            run = p.add_run(text)
            set_run_font(run, size=11, bold=(j == 0))
            set_cell_margins(table.cell(i, j), top=120, bottom=120)


def add_summary(doc: Document) -> None:
    heading(doc, 1, "摘要")
    for text in [
        "高等教育课程学习具有知识依赖关系强、学生基础差异显著、学习资源形态多样、反馈周期长等特点。传统在线学习平台通常以静态章节路径和统一资源推送为主，难以根据学生画像、课程知识结构、真实学习行为和阶段性评估结果动态调整学习策略；通用大语言模型虽然具备较强的生成能力，但在脱离课程语料、知识图谱和事实校验机制时，容易出现内容边界不清、证据不可追溯、练习题与学习目标错位等问题。",
        "本作品设计并实现了一套面向高等教育课程的个性化资源生成与学习多智能体系统。系统以对话式画像构建为入口，以课程知识库和知识图谱为底座，通过 LangGraph 多智能体编排完成路径规划、资源生成、学习辅导、效果评估和反馈更新，形成“画像构建 - 知识库搭建 - 图谱约束 - 路径规划 - 资源生成 - 课堂互动 - 学习评估 - 画像更新”的闭环。",
    ]:
        add_p(doc, text)
    add_bullets(doc, [
        "课程知识底座：上传课程材料后，系统通过 MinerU 解析、BGE-M3 向量化、Milvus 语义召回、Neo4j 知识图谱建模和 MySQL 原文切片存储，支撑后续生成与规划。",
        "多智能体协同：后端包含 Supervisor、Path Planner、Resource Agents、Evaluator、Tutor、Classroom Agent 等角色，并通过统一 API 服务学习页面。",
        "多模态资源生成：系统支持讲解文档、思维导图、练习题、拓展阅读、代码案例、Remotion 教学视频和 OpenMAIC 互动课堂等资源形态。",
        "个性化学习闭环：学习评估结果会回写画像、掌握度、反馈事件和资源学习事件，驱动后续路径调整、补强分支和主动辅导。",
        "工程化部署：项目提供 Vue 3 + Vite + TypeScript 前端、FastAPI 后端、OpenMAIC 课堂服务，以及 MySQL、Redis、Neo4j、Milvus、MinIO、etcd 与 Nginx 的 Docker Compose 生产部署方案。",
    ])
    add_table(doc, ["项目事实", "当前证据"], [
        ["画像与智能体", f"{EVIDENCE['profile_dimensions']} 个画像维度，{EVIDENCE['base_agents']} 个 BaseAgent 实现"],
        ["服务能力", f"{EVIDENCE['route_domains']} 个后端业务路由域，{EVIDENCE['api_endpoints']} 个 API 端点"],
        ["工程部署", f"docker-compose.prod.yml 编排 {EVIDENCE['compose_services']} 个生产服务"],
        ["演示数据", f"{EVIDENCE['resource_items']} 条资源、{EVIDENCE['path_nodes']} 个路径节点、{EVIDENCE['feedback_events']} 条反馈事件"],
        ["测试资产", f"仓库共 {EVIDENCE['test_files']} 个测试文件；本次核心后端与主前端测试均通过"],
    ], [2400, 6960])
    add_caption(doc, "表 0-1 项目事实与证据摘要")
    add_p(doc, "关键词：大语言模型；多智能体系统；个性化学习；知识图谱；Agentic RAG；LangGraph；OpenMAIC；学习效果评估", bold=True)


def add_toc(doc: Document) -> None:
    heading(doc, 1, "目录")
    p = doc.add_paragraph()
    run = p.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "目录将在打开文档时自动更新"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, placeholder, end])
    settings = doc.settings._element
    update = settings.find(qn("w:updateFields"))
    if update is None:
        update = OxmlElement("w:updateFields")
        settings.append(update)
    # The release workflow updates the TOC explicitly through Word automation.
    # Keeping automatic field refresh disabled avoids a second pagination pass
    # every time the finished document is opened or exported.
    update.set(qn("w:val"), "false")


def chapter_1(doc: Document) -> None:
    heading(doc, 1, "第一章 项目概述")
    heading(doc, 2, "1.1 项目背景")
    add_p(doc, "本项目面向高等教育个性化学习场景，以机器学习等课程为试点，构建基于大模型和多智能体协同的资源生成与学习支持系统。课程学习过程不仅包含知识理解，还包含路径选择、资源匹配、练习验证、错误修复、学习反馈和画像更新。传统平台往往只提供静态章节目录和统一材料，难以覆盖不同学生在知识基础、认知风格、学习目标和时间节奏上的差异。")
    add_p(doc, "大语言模型为教学资源生成、对话式辅导和学习诊断提供了新的能力，但如果缺少课程私有知识库、图谱约束和质量评估，生成内容容易出现与教材脱节、案例难度不匹配、知识点顺序混乱和事实不可追溯等问题。因此，本项目把大模型生成能力放在课程知识底座与多智能体协同流程中使用，使其服务于真实学习闭环，而不是停留在单次问答。")
    heading(doc, 2, "1.2 国内外研究现状")
    add_p(doc, "国外智能教学系统和自适应学习平台较早关注知识追踪、学习路径推荐和个性化辅导。大模型出现后，Khanmigo 等产品展示了 LLM 在苏格拉底式问答和个性化解释中的潜力，GraphRAG、ReAct、Reflexion、Multi-Agent Debate 等研究则为可追溯生成、智能体反思和多智能体协同提供了技术参考。")
    add_p(doc, "国内在线课程平台积累了丰富的课程资源，DeepSeek、Qwen、讯飞星火等国产模型在中文语义理解、代码生成和多模态生成方面快速发展，MinerU、BGE-M3、Milvus、Neo4j、LangGraph 等组件也为构建可部署的教育智能体系统提供了工程基础。但现有系统通常仍存在课程材料与生成模型脱节、路径规划缺少解释、学习评估无法回流后续决策等问题。")
    add_p(doc, "本项目对研究现状的判断不以单一产品对比为依据，而是结合智能教学系统、自适应学习、RAG、知识图谱和多智能体研究脉络。ReAct 强调推理与行动交替，Reflexion 强调使用反馈改进后续决策，GraphRAG 强调图结构对全局知识理解的支撑，BGE-M3 为多语言、多粒度检索提供统一 embedding 基础[2-5]。项目将这些思想映射为可运行的课程学习流程：检索课程证据、执行专业 Agent、记录反馈、调整路径。")
    heading(doc, 2, "1.3 新时代大学生学习需求研究")
    add_p(doc, "需求研究采用“赛题约束分析 + 学习场景访谈式对话 + 演示行为数据分析 + 典型任务走查”的方式。演示数据库保留了 106 条画像对话消息、281 条学习会话记录、43 条反馈事件和 8 条资源学习事件。上述数据用于识别本项目的真实交互需求，不作为全国大学生总体统计结论，也不外推人口比例。")
    add_table(doc, ["研究来源", "观察证据", "形成的需求"], [
        ["画像对话", "学生会同时描述专业、数学/编程基础、求职目标、每周投入、学习风格和薄弱点。", "系统必须支持多轮追问和 8 维结构化抽取，而非只保存标签。"],
        ["学习会话", "学习节奏存在差异，同一学生也会在理论学习、练习和代码实践之间切换。", "路径和资源计划需要按节点调整，并允许补强分支。"],
        ["评估反馈", "演示记录包含低分、连续补强、补强后通过等多种轨迹。", "评估不能停留在分数展示，必须驱动辅导、补强和路径重规划。"],
        ["资源行为", "学生会重复查看文档、视频和互动课堂，资源使用并非一次性。", "生成结果需要持久化并在学习、复习和资源中心复用。"],
        ["课程材料", "机器学习课程存在明显的先修依赖、公式推导和实践任务。", "知识库、知识图谱和代码练习必须共同参与学习决策。"],
    ], [1800, 3900, 3660])
    add_caption(doc, "表 1-1 需求研究证据与产品需求映射")
    heading(doc, 3, "1.3.1 典型学习者画像")
    add_table(doc, ["匿名画像", "学习特征", "系统策略"], [
        ["A：计算机专业大三", "有 Python、NumPy、Pandas 和房价预测经验；线代、概率较熟，微积分薄弱；每周约 10 小时；偏好先理论后实践、视频与文档。", "先补齐优化相关数学基础，再进入模型与调参；优先讲解文档、视频和代码案例。"],
        ["B：软件工程大二", "机器学习与数学基础较好；求职和计算机视觉目标明确；投入时间多、节奏快；偏好边做项目边学，缺少项目拆解思路。", "采用任务导向路径，增加代码实践、练习题和项目里程碑，压缩重复概念讲解。"],
        ["C：软件工程大二", "Python 工具基础较好；希望系统学习机器学习；重视练习与反馈；需要从知识结构中建立整体联系。", "先用知识图谱解释先修关系，再以导图、练习和节点复盘稳定掌握。"],
    ], [1900, 4250, 3210])
    add_caption(doc, "表 1-2 匿名化典型学习者画像与策略")
    heading(doc, 2, "1.4 痛点分析")
    add_table(doc, ["痛点", "具体表现", "本系统应对方式"], [
        ["资源匹配不足", "统一资源无法适配不同基础、目标和偏好的学生。", "基于画像、知识点、掌握度和资源偏好生成个性化资源包。"],
        ["生成幻觉风险", "通用模型可能生成教材外知识、错误案例或不符合课程阶段的练习。", "以课程知识库、原文切片、图谱关系和资源质量评估约束生成过程。"],
        ["学习路径静态", "章节顺序难以根据评估结果、薄弱点和补强情况动态调整。", "路径规划 Agent 根据反馈事件和掌握度生成主路径与补强分支。"],
        ["反馈链条断裂", "测验、练习、课堂行为往往只展示分数，不反哺后续学习。", "评估结果写回画像、掌握度、反馈事件和路径状态。"],
        ["课堂互动不足", "在线学习容易停留在文档阅读和视频观看。", "接入 OpenMAIC，生成互动课堂并回写课堂事件。"],
    ], [1800, 3600, 3960])
    add_caption(doc, "表 1-3 学习场景痛点与系统应对方式")
    heading(doc, 2, "1.5 需求与技术结合点")
    add_table(doc, ["核心需求", "技术结合点", "可验证产物"], [
        ["理解学生差异", "对话式抽取、8 维画像、画像版本与掌握度", "画像卡片、版本记录、课程级画像更新"],
        ["建立课程边界", "MinerU、章节分块、BGE-M3、Milvus、Neo4j", "材料切片、知识点、检索证据、知识图谱"],
        ["给出个性化顺序", "Path Planner、掌握度向量、先修关系、路径调整日志", "主路径、资源计划、补强分支和调整原因"],
        ["生成多模态资源", "5 类资源 Agent、Remotion、OpenMAIC", "文档、题目、导图、代码、视频、互动课堂"],
        ["降低幻觉风险", "课程检索上下文、图谱约束、独立五维质量评估", "质量分、风险列表、修订建议和发布判定"],
        ["形成学习闭环", "节点评估、课程评估、反馈事件、资源行为事件", "掌握度、评估历史、路径重规划和画像更新"],
    ], [1900, 3800, 3660])
    add_caption(doc, "表 1-4 需求与前沿 AI 技术结合点")
    add_image_if_exists(doc, FIGURE_DIR / "01-function-structure.png", 6.3, "图 1-1 系统功能结构图")
    heading(doc, 2, "1.6 项目目标")
    add_bullets(doc, [
        "构建不少于 6 个维度的动态学习画像，支持对话式采集、结构化抽取和学习后更新。",
        "围绕课程知识库和知识图谱生成学习路径、资源、课堂、练习和辅导内容。",
        "实现不少于 5 类学习资源生成，并在学习节点中进行统一组织和复用。",
        "支持智能辅导、学习效果评估、错题闭环和补强路径调整。",
        "提供可部署、可测试、可追踪的工程实现，支撑初赛提交和现场答辩演示。",
    ])
    heading(doc, 2, "1.7 功能概述")
    add_table(doc, ["功能模块", "用户价值", "主要实现位置"], [
        ["学习画像", "理解学生背景、目标、偏好和薄弱点。", "profile、conversation、ProfileChatView、ProfileCardView"],
        ["课程知识库", "将教材和材料转为可检索、可追溯的知识底座。", "knowledge、embedding、knowledge_graph、KnowledgeWorkspaceView"],
        ["知识图谱", "展示知识点关系、先修依赖和掌握状态。", "knowledge_graph、KnowledgeGraphView、KnowledgeGraphChart"],
        ["学习路径", "给出个性化学习顺序和资源推送。", "path_planner、path_personalization、LearningView、NodeStudyView"],
        ["资源生成", "生成讲义、导图、练习、视频、代码案例等资源。", "resource_agents、resource、remotion_video、ResourceCardGrid"],
        ["智能辅导", "支持问答、附件理解、引导式解释和主动补救。", "tutor、tutor_guidance、tutor_attachments、TutorChatWidget"],
        ["学习评估", "记录学习证据、掌握度和课程级评估。", "assessment、mastery、feedback、AssessmentHistoryView"],
        ["互动课堂", "将 OpenMAIC 课堂作为可复用学习资源。", "classroom、personalized_classroom、openmaic_client、OpenMAIC"],
    ], [2000, 3560, 3800])
    add_caption(doc, "表 1-5 系统功能概览")


def chapter_2(doc: Document) -> None:
    heading(doc, 1, "第二章 系统架构与实现")
    heading(doc, 2, "2.1 系统总体架构")
    add_p(doc, "系统采用前后端分离和多服务集成架构。前端负责课程空间、画像对话、知识图谱、学习路径、节点学习、资源浏览、智能辅导和评估结果展示；后端负责鉴权、课程材料处理、知识库构建、Agent 编排、资源生成、课堂代理、评估记录和数据持久化；OpenMAIC 作为独立互动课堂生成与播放引擎接入。")
    add_table(doc, ["层级", "组成", "职责"], [
        ["接入层", "Vue 3、Vite、TypeScript、Ant Design Vue、Pinia、Vue Router", "承载学生学习流程、资源展示、图谱交互、课堂入口和评估可视化。"],
        ["业务 API 层", "FastAPI、Pydantic、SQLAlchemy", "提供画像、知识库、路径、资源、课堂、辅导和评估接口。"],
        ["智能体编排层", "LangGraph、Supervisor、Path Planner、Resource Agents、Tutor、Evaluator", "拆解任务、调度模型、合并结果、执行质量评估和反馈回写。"],
        ["AI 能力层", "DeepSeek、MinerU、BGE-M3、Remotion、OpenMAIC、资源质量评估模型", "解析材料、语义召回、生成资源、渲染视频、生成互动课堂。"],
        ["数据层", "MySQL、Redis、Neo4j、Milvus、MinIO/etcd", "存储业务数据、缓存任务状态、保存图谱关系、向量索引和文件资源。"],
    ], [1500, 3600, 4260])
    add_caption(doc, "表 2-1 系统分层架构")
    add_image_if_exists(doc, FIGURE_DIR / "02-system-architecture.png", 6.35, "图 2-1 系统总体架构图")
    add_p(doc, "架构的关键不是把所有 AI 能力放入同一进程，而是保持业务责任边界：主前端只依赖本项目后端，后端统一完成鉴权和课程上下文检查；OpenMAIC 作为独立课堂引擎通过后端适配器接入；MySQL 保存可审计业务状态，Milvus 和 Neo4j 分别承担语义检索与关系推理。该边界使模型、课堂引擎和存储组件可以独立替换。")
    add_image_if_exists(doc, FIGURE_DIR / "03-learning-loop.png", 6.35, "图 2-2 个性化学习业务闭环")
    add_image_if_exists(doc, ROOT / "docs" / "learning-center-page-design-v2.png", 5.7, "图 2-3 学习中心页面设计示意图")
    heading(doc, 2, "2.2 模块化组件集成")
    add_p(doc, "后端按 API、Service、Agent、Model、Schema 分层组织。API 层提供路由入口，Service 层承载业务逻辑，Agent 层承载智能体职责，Model 层对应数据库实体，Schema 层负责请求和响应数据契约。前端按 view、component、api、lib、store、types 组织，避免将复杂学习流程堆叠在单个页面中。")
    add_table(doc, ["后端模块", "代表文件", "说明"], [
        ["画像与对话", "conversation.py、profile.py、student_profile.py", "对话式采集、画像抽取、画像卡片和版本化更新。"],
        ["知识库与图谱", "knowledge.py、knowledge_graph.py、course_material.py", "材料解析、知识点抽取、图谱关系和可视化数据输出。"],
        ["路径与掌握度", "path_planner.py、path_personalization.py、mastery.py", "主路径、补强分支、掌握度和路径调整。"],
        ["资源与质量", "resource.py、resource_agents.py、resource_quality_evaluator.py", "多类型资源生成、资源持久化和质量评估。"],
        ["课堂与辅导", "personalized_classroom.py、openmaic_client.py、tutor.py", "OpenMAIC 课堂代理、辅导对话和多模态附件处理。"],
        ["评估与反馈", "assessment.py、feedback.py、dashboard.py", "学习事件、评估历史、达成率和反馈时间线。"],
    ], [1800, 3300, 4260])
    add_caption(doc, "表 2-2 后端模块结构")
    add_p(doc, f"当前后端在 app.main 中注册 {EVIDENCE['route_domains']} 个业务路由域，静态统计得到 {EVIDENCE['api_endpoints']} 个 REST 端点。路由域覆盖 auth、chat、classroom、knowledge、knowledge_graph、mastery、path、profile、resource、tutor、assessment、feedback、code、agents、conversation、courses、statistics 和 dashboard。接口数量并非性能指标，但能说明参赛作品已从概念原型进入多模块工程实现阶段。")
    heading(doc, 2, "2.3 前端界面实现")
    add_p(doc, "前端采用 Vue 3 + Vite + TypeScript。核心页面包括登录注册、课程首页、画像对话、画像卡片、知识库工作台、知识图谱、学习路径、节点学习、资源中心、评估历史、统计看板和智能辅导。Remotion 视频资源使用 React/Remotion 渲染管线生成，作为前端资源体系的一部分。")
    add_table(doc, ["页面", "文件", "功能"], [
        ["课程与学习入口", "LearningView.vue、StudyCenterEntryView.vue", "展示课程学习入口、推荐动作和路径概览。"],
        ["节点学习", "NodeStudyView.vue", "承载资源标签、OpenMAIC 课堂、补强资源、进度和辅导入口。"],
        ["画像", "ProfileChatView.vue、ProfileCardView.vue", "对话式画像采集和画像卡片展示。"],
        ["知识库与图谱", "KnowledgeWorkspaceView.vue、KnowledgeGraphView.vue", "材料入库、知识图谱浏览和节点关系展示。"],
        ["资源中心", "KnowledgeResourceView.vue、ResourceCardGrid.vue", "资源列表、资源详情、课堂复用和质量评分展示。"],
        ["评估与统计", "AssessmentHistoryView.vue、StatisticsView.vue、DashboardView.vue", "学习效果历史、课程统计和关键指标展示。"],
        ["智能辅导", "TutorView.vue、TutorChatWidget.vue", "学习过程中的答疑、附件解析和引导式解释。"],
    ], [1800, 3300, 4260])
    add_caption(doc, "表 2-3 前端核心页面")
    add_image_if_exists(doc, ROOT / "docs" / "learning-path-page-design.png", 5.7, "图 2-4 学习路径页面设计示意图")
    heading(doc, 3, "2.3.1 用户体验设计策略")
    add_table(doc, ["策略", "实现方式", "体验价值"], [
        ["流程导向导航", "围绕课程、画像、知识库、学习路径、资源、辅导和统计组织侧栏与路由。", "用户能够判断当前所处学习阶段，避免功能迷路。"],
        ["节点内聚合", "NodeStudyView 在同一知识节点组织概念、练习、代码、视频、课堂与补强资源。", "减少跨页面寻找材料的成本，保持学习上下文。"],
        ["进度可见", "Agent 状态面板、课堂进度百分比、步骤消息、场景数和资源任务状态。", "长耗时生成过程可感知、可等待、可重试。"],
        ["质量可见", "资源卡片、节点学习页和资源详情页展示 quality_score 与评估摘要。", "把幻觉防控从后台机制变成用户可见证据。"],
        ["恢复与复用", "已发布资源和课堂持久化，支持学习、复习、资源中心和详情页重复打开。", "生成成本只发生一次，避免资源成为一次性结果。"],
        ["主动辅导", "悬浮辅导入口结合当前课程、节点、评估和附件上下文。", "学生无需重复解释问题背景，辅导更贴近当前任务。"],
    ], [1800, 4300, 3260])
    add_caption(doc, "表 2-4 用户体验设计策略")
    heading(doc, 2, "2.4 后端服务实现")
    add_p(doc, "后端使用 FastAPI 构建 REST API，结合 Pydantic 进行数据校验，使用 SQLAlchemy 与 MySQL 交互。核心接口覆盖 auth、courses、profile、knowledge、knowledge_graph、path_planner、resource、classroom、tutor、assessment、feedback、mastery、dashboard 等业务域。")
    add_p(doc, "对于长耗时任务，系统不把请求阻塞到资源完全生成。资源任务、课堂 job 和 Agent 编排均有状态对象，前端通过 SSE、轮询或状态接口获取进度。资源生成服务还处理 stale pending/running 任务，避免异常退出后页面永久停留在处理中。")
    add_table(doc, ["接口域", "代表端点", "职责"], [
        ["画像", "GET /api/profile/me、GET /api/profile/versions", "读取当前画像、雷达数据和画像版本。"],
        ["知识", "POST /api/knowledge/upload、GET /api/knowledge/search", "材料上传、处理状态、课程检索与知识点读取。"],
        ["路径", "POST /api/path/plan、POST /api/path/adjust", "生成路径、完成节点、评估节点和调整路径。"],
        ["资源", "POST /api/resource/generate、GET /api/resource/list", "按节点生成、列出、查看和记录资源学习事件。"],
        ["课堂", "POST /api/classroom/generate、GET /api/classroom/status/{run_id}", "生成个性化课堂、查询进度与回写事件。"],
        ["辅导", "POST /api/tutor/stream、GET /api/tutor/cases", "流式答疑、会话管理与案例读取。"],
        ["评估", "POST /api/assessment/node、GET /api/assessment/history", "节点/分支/课程评估与统一历史时间线。"],
    ], [1500, 4200, 3660])
    add_caption(doc, "表 2-5 核心 API 及职责")
    heading(doc, 2, "2.5 数据库与知识存储实现")
    add_table(doc, ["存储组件", "作用", "典型数据"], [
        ["MySQL", "业务主库", "用户、画像、课程、材料、知识点、资源、路径、评估、反馈事件。"],
        ["Redis", "缓存与异步任务", "任务状态、Celery broker/result、短期进度信息。"],
        ["Neo4j", "知识图谱", "知识节点、先修关系、关联关系、图谱掌握状态。"],
        ["Milvus", "向量检索", "BGE-M3 embedding、课程语义切片向量。"],
        ["MinIO/本地存储", "文件资源", "课程材料、媒体资源、生成文件。"],
        ["OpenMAIC data", "课堂缓存", "课堂 job、场景 JSON 和生成结果。"],
    ], [1800, 3300, 4260])
    add_caption(doc, "表 2-6 数据与知识存储组件")
    add_p(doc, "课程隔离在数据访问层中显式实现：Milvus 检索使用 course_id 过滤；路径、掌握度、资源、统计与课堂查询组合 user_id 和 course_id；OpenMAIC 课堂资源还校验 knowledge_node_id 和资源所有者。该设计防止跨课程检索和跨用户资源串用。")
    heading(doc, 2, "2.6 多智能体编排实现")
    add_p(doc, f"Agent 层包含 base、supervisor、resource_agents、path_planner、path_adjuster、evaluator、tutor、classroom_agent 和 resource_quality_evaluator 等模块。静态统计得到 {EVIDENCE['base_agents']} 个继承 BaseAgent 的实现。系统通过 Supervisor 组织路径规划、资源生成、资源质量评估、辅导和课堂生成，避免单个模型直接承担全部教学决策。")
    add_image_if_exists(doc, FIGURE_DIR / "04-multi-agent.png", 6.35, "图 2-5 多智能体协同架构")
    heading(doc, 2, "2.7 OpenMAIC 在线课堂集成实现")
    add_p(doc, "本项目把 OpenMAIC 作为“智径互动课堂 Agent”的互动课堂生成与播放引擎。学习页统一调用本项目后端 /api/classroom/*，由后端根据学生画像、学习路径节点、已发布资源和评估反馈组装 PersonalizedClassroomSpec，再映射为 OpenMAIC 原生生成请求。课堂生成结果以 openmaic_classroom 资源持久化，可在学习、复习和资源页复用。")
    add_table(doc, ["步骤", "调用对象", "说明"], [
        ["1", "NodeStudyView.vue", "学生在知识点学习页触发课堂生成。"],
        ["2", "POST /api/classroom/generate", "后端接收课程、节点、画像和资源上下文。"],
        ["3", "PersonalizedClassroomAgent", "生成个性化课堂规格。"],
        ["4", "OpenMAIC /api/generate-classroom", "生成互动课堂 job。"],
        ["5", "GET /api/classroom/status/{run_id}", "轮询进度、场景数量和课堂地址。"],
        ["6", "resource_item: openmaic_classroom", "保存课堂资源，供资源中心和复习场景复用。"],
        ["7", "POST /api/classroom/events", "课堂浏览事件写回 ResourceLearningEvent 和 FeedbackEvent。"],
    ], [900, 3000, 5460])
    add_caption(doc, "表 2-7 OpenMAIC 个性化课堂调用链路")
    add_image_if_exists(doc, FIGURE_DIR / "08-openmaic-flow.png", 6.35, "图 2-6 OpenMAIC 个性化课堂集成流程")
    heading(doc, 2, "2.8 部署架构实现")
    add_p(doc, "生产部署采用 Docker Compose 多服务架构，由 Nginx 对外暴露主学习系统和 OpenMAIC 课堂服务。部署文件 docker-compose.prod.yml 编排 frontend、backend、openmaic、mysql、redis、neo4j、etcd、minio、milvus 等服务，.env.prod.example 提供生产环境变量模板。")
    add_image_if_exists(doc, FIGURE_DIR / "09-deployment-topology.png", 6.35, "图 2-7 生产部署拓扑")
    add_p(doc, "生产配置将内部服务地址与浏览器公开地址分开：后端容器通过 http://openmaic:3000 调用课堂服务，资源元数据保存 OPENMAIC_PUBLIC_BASE_URL；CORS、数据库、Milvus、Neo4j、DeepSeek、MinerU 和资源评估模型均由环境变量注入。这样可以避免把 localhost、本地密钥或开发端口带入云端部署。")
    heading(doc, 2, "2.9 技术栈实现")
    add_table(doc, ["类别", "技术选型"], [
        ["前端", "Vue 3、Vite、TypeScript、Ant Design Vue、Pinia、Vue Router、ECharts、Markdown-it、Markmap。"],
        ["教学视频", "React 19、Remotion、@remotion/renderer。"],
        ["后端", "FastAPI、Uvicorn、SQLAlchemy、Pydantic、Celery、Redis。"],
        ["智能体与模型", "LangGraph、LangChain Core、OpenAI SDK 兼容接口、DeepSeek、资源质量评估模型。"],
        ["知识处理", "MinerU、BGE-M3、Milvus、Neo4j、PyPDF2。"],
        ["部署", "Docker、Docker Compose、Nginx、MySQL、Redis、Neo4j、Milvus、MinIO、etcd。"],
    ], [1800, 7560])
    add_caption(doc, "表 2-8 技术栈总览")


def chapter_3(doc: Document) -> None:
    heading(doc, 1, "第三章 核心技术")
    heading(doc, 2, "3.1 课程私有知识库构建技术")
    add_p(doc, "系统以课程材料为事实边界。用户上传 PDF 后，后端先创建 course_material 记录，再调用 MinerU 做结构化解析；当外部解析不可用或结果为空时，回退到 PyPDF2 文本提取。解析结果经过章节树识别、语义分块和章节标注，既保留原文可追溯性，也为后续知识点抽取和检索提供稳定单位。MinerU 面向复杂文档抽取的能力与本项目课程 PDF 场景相匹配[6]。")
    add_p(doc, "分块文本以 20 条为一批调用 BGE-M3 生成向量，向量维度由配置项 milvus_dim 控制，当前默认 1024。每个向量与 course_id、material_id、page_range、token_count 和 vector_id 关联；MySQL 同步保存原始 chunk。BGE-M3 支持多语言、多粒度表示，适合中文教材、公式说明和短知识点混合检索[5]。")
    add_table(doc, ["阶段", "输入", "处理", "输出"], [
        ["材料入库", "PDF/讲义", "文件保存、课程归属、状态记录", "course_material"],
        ["结构解析", "原始文件", "MinerU；失败时 PyPDF2 回退", "Markdown/文本与章节树"],
        ["语义分块", "解析文本", "章节标注、长度控制、页码保留", "course_material_chunk"],
        ["向量化", "chunk 文本", "BGE-M3 批量 embedding", "1024 维向量"],
        ["索引", "向量与元数据", "Milvus collection + course_id 过滤", "课程级语义检索"],
        ["知识点抽取", "章节内 chunks", "并行 LLM 结构化抽取", "知识点、类别、先修与摘要"],
    ], [1400, 2100, 3100, 2760])
    add_caption(doc, "表 3-1 课程知识库构建流水线")

    heading(doc, 2, "3.2 图谱约束的 Agentic RAG 技术")
    add_p(doc, "本项目的 RAG 不是简单地把 Top-K 文本拼接到提示词。检索流程先使用 BGE-M3 生成查询向量，在 Milvus 内按 course_id 过滤并进行近邻召回；若语义召回不足，则使用 MySQL 关键词检索补齐。检索结果返回 chunk_id、材料名、页码范围和相似度，生成 Agent 因而能够知道内容来自哪一份课程材料。Milvus 的 ANN 检索与标量过滤能力为课程级检索提供工程支撑[8]。")
    add_p(doc, "在路径规划和资源生成前，系统还读取知识图谱中的先修关系和相关知识点，避免只根据文本相似度跳到尚未具备基础的知识节点。Agent 根据任务需要执行检索、读取图谱、生成内容和调用质量评估，体现 ReAct 中“推理 - 行动 - 观察”的思想[2]。反馈事件再进入后续路径调整，体现语言反馈改进后续决策的 Reflexion 思路[3]。")
    add_image_if_exists(doc, FIGURE_DIR / "05-rag-pipeline.png", 6.35, "图 3-1 课程知识库与图谱约束 RAG 流程")
    add_table(doc, ["风险", "仅使用通用 LLM", "本系统控制点"], [
        ["教材外事实", "依赖模型参数记忆，来源不可见", "课程 chunk 召回、材料名和页码可追溯"],
        ["知识顺序错位", "可能越过先修概念直接讲高级内容", "Neo4j 先修边与路径深度约束"],
        ["个性化不足", "同一问题得到近似统一答案", "画像、掌握度、节点策略和资源蓝图注入"],
        ["格式不可用", "JSON、导图或题目结构可能损坏", "专业 Agent schema + format_validity 评分"],
        ["错误进入学习", "生成后直接发布", "独立质量模型给出 pass/revision/fail 判定"],
    ], [1700, 3500, 4160])
    add_caption(doc, "表 3-2 幻觉风险与控制点")

    heading(doc, 2, "3.3 多智能体资源生成闭环技术")
    add_p(doc, "资源生成由文档、题库、思维导图、代码和视频五类核心 Agent 完成。每个 Agent 只处理一种资源契约：DocGeneratorAgent 生成 Markdown 讲解，QuizGeneratorAgent 输出可解析题目 JSON，MindmapGeneratorAgent 生成层级大纲，CodeGeneratorAgent 生成 Python 示例，VideoGeneratorAgent 先生成老师讲解型分镜，再调用 Remotion 渲染 MP4。互动课堂由 PersonalizedClassroomAgent 单独处理并保存为 openmaic_classroom 资源。")
    add_p(doc, "生成任务使用统一的 AgentInput/AgentOutput、状态枚举和 progress 回调。Resource Service 根据路径节点的 resource_plan_json 选择资源类型，查询课程证据和画像上下文，排队执行 Agent，完成后调用独立质量评估并把结果写入 metadata_json。已发布资源通过 path_node_resource_map 与学习节点关联，可在多个页面复用。")
    add_table(doc, ["资源类型", "生成实现", "结构与展示", "质量检查重点"], [
        ["讲解文档", "DocGeneratorAgent", "Markdown、公式、示例、要点", "事实依据、知识对齐、学习价值"],
        ["练习题", "QuizGeneratorAgent", "选择/填空/简答 JSON", "答案一致性、可解析性、难度匹配"],
        ["思维导图", "MindmapGeneratorAgent", "Markmap 层级大纲", "层级完整、关系清晰、无孤立概念"],
        ["代码案例", "CodeGeneratorAgent", "Python 代码与解释", "可执行性、依赖说明、知识点对应"],
        ["教学视频", "VideoGeneratorAgent + Remotion", "老师讲解型分镜、MP4", "时长安全、画面契约、教学检查点"],
        ["互动课堂", "Classroom Agent + OpenMAIC", "多场景课堂、测验、讨论", "画像映射、资源输入、事件回写"],
    ], [1500, 2500, 2660, 2700])
    add_caption(doc, "表 3-3 多模态资源生成契约")

    heading(doc, 2, "3.4 独立资源质量评估与幻觉防控技术")
    add_p(doc, "ResourceQualityEvaluatorAgent 使用与生成模型解耦的 OpenAI 兼容接口，以 temperature=0.1 执行五维审查：factual_grounding、knowledge_alignment、personalization、format_validity 和 learning_value。系统把课程 chunk、节点描述、画像上下文、资源内容和生成模型标识同时交给评估器，使评分建立在“资源 - 证据 - 学生 - 任务”的完整上下文上。")
    add_p(doc, "评分归一到 0-100。综合分不低于 75 判定 pass，60-74 判定 needs_revision，低于 60 判定 fail；90 分以上显示 excellent，75-89 为 good，60-74 为 needs_review。只有 pass 且分数不低于 75 的资源才可标记 case_ready。外部评估模型未配置或调用失败时，系统生成 local-fallback 结果并明确记录风险，不把降级结果伪装为高质量评估。")
    add_image_if_exists(doc, FIGURE_DIR / "06-quality-loop.png", 6.35, "图 3-2 资源生成与独立质量评估流程")
    add_table(doc, ["质量维度", "核心问题", "主要证据"], [
        ["事实依据", "内容是否能从课程材料得到支持", "chunk_context、页码、材料名"],
        ["知识对齐", "内容是否围绕当前知识节点和课程阶段", "节点描述、图谱关系、课程上下文"],
        ["个性化", "难度、解释方式和案例是否适合当前学生", "画像、掌握度、资源蓝图"],
        ["格式有效", "题目 JSON、导图层级、代码、视频规格是否可消费", "资源 schema、解析结果、渲染结果"],
        ["学习价值", "资源是否包含解释、练习、迁移或检查点", "教学结构、任务目标和评估要求"],
    ], [1700, 3600, 4060])
    add_caption(doc, "表 3-4 资源质量评估五维模型")

    heading(doc, 2, "3.5 知识图谱构建与约束推理技术")
    add_p(doc, "知识图谱服务从课程知识点生成节点和关系，并将图谱数据与学生掌握度合并返回前端。节点包含知识点类别、摘要、章节、页码和状态；关系包含先修、关联和章节结构。前端使用 ECharts/图布局工具展示图谱，用户可以从知识结构进入对应学习节点。")
    add_p(doc, "路径规划时，图谱的价值体现在两方面：第一，先修边限制路径顺序，避免“只看相似度”的错误推荐；第二，掌握度向量叠加到图谱节点后，可以识别薄弱知识簇，而非只处理一个孤立错题。该思路与 GraphRAG 使用图结构增强大规模语料理解的方向一致，但本项目将图结构进一步用于课程路径约束[4]。")

    heading(doc, 2, "3.6 可解释的个性化学习路径规划技术")
    add_p(doc, "PathPlannerAgent 读取 8 维画像、课程知识点、知识图谱、掌握度、自评结果和历史反馈，生成有顺序的 learning_path_node。每个节点携带 depth、priority_score、personalization_strategy、success_criteria、remediation_strategy、resource_plan_json 和 task_profile_json，因此路径不是只有知识点 ID 的列表，而是一组可执行学习任务。")
    add_p(doc, "当节点评估未通过，系统创建 learning_path_branch 并生成补强内容；补强通过后回到主路径。PathAdjusterAgent 根据分数、三维评估、薄弱点、反馈历史和画像生成调整建议，调整结果记录到 path_adjustment_log。候选路径快照保留，便于解释“为什么改变顺序、为什么增补资源”。")
    add_image_if_exists(doc, FIGURE_DIR / "07-path-state.png", 6.35, "图 3-3 动态学习路径与补强分支状态")
    add_table(doc, ["路径输入", "作用", "输出中的可解释字段"], [
        ["画像与资源蓝图", "控制节奏、深度、表达方式和资源类型", "personalization_strategy、resource_plan_json"],
        ["知识图谱", "约束先修顺序和关联节点", "sequence_order、prerequisite reason"],
        ["掌握度与自评", "区分已掌握、待学习和高风险节点", "priority_score、depth"],
        ["评估与错题", "识别未达标维度和具体薄弱点", "remediation_strategy、success_criteria"],
        ["历史调整", "避免重复无效策略，保留决策轨迹", "candidate snapshot、adjustment log"],
    ], [1800, 3500, 4060])
    add_caption(doc, "表 3-5 路径规划输入与解释字段")

    heading(doc, 2, "3.7 学生画像结构化建模技术")
    add_p(doc, "画像构建采用诊断式多轮对话。系统提示词明确要求覆盖专业与年级、机器学习基础、数学功底、编程基础、学习目标、时间投入与节奏、认知风格与学习习惯、薄弱点与资源偏好八个维度。对话每轮只追问 1-2 个不完整维度，全部确认后输出 [PROFILE_COMPLETE]，再从完整对话抽取结构化 JSON。")
    add_p(doc, "StudentProfile 保存当前画像，StudentProfileVersion 保存版本、来源和 changes_json。学习过程中，节点评估、课程评估、资源行为和反馈事件不重新开启首次访谈，而是通过 feedback service 更新薄弱点、节奏、资源偏好和掌握特征。这样既保持首次画像的可解释性，又允许画像随学习变化。")
    add_table(doc, ["维度", "采集内容", "下游用途"], [
        ["专业与年级", "课程背景、学习阶段", "案例领域、先修判断"],
        ["机器学习基础", "已学概念、项目经历", "路径起点、重复内容压缩"],
        ["数学功底", "线代、概率、微积分", "公式推导深度、补强节点"],
        ["编程基础", "Python 与常用库", "代码案例复杂度、实践任务"],
        ["学习目标", "课程、求职、竞赛或项目目标", "成功标准、项目型任务"],
        ["时间与节奏", "每周投入、快慢偏好", "节点时长、路径长度"],
        ["认知风格", "理论/实践/视觉偏好", "讲解顺序、课堂策略"],
        ["薄弱点与资源偏好", "困难、易错点、偏好资源", "资源蓝图、主动辅导"],
    ], [1700, 3400, 4260])
    add_caption(doc, "表 3-6 八维学生画像及用途")

    heading(doc, 2, "3.8 OpenMAIC 多模态互动课堂技术")
    add_p(doc, "本项目没有让前端直接调用 OpenMAIC。后端 PersonalizedClassroomAgent 先构造 PersonalizedClassroomSpec，输入包括课程、知识节点、学生画像、当前路径节点、补强策略、成功标准、优先级和已发布资源包，再由 OpenmaicClient 映射为 OpenMAIC 生成请求。OpenMAIC 提供多智能体讲解、讨论、白板、测验和互动场景能力[10]。")
    add_p(doc, "课堂任务返回 run_id、progress_percent、progress_step、progress_message、scenes_generated 和 total_scenes。生成完成后，系统将课堂保存为 user_id 归属的 openmaic_classroom 资源；课堂浏览、进度、时长、评分和备注通过 ResourceLearningEvent 与 FeedbackEvent 回写。课堂因此成为学习闭环的一部分，而不是外链页面。")
    add_image_if_exists(doc, FIGURE_DIR / "08-openmaic-flow.png", 6.35, "图 3-4 OpenMAIC 个性化课堂数据流")

    heading(doc, 2, "3.9 主动式多模态智能辅导技术")
    add_p(doc, "TutorAgent 支持流式文本答疑，并可接收图片、PDF、文本等附件。Tutor guidance 服务读取当前课程、知识节点、学习路径、评估分数、薄弱点、资源偏好和已发布资源，构造苏格拉底式提示梯：先询问学生判断依据，再提供渐进提示，最后给必要解释和迁移练习。")
    add_p(doc, "辅导触发既可以来自学生主动提问，也可以来自评估未达标、代码运行失败或资源学习中断。系统会从知识库 chunk 和已发布资源中选择多模态卡片，并将 quality_score 一并返回，避免推荐低质量资源。辅导会话保存为 ConversationLog，后续可以在评估历史中关联。")
    add_table(doc, ["问题类型", "识别信号", "辅导策略", "可推荐资源"], [
        ["概念理解", "定义混淆、维度低分", "追问概念边界，使用反例和类比", "文档、导图、课堂"],
        ["公式推导", "步骤缺失、符号错误", "拆分前提、逐步提示、检查中间结论", "文档、视频、白板场景"],
        ["代码错误", "语法/运行/测试失败", "定位最小错误，解释原因，再给修复提示", "代码案例、练习题"],
        ["错题复盘", "答案错误或维度低于 60", "先让学生解释依据，再给提示梯", "补强材料、同类题"],
        ["资源选择", "学习停滞、偏好不匹配", "根据画像切换表达模态和难度", "视频、导图、课堂或文档"],
    ], [1600, 2400, 3000, 2360])
    add_caption(doc, "表 3-7 主动式辅导触发与策略")

    heading(doc, 2, "3.10 学习效果评估、错题闭环与安全控制")
    add_p(doc, "节点评估以答题记录为第一判据，学生画像只用于生成建议，不参与分数作弊式加权。总分不低于 70 且 concept_understanding、detail_recall、application 三个维度均不低于 60 才通过。代码能运行且输出正确会对 application 维度加分，语法或逻辑错误会扣分；没有对应题型的维度使用其他有效维度的平均值，避免凭空扣分。")
    add_p(doc, "课程评估汇总各节点评估，输出 overall_mastery、concept_completeness、practical_ability 三个量化维度，同时列出优势领域、薄弱领域和后续建议。评估结果写入 CourseLearningAssessment、StudentKnowledgeMastery 和 FeedbackEvent，并触发画像更新。前端通过评估历史、雷达图、热力图和统计看板呈现过程证据。")
    add_p(doc, "安全层面，核心接口通过 JWT 识别用户；资源、课堂、路径、统计和掌握度查询组合 user_id 与 course_id；Milvus 使用 course_id 标量过滤；生产密钥只从环境变量读取。课堂 run token 不包含可直接冒用的授权能力，状态查询仍会核验当前用户。")
    add_table(doc, ["控制层", "机制", "降低的风险"], [
        ["身份", "JWT access/refresh token、用户依赖注入", "未登录访问和会话冒用"],
        ["课程", "course_id 过滤知识、向量、路径与统计", "跨课程知识污染"],
        ["资源", "ResourceItem.user_id 所有权与节点上下文校验", "跨用户资源泄露"],
        ["课堂", "run_id 解码后再次核验 user_id", "课堂任务状态越权"],
        ["配置", ".env.prod 与服务器环境变量注入", "密钥写入源码或镜像"],
        ["生成", "独立质量评估与 fallback 风险标记", "模型失败被误当成高质量结果"],
    ], [1500, 3900, 3960])
    add_caption(doc, "表 3-8 数据隔离、安全与生成风险控制")


def chapter_4(doc: Document) -> None:
    heading(doc, 1, "第四章 技术与功能创新")
    add_p(doc, "本项目的创新不只体现在引入大模型，而是将大模型能力纳入课程知识底座、知识图谱、多智能体协同、质量评估和学习反馈闭环中。系统从“生成一个答案”转向“支撑一轮可追踪的学习决策”。")
    add_table(doc, ["创新点", "传统方式", "本项目方式"], [
        ["图谱约束资源生成", "通用模型直接生成，证据链弱。", "课程材料、语义召回、图谱关系和资源质量评估共同约束。"],
        ["多智能体协同", "单助手完成问答和推荐。", "Supervisor 调度路径、资源、评估、辅导和课堂 Agent。"],
        ["课堂互动闭环", "视频播放或静态文档。", "OpenMAIC 生成互动课堂，课堂事件回写学习反馈。"],
        ["资源可复用", "生成内容只在当前页面可见。", "resource_item 持久化，学习、复习和资源中心复用。"],
        ["学习评估回流", "测验分数只作为结果展示。", "评估结果更新画像、掌握度、图谱颜色和后续路径。"],
        ["工程化部署", "本地演示脚本为主。", "提供 Docker Compose 生产部署、多服务环境变量和 Nginx 入口。"],
    ], [2200, 3500, 3660])
    add_caption(doc, "表 4-1 项目创新点对比")
    heading(doc, 2, "4.1 项目优势分析")
    add_bullets(doc, [
        "学习场景完整：覆盖画像、知识库、图谱、路径、资源、课堂、辅导、评估和反馈。",
        "技术链路真实：前端、后端、OpenMAIC、Remotion、数据库和向量/图谱服务均有对应工程实现。",
        "文档可验证：文档中的模块名称、文件路径、部署组件和测试文件均可在仓库中定位。",
        "答辩叙事清晰：第五章按用户全流程组织，可直接支撑 7 分钟演示视频和 PPT。"
    ])
    heading(doc, 2, "4.2 图谱约束 Agentic RAG 创新")
    add_p(doc, "普通 RAG 常把检索结果作为一次性上下文，本项目进一步把图谱关系、路径节点和反馈状态纳入 Agent 行动。资源 Agent 在生成前执行课程级检索，路径 Agent 使用先修关系，辅导 Agent读取当前节点和评估，质量 Agent 使用课程证据复核结果。RAG 因而从问答增强机制变成贯穿学习闭环的课程证据服务。")
    heading(doc, 2, "4.3 多智能体资源生成与质量闭环创新")
    add_p(doc, "五类资源由不同 Agent 按各自 schema 生成，独立评估 Agent 再以五个维度审查。生成模型和评估模型解耦，评估失败时显式降级；质量结果持久化并在学习页、资源卡片和详情页展示。该设计同时回应“多智能体深度协同”“多模态资源实际生成”和“幻觉问题防控”三项评分关注点。")
    add_image_if_exists(doc, FIGURE_DIR / "06-quality-loop.png", 6.35, "图 4-1 多智能体资源质量闭环")
    heading(doc, 2, "4.4 可解释动态学习路径创新")
    add_p(doc, "路径节点不仅给出顺序，还保存深度、优先级、个性化策略、资源计划、成功标准和补救策略。每次调整保留候选路径快照和调整日志，评审可以从页面和数据库两侧验证“为什么推荐”“为什么调整”“调整后怎样继续”。")
    heading(doc, 2, "4.5 主动式苏格拉底辅导创新")
    add_p(doc, "辅导不默认直接给答案。系统根据问题类型、当前评估和资源上下文，先要求学生解释判断依据，再给渐进提示，最后提供必要解释与迁移练习。它把苏格拉底式方法落实为可测试的 prompt contract 和上下文选择逻辑，而不是在宣传文案中简单贴标签。")
    heading(doc, 2, "4.6 OpenMAIC 个性化课堂创新")
    add_p(doc, "项目没有把开源课堂页面直接嵌入主系统，而是增加 PersonalizedClassroomSpec 适配层。课堂主题、节奏、薄弱点、资源包和补强策略由本项目画像与路径决定；课堂完成后保存为资源，并把学习事件写回本项目。OpenMAIC 保持 AGPL-3.0 许可边界，本项目新增的是个性化规格、后端编排、持久化、权限和反馈闭环。")
    heading(doc, 2, "4.7 老师讲解型 Remotion 视频创新")
    add_p(doc, "教学视频不是把文本逐页铺成幻灯片。VideoGeneratorAgent 先生成 teaching_goal、checkpoint_question、summary 和 shots 分镜，每个镜头包含老师讲解、板书/图示、持续时间和教学目的；后端归一化时长与字段后，再由 Remotion 生成 MP4。分镜契约、后端规范化和前端渲染共同保证输出更接近微课讲解。")
    heading(doc, 2, "4.8 多维评估与错题补强创新")
    add_p(doc, "系统把概念理解、细节回忆和应用能力拆分评分，并将代码实践纳入 application 维度。未达标不是简单提示“再学一次”，而是创建补强分支、生成补强材料、再次评估并在达标后回到主路径。演示数据中存在多条“低分 - 多轮补强 - 达标”的真实轨迹。")
    heading(doc, 2, "4.9 课程级数据隔离与可部署性创新")
    add_p(doc, "课程材料、向量、知识图谱、路径、资源、课堂和评估均携带 course_id；用户私有数据还携带 user_id。生产部署不是只提供开发启动命令，而是由 Nginx、前端、后端、OpenMAIC、MySQL、Redis、Neo4j、Milvus、MinIO 和 etcd 组成的一体化 Compose 编排。")
    heading(doc, 2, "4.10 用户体验创新")
    add_p(doc, "前端围绕学习任务而非技术模块组织信息：学习中心给出下一步行动，路径页解释节点关系，节点页聚合全部资源，质量评分直接可见，课堂生成展示真实进度，辅导器自动带入课程和节点上下文，评估历史把课程评估、节点评估、补强和资源行为合成统一时间线。")
    add_table(doc, ["评价维度", "可见证据", "答辩展示位置"], [
        ["创新价值", "完整学习闭环、苏格拉底辅导、互动课堂、教师讲解视频", "摘要、第四章、PPT 创新页"],
        ["技术创新", "LangGraph、多智能体、图谱约束 RAG、独立质量评估", "架构图、Agent 流程、质量面板"],
        ["功能完善", "画像、知识库、路径、六类资源、辅导、评估", "第五章全流程案例"],
        ["幻觉防控", "课程证据、图谱先修、五维评分、fallback 风险", "图 3-1、图 3-2、资源详情"],
        ["工程可用", "82 个端点、77 个测试文件、生产 Compose", "第六章测试、附录 A 部署"],
    ], [1600, 4200, 3560])
    add_caption(doc, "表 4-2 创新价值与答辩证据映射")


def chapter_5(doc: Document) -> None:
    heading(doc, 1, "第五章 全流程案例演示")
    add_p(doc, "本章使用演示数据库中的匿名化学习轨迹组织一条完整案例。案例学生为“计算机专业大三学生”，有 Python、NumPy、Pandas 和房价预测项目经验，线性代数与概率基础较好、微积分薄弱，每周可投入约 10 小时，偏好先理论后实践、视频与文档，代码调参是主要困难。案例不包含真实姓名、账号、联系方式或密钥。")
    add_callout(doc, "案例验证口径", "本章中的画像、资源数量、路径节点、反馈事件和评估分数来自 learning_profile.sql 演示快照；流程解释来自当前源码。页面图片用于说明当前界面设计与实现，不把设计图当作用户研究统计。")

    heading(doc, 2, "5.1 用户登录、课程进入与学习目标")
    add_p(doc, "学生完成注册登录后进入学习中心，选择“机器学习”课程。Dashboard Service 同时读取画像状态、课程材料状态、当前学习路径、今日目标、推荐动作和最近反馈。若画像未完成，系统推荐先完成画像；若画像和知识库均就绪，则推荐继续当前节点、复习薄弱点或调整学习路径。")
    add_image_if_exists(doc, ROOT / "docs" / "learning-center-page-design-v2.png", 6.0, "图 5-1 学习中心与推荐学习动作")
    add_table(doc, ["输入", "系统判断", "用户看到的结果"], [
        ["登录用户 + course_id", "核验用户、课程和学习状态", "当前课程、完成率、学习时长和下一步动作"],
        ["学习目标", "读取目标期限、每周投入与优先级", "今日目标、推荐节点和进度提示"],
        ["历史反馈", "识别最近低分、薄弱点和未完成任务", "继续学习、复习、补强或重规划入口"],
    ], [2000, 3700, 3660])
    add_caption(doc, "表 5-1 课程入口决策链")

    heading(doc, 2, "5.2 对话式学生画像构建")
    add_p(doc, "画像对话按 8 个维度逐步追问。案例学生先说明专业和项目经历，系统再追问数学基础；当学生表示微积分薄弱后，系统继续了解求职目标、每周投入、认知风格、代码调参困难和资源偏好。全部维度完成后，系统停止继续提问，抽取 StudentProfile 并保存 StudentProfileVersion。")
    add_table(doc, ["对话片段摘要", "抽取字段", "形成的学习策略"], [
        ["“计算机大三，做过房价预测，用过 NumPy、Pandas”", "major、grade、knowledge_base", "从已有项目经验出发，不重复基础工具安装"],
        ["“线代和概率熟悉，微积分没有系统学过”", "knowledge_base、weak_points", "在优化算法前增加微积分与梯度补强"],
        ["“目标是 AI/CV 求职，每周 10 小时”", "learning_goal、learning_pace", "采用稳步路径，突出模型与代码迁移"],
        ["“先系统学理论，再实践；偏好视频和文档”", "cognitive_style、resource_preference", "理论文档 + 老师讲解视频优先，代码作为巩固"],
        ["“调参困难，希望用练习和代码实战巩固”", "weak_points、resource_blueprint", "增加 quiz、code 和参数实验任务"],
    ], [3300, 2200, 3860])
    add_caption(doc, "表 5-2 画像对话到学习策略的映射")

    heading(doc, 2, "5.3 课程知识库创建与材料解析")
    add_p(doc, f"案例课程上传 1 份机器学习 PDF。演示快照中形成 {EVIDENCE['material_chunks']} 个材料切片和 {EVIDENCE['knowledge_points']} 个课程知识点。材料状态从 uploaded 进入 parsing，MinerU 完成结构提取后进行章节识别与分块，BGE-M3 向量写入 Milvus，知识点名称、类别、摘要、关键概念和先修关系写入 MySQL/Neo4j。")
    add_table(doc, ["数据对象", "快照数量", "验证方式"], [
        ["course_material", "1", "材料列表显示文件名、类型、大小、状态和上传时间"],
        ["course_material_chunk", str(EVIDENCE['material_chunks']), "搜索接口返回 chunk、页码、材料名和相关度"],
        ["course_knowledge_point", str(EVIDENCE['knowledge_points']), "知识点树按章节分组，详情显示摘要和先修"],
        ["course_knowledge_base", "1", "知识库状态 ready，保存章节树"],
    ], [2400, 1600, 5360])
    add_caption(doc, "表 5-3 课程知识库演示数据")

    heading(doc, 2, "5.4 知识图谱构建与可视化")
    add_p(doc, "系统根据知识点和先修关系构建图谱，节点颜色与掌握状态合并。案例学生可从“机器学习基本定义”沿先修关系进入训练集、模型、过拟合、线性模型、支持向量机和优化相关知识；点击节点可查看摘要、材料页码、关键概念并进入对应学习页面。")
    add_p(doc, "知识图谱同时为路径 Agent 提供约束。对于微积分薄弱但线代较好的学生，系统不会直接把高阶优化节点排在基础梯度概念之前；对已经通过的基础节点，则可以降低优先级或直接标记为复习。")

    heading(doc, 2, "5.5 个性化路径规划与资源推送")
    add_p(doc, f"演示快照包含 {EVIDENCE['learning_paths']} 条学习路径、{EVIDENCE['path_nodes']} 个路径节点和 {EVIDENCE['path_adjustments']} 条路径调整记录。当前路径节点具有 locked、active、evaluating、passed、branching、branch_passed 和 completed 等状态，前端只允许学生进入符合状态的学习节点。")
    add_image_if_exists(doc, ROOT / "docs" / "learning-path-page-design.png", 6.0, "图 5-2 个性化学习路径与当前节点")
    add_table(doc, ["推荐案例", "画像差异", "路径与资源差异"], [
        ["案例 A：理论优先", "每周 10 小时，微积分弱，偏好视频/文档", "先补梯度与凸优化基础；节点以文档、视频、导图为主，代码随后巩固"],
        ["案例 B：项目驱动", "数学基础好，节奏快，缺少项目拆解", "压缩基础概念，增加代码、练习和项目里程碑；成功标准强调可运行产物"],
        ["案例 C：结构建构", "已有 Python 基础，重视练习和反馈", "先浏览知识图谱，再按章节推进；每个节点增加导图、测验和复盘"],
    ], [2100, 3500, 3760])
    add_caption(doc, "表 5-4 三类画像的路径推荐差异")

    heading(doc, 2, "5.6 多智能体资源生成案例")
    add_p(doc, f"演示快照共有 {EVIDENCE['resource_items']} 条资源记录，覆盖讲解文档、练习题、思维导图、代码案例、教学视频和 OpenMAIC 互动课堂六类。资源不只保存标题，ResourceItem 同时记录知识节点、课程、用户、难度、内容或文件地址、来源模型、版本、状态和质量 metadata。")
    add_image_if_exists(doc, FIGURE_DIR / "11-resource-distribution.png", 6.35, "图 5-3 演示数据资源类型分布")
    add_table(doc, ["案例", "资源类型", "个性化输入", "验证重点"], [
        ["机器学习基本定义", "讲解文档", "已有房价预测经验、理论优先", "使用生活化例子与房价代码，事实来自课程材料"],
        ["过拟合与泛化", "练习题", "需要练习巩固、应用能力待提升", "题型覆盖概念、细节和场景应用，答案可解析"],
        ["K 近邻与维度灾难", "思维导图", "需要建立知识结构", "算法流程、距离度量、K 值选择和维度灾难层级清晰"],
        ["感知机与对偶", "代码案例", "Python 基础较好、调参困难", "代码可执行，解释参数、损失与收敛条件"],
        ["凸优化基础", "教学视频", "微积分薄弱、偏好视频", "老师讲解分镜、板书、检查题和总结完整"],
        ["模型与训练集", "互动课堂", "希望通过讨论和测验巩固", "画像/路径/资源包进入课堂规格，事件回写"],
    ], [1900, 1500, 3100, 2860])
    add_caption(doc, "表 5-5 六类资源生成案例")

    heading(doc, 2, "5.7 OpenMAIC 多模态在线课堂")
    add_p(doc, "学生在节点页点击生成互动课堂。后端先检查是否已经存在同一用户、课程和知识节点的 openmaic_classroom 资源；存在则直接复用，不重复生成。若需新建，则根据当前画像、路径深度、成功标准、薄弱点和已发布资源组装课堂规格，启动 OpenMAIC job，并持续返回进度百分比、当前步骤、提示消息和已生成场景数。")
    add_p(doc, "课堂生成完成后，资源卡片可从学习页、复习入口和资源中心打开。学生的 viewed、progress、duration、rating 和 note 事件写入 ResourceLearningEvent，同时生成 FeedbackEvent，为后续统计、画像更新和路径调整提供证据。")
    add_image_if_exists(doc, FIGURE_DIR / "08-openmaic-flow.png", 6.35, "图 5-4 互动课堂生成、复用与事件回写")

    heading(doc, 2, "5.8 学习评估、错题分析与补强")
    add_p(doc, "案例学生完成节点练习后，Evaluator 根据答题正确率和代码结果给出三维分数。若总分或任一维度未达标，系统创建补强分支并记录 weak_points、recommendation 和 reinforcement strategy。学生完成补强材料与同类题后再次评估；通过后回到主路径。")
    add_table(doc, ["评估案例", "初次结果", "补强过程", "最终结果"], [
        ["机器学习基本概念", "35 分，node_reinforced", "生成补强材料与练习，完成分支评估", "93 分，branch_passed"],
        ["Monte Carlo 相关节点", "25 分，多个维度低于 60", "多轮补强：25 → 20 → 25 → 65 → 68", "82 分，branch_passed"],
        ["KKT 条件", "35 分，概念与应用薄弱", "多轮苏格拉底辅导与同类题：60/45/45/45", "92 分，branch_passed"],
        ["覆盖相关节点", "25 分，未达标", "补强材料、提示梯和再次练习", "92 分，branch_passed"],
    ], [2000, 2100, 3260, 2000])
    add_caption(doc, "表 5-6 演示数据库中的评估补强轨迹")

    heading(doc, 2, "5.9 主动式智能辅导与路径重规划")
    add_p(doc, "在 KKT 条件案例中，辅导器读取当前节点分数和薄弱点，不直接给出结论，而是先询问学生对原始可行性、对偶可行性、互补松弛和梯度条件的判断依据；随后按错误位置提供提示，最后给出必要解释和迁移题。若用户上传公式截图、PDF 或代码文件，附件解析结果会一并进入辅导上下文。")
    add_table(doc, ["辅导案例", "问题输入", "系统响应结构", "闭环动作"], [
        ["概念辨析", "“训练集和测试集为什么不能混用？”", "追问用途 → 反例 → 解释数据泄漏 → 检查题", "推荐讲解文档与测验"],
        ["公式推导", "KKT 梯度条件截图", "识别符号 → 询问前提 → 分步提示 → 迁移练习", "记录薄弱点并补强"],
        ["代码错误", "Python 代码测试失败", "定位最小错误 → 解释原因 → 给修复提示 → 再运行", "结果进入 application 评估"],
        ["错题复盘", "节点总分低于 70", "先复述答题依据 → 提示梯 → 同类题", "生成补强分支"],
        ["资源切换", "“视频还是看不懂”", "读取资源偏好与质量分 → 切换导图/文档/课堂", "资源行为写回画像"],
    ], [1600, 2600, 3300, 1860])
    add_caption(doc, "表 5-7 五类智能辅导案例")

    heading(doc, 2, "5.10 画像更新与下一轮学习")
    add_p(doc, "课程学习过程中，资源浏览、课堂参与、节点评估、补强结果和路径调整持续形成反馈事件。课程完成后，系统生成课程级综合评估，更新知识掌握、薄弱领域、学习节奏和资源偏好，并保存新的画像版本。下一门课程的路径规划将使用更新后的画像，而不是重复首次采集。")
    add_table(doc, ["演示环节", "建议视频画面", "证明点"], [
        ["画像构建", "ProfileChatView / ProfileCardView", "动态画像不少于 6 维，支持自然语言采集。"],
        ["知识库", "KnowledgeWorkspaceView", "课程材料入库、解析、知识点生成。"],
        ["知识图谱", "KnowledgeGraphView", "先修关系、图谱浏览、节点掌握状态。"],
        ["路径学习", "LearningView / NodeStudyView", "个性化路径和资源推送。"],
        ["资源生成", "ResourceCardGrid / KnowledgeResourceView", "不少于 5 类资源及质量评分。"],
        ["互动课堂", "OpenMAIC classroom", "课堂生成、进度展示、课堂资源复用。"],
        ["评估辅导", "AssessmentHistoryView / TutorChatWidget", "评估结果、错题闭环、主动辅导。"],
    ], [1900, 3500, 3960])
    add_caption(doc, "表 5-8 演示视频证据清单")


def chapter_6(doc: Document) -> None:
    heading(doc, 1, "第六章 系统测试与验证")
    heading(doc, 2, "6.1 测试目标与策略")
    add_p(doc, "测试围绕“功能是否存在、数据是否隔离、智能体契约是否稳定、长流程是否可恢复、前端是否正确展示证据、生产构建是否成立”六类风险设计。后端使用 pytest 验证 Service、Agent 和 API 契约；主前端使用 Vitest 验证接口封装、路径图、资源状态、课堂进度、辅导上下文和布局；OpenMAIC 使用 Vitest 与 Playwright 测试课堂生成、交互、安全和导出。")
    add_image_if_exists(doc, FIGURE_DIR / "10-test-pyramid.png", 6.35, "图 6-1 自动化测试分层")
    add_table(doc, ["测试层", "代表范围", "关键风险"], [
        ["函数与契约", "resourceQuality、learningPathGraph、tutorGuidance、storyboard", "边界值、字段归一化和跨版本兼容"],
        ["Service/Agent", "Supervisor、资源评估、路径、课堂规格、辅导", "智能体职责、上下文传递和降级行为"],
        ["API", "auth、classroom、resource、assessment、path", "鉴权、课程/用户隔离和响应契约"],
        ["前端组件", "学习页、课堂进度、评估历史、资源卡片", "证据可见、状态切换和入口可用"],
        ["构建与部署", "vue-tsc、Vite、Compose 配置、健康检查", "类型错误、打包失败和部署配置断链"],
        ["端到端", "OpenMAIC generation-flow、full-happy-path", "课堂生成与交互主流程"],
    ], [1600, 3600, 4160])
    add_caption(doc, "表 6-1 测试分层与风险覆盖")

    heading(doc, 2, "6.2 本次实际验证结果")
    add_p(doc, "以下结果来自 2026 年 7 月 17 日在当前 Windows PowerShell 工作区内的实际执行。测试命令和结果均保留失败信息，不把未执行或失败的检查写成通过。")
    add_table(doc, ["验证项", "执行结果", "结论"], [
        ["后端核心 pytest", TEST_RESULTS["backend"], "Supervisor、资源质量、课堂规格/生成、辅导契约和学习中心核心路径通过"],
        ["主前端 Vitest", TEST_RESULTS["frontend"], "前端 API、路径、资源、课堂、辅导、评估和 Remotion 契约通过"],
        ["OpenMAIC Vitest", TEST_RESULTS["openmaic"], "核心测试通过；存在 1 个 Windows 路径分隔符断言失败"],
        ["前端生产构建", TEST_RESULTS["build"], "类型检查和生产打包成功；存在大 chunk 优化警告"],
    ], [2100, 3100, 4160])
    add_caption(doc, "表 6-2 本次自动化测试与构建结果")
    add_callout(doc, "已知测试问题", "OpenMAIC tests/eval/shared/run-dir.test.ts 使用 runDir.split('/') 获取时间戳段。在 Windows 路径中，盘符 C: 仍保留在字符串内，导致“结果不应包含冒号”的断言失败。实际生成的末级时间戳 2026-07-16T19-13-51 不含冒号或点；该失败属于测试对路径分隔符的跨平台假设，不等同于课堂运行失败。")
    add_callout(doc, "构建观察", "Vite 构建成功，但提示部分 chunk 超过 500 kB。该问题不阻塞初赛演示，后续可通过动态 import 和 manualChunks 拆分 ECharts、Markdown/KaTeX、QuizViewer 等较大依赖。")

    heading(doc, 2, "6.3 核心功能测试矩阵")
    add_table(doc, ["功能", "前置条件", "操作", "预期结果", "证据"], [
        ["画像构建", "已登录、无完整画像", "完成 8 维对话", "生成完整画像并停止追问，保存版本", "profile prompt/model、对话测试"],
        ["知识库", "课程存在", "上传 PDF 并等待处理", "材料 ready、chunk 可检索、知识点可查看", "knowledge service、236 chunks"],
        ["知识图谱", "知识点已抽取", "构建并打开图谱", "节点/边可见，按课程过滤并叠加掌握度", "knowledge_graph API/test"],
        ["路径规划", "画像和知识库 ready", "点击生成路径", "生成节点顺序、资源计划和成功标准", "path tests、149 nodes"],
        ["资源生成", "当前节点 active", "生成五类核心资源", "资源发布、质量 metadata 可见、节点绑定", "resource tests、108 items"],
        ["教学视频", "video 在资源计划中", "触发视频 Agent", "生成规范化分镜并渲染可播放 MP4", "storyboard/render tests"],
        ["互动课堂", "节点已有资源", "生成并轮询课堂", "展示进度，完成后保存并可复用", "classroom tests"],
        ["节点评估", "已提交练习/代码", "提交评估", "返回三维分数，通过或创建补强分支", "assessment service/events"],
        ["智能辅导", "当前节点和评估存在", "提问或上传附件", "苏格拉底式回复并推荐高质量资源", "tutor tests"],
        ["路径调整", "产生低分反馈", "触发 adjust", "记录候选快照、调整理由和新路径", "RL/path tests、14 logs"],
    ], [1300, 1800, 1700, 2860, 1700])
    add_caption(doc, "表 6-3 核心功能测试矩阵")

    heading(doc, 2, "6.4 数据验证与案例覆盖")
    add_p(doc, "演示数据库快照为端到端走查提供了可重复数据。它包含 3 份学生画像、6 个画像版本、51 个课程知识点、236 个材料切片、13 条学习路径、149 个路径节点、14 条路径调整记录、108 条资源记录、43 条反馈事件和 281 条学习会话记录。上述数量来自 SQL dump 的 INSERT 记录统计。")
    add_table(doc, ["评分要求", "最低数量", "本文档案例", "覆盖状态"], [
        ["资源生成案例", "不少于 5 个", "表 5-5 给出 6 类资源案例；快照有 108 条资源", "已覆盖"],
        ["路径推荐案例", "3-5 个", "表 5-4 给出 3 类画像路径差异", "已覆盖"],
        ["智能辅导案例", "不少于 5 个", "表 5-7 给出 5 类辅导案例", "已覆盖"],
        ["学习评估案例", "不少于 3 个", "表 5-6 给出 4 条补强轨迹", "已覆盖"],
        ["动态画像", "不少于 6 维", "8 维画像、6 条版本记录", "已覆盖"],
        ["多模态资源", "不少于 5 类", "5 类核心 Agent + OpenMAIC 课堂", "已覆盖"],
    ], [2100, 1700, 3900, 1860])
    add_caption(doc, "表 6-4 评分指标案例覆盖")

    heading(doc, 2, "6.5 非功能测试与剩余风险")
    add_table(doc, ["维度", "当前验证", "剩余风险与改进"], [
        ["性能", "资源任务异步化、课堂进度轮询、批量 embedding", "尚缺多用户并发压测和长时间稳定性数据"],
        ["可靠性", "任务 stale 检测、MinerU 回退、质量评估 fallback", "外部模型限流和网络抖动仍需熔断/重试指标"],
        ["安全", "JWT、user_id/course_id 隔离、环境变量", "需要上线前补充依赖漏洞扫描、HTTPS 和备份演练"],
        ["兼容性", "Chrome/Windows 开发环境、响应式 OpenMAIC", "需补充 Safari、移动端和 Linux GPU 环境验证"],
        ["可维护性", "API/Service/Agent/Model 分层与契约测试", "NodeStudyView 等大页面仍可继续拆分"],
        ["可观测性", "日志、任务状态和健康检查", "需接入指标、链路追踪和告警系统"],
    ], [1600, 3600, 4160])
    add_caption(doc, "表 6-5 非功能验证与剩余风险")


def chapter_7(doc: Document) -> None:
    heading(doc, 1, "第七章 总结与展望")
    heading(doc, 2, "7.1 项目总结")
    add_p(doc, "本项目围绕高等教育个性化学习场景，完成了从学习画像、课程知识库、知识图谱、路径规划、多类型资源生成、OpenMAIC 互动课堂、智能辅导到学习效果评估的闭环设计与工程实现。系统具备真实前后端、后端智能体模块、数据库模型、测试文件和 Docker 生产部署配置，可支撑初赛作品提交和后续答辩演示。")
    add_p(doc, f"从工程证据看，系统已形成 {EVIDENCE['profile_dimensions']} 维画像、{EVIDENCE['base_agents']} 个 BaseAgent、{EVIDENCE['api_endpoints']} 个 API 端点、六类学习资源和 {EVIDENCE['compose_services']} 服务生产编排；演示快照记录了完整的路径、资源、反馈和补强轨迹。项目的核心价值是把大模型生成能力放入课程证据、多智能体协同和学习反馈闭环，使个性化学习从“推荐内容”提升为“持续决策”。")
    heading(doc, 2, "7.2 不足与改进方向")
    add_bullets(doc, [
        "继续补充真实课堂使用数据和多学生案例，使评估效果更具统计说服力。",
        "完善资源质量评估的可视化报告，让每个资源的证据、风险和修订建议更容易被评审看到。",
        "进一步统一生产部署脚本、环境变量和 OpenMAIC 子域名配置，降低上线部署成本。",
        "补充更多课程材料和跨课程案例，验证系统从机器学习课程扩展到其他课程的能力。",
    ])
    heading(doc, 2, "7.3 未来展望")
    add_p(doc, "后续系统可沿三个方向扩展：一是沉淀课程知识库和资源案例，形成可复用的高校课程智能体资源库；二是强化学习效果评估与教师端管理，使系统不仅服务学生自学，也服务教师课程改进；三是开放标准接口，支持接入学校 LMS、在线课程平台和私有知识库，形成更完整的 AI Native 教育应用生态。")


def references(doc: Document) -> None:
    heading(doc, 1, "参考文献")
    refs = [
        "[1] 第十五届中国软件杯大学生软件设计大赛. A3 基于大模型的个性化资源生成与学习多智能体系统开发评分表, 2026.",
        "[2] Yao S, Zhao J, Yu D, et al. ReAct: Synergizing Reasoning and Acting in Language Models. ICLR, 2023. https://arxiv.org/abs/2210.03629",
        "[3] Shinn N, Cassano F, Berman E, et al. Reflexion: Language Agents with Verbal Reinforcement Learning. NeurIPS, 2023. https://arxiv.org/abs/2303.11366",
        "[4] Edge D, Trinh H, Cheng N, et al. From Local to Global: A Graph RAG Approach to Query-Focused Summarization. Microsoft Research, 2024.",
        "[5] Chen J, Xiao S, Zhang P, et al. BGE M3-Embedding: Multi-Lingual, Multi-Functionality, Multi-Granularity Text Embeddings. 2024. https://arxiv.org/abs/2402.03216",
        "[6] Wang B, Xu C, Zhao X, et al. MinerU: An Open-Source Solution for Precise Document Content Extraction. 2024. https://arxiv.org/abs/2409.18839",
        "[7] LangChain. LangGraph Python API Reference: Stateful, Multi-Actor Applications with LLMs as Graphs. https://reference.langchain.com/python/langgraph/overview",
        "[8] Milvus Documentation. Basic Vector Search and Scalar Filtering. https://milvus.io/docs/single-vector-search.md",
        "[9] Neo4j Documentation. Graph Database Concepts and Cypher Manual. https://neo4j.com/docs/",
        "[10] THU-MAIC. OpenMAIC: Open Multi-Agent Interactive Classroom. https://github.com/THU-MAIC/OpenMAIC",
        "[11] Remotion Documentation. Programmatic Video Creation with React. https://www.remotion.dev/docs/",
        "[12] FastAPI Documentation. https://fastapi.tiangolo.com/",
        "[13] Vue.js Documentation. https://vuejs.org/guide/",
        "[14] Docker Documentation. Docker Compose. https://docs.docker.com/compose/",
    ]
    for item in refs:
        add_p(doc, item, after=5)


def appendices(doc: Document) -> None:
    heading(doc, 1, "附录 A 部署运行说明")
    add_p(doc, "项目提供单机 Docker Compose 生产部署方案。目标环境为 Linux 云服务器，建议至少 4 核 16 GB 内存；若需要频繁渲染 Remotion 视频或并发生成课堂，应提高 CPU、内存和磁盘配置。主学习系统与 OpenMAIC 建议分别使用 app.example.com 和 classroom.example.com 两个域名。")
    add_numbers(doc, [
        "复制 .env.prod.example 为 .env.prod，并替换域名、密钥、数据库密码和模型 API Key。",
        "确认 app.example.com 指向主学习系统域名，classroom.example.com 指向 OpenMAIC 课堂域名。",
        "运行 docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build。",
        "使用 docker compose ps 和 logs -f backend 检查服务状态。",
        "通过 /api/health、主应用域名和课堂域名完成部署验证。"
    ])
    add_table(doc, ["服务", "容器职责", "主要依赖/端口"], [
        ["nginx", "主域名与课堂域名反向代理", "80/443，依赖 frontend/backend/openmaic"],
        ["frontend", "Vue 生产静态站点", "由 Nginx 访问"],
        ["backend", "FastAPI、Agent、知识库、资源与评估", "MySQL、Redis、Neo4j、Milvus、OpenMAIC"],
        ["openmaic", "互动课堂生成与播放", "DeepSeek 兼容接口、持久化卷"],
        ["mysql", "业务主库", "3306，持久化卷"],
        ["redis", "任务 broker/result 与缓存", "6379，AOF"],
        ["neo4j", "课程知识图谱", "7687，持久化卷"],
        ["milvus", "课程向量检索", "19530，依赖 etcd/MinIO"],
        ["minio", "Milvus 对象存储", "9000/9001"],
        ["etcd", "Milvus 元数据协调", "2379"],
    ], [1600, 4300, 3460])
    add_caption(doc, "表 A-1 生产部署服务清单")
    add_table(doc, ["检查项", "验证命令/方式", "通过标准"], [
        ["服务状态", "docker compose ... ps", "10 个服务均为 running/healthy"],
        ["后端健康", "curl https://app.example.com/api/health", "返回 code=0、status=running"],
        ["主前端", "浏览器访问主域名", "登录页可加载，静态资源无 404"],
        ["课堂服务", "浏览器访问课堂域名", "OpenMAIC 页面与 API 可访问"],
        ["知识库", "上传小型 PDF 并检索", "材料 ready，检索有课程切片"],
        ["课堂生成", "节点页生成课堂", "进度可见，完成后可重复打开"],
        ["安全", "检查镜像和仓库", "无 .env、API Key、数据库密码被提交"],
    ], [1800, 4200, 3360])
    add_caption(doc, "表 A-2 部署验收清单")
    add_callout(doc, "生产注意事项", "本地 backend/.env 可能包含真实密钥，不得直接上传服务器或纳入提交包。生产环境应启用 HTTPS、数据库备份、日志轮转、资源容量监控和外部模型限流；多人高并发场景应将数据库、对象存储和模型服务拆分为独立托管服务。")

    heading(doc, 1, "附录 B 测试数据与案例索引")
    add_table(doc, ["数据表/资产", "演示快照数量", "文档用途"], [
        ["student_profile", str(EVIDENCE['student_profiles']), "三类匿名学习者画像"],
        ["student_profile_version", str(EVIDENCE['profile_versions']), "证明画像支持版本更新"],
        ["course_knowledge_point", str(EVIDENCE['knowledge_points']), "知识图谱和路径节点来源"],
        ["course_material_chunk", str(EVIDENCE['material_chunks']), "RAG 原文证据"],
        ["learning_path / node", f"{EVIDENCE['learning_paths']} / {EVIDENCE['path_nodes']}", "路径、状态和节点资源计划"],
        ["path_adjustment_log", str(EVIDENCE['path_adjustments']), "动态路径调整证据"],
        ["resource_item", str(EVIDENCE['resource_items']), "六类资源案例和资源分布"],
        ["feedback_event", str(EVIDENCE['feedback_events']), "低分、补强、通过和资源行为闭环"],
        ["study_session", str(EVIDENCE['study_sessions']), "学习时长、趋势与统计"],
    ], [3000, 1900, 4460])
    add_caption(doc, "表 B-1 演示数据快照索引")
    add_table(doc, ["提交材料", "建议文件/目录", "内容说明"], [
        ["项目源码", "backend/、frontend/、OpenMAIC/", "后端、主前端和互动课堂工程"],
        ["数据集", "learning_profile.sql、storage/materials/", "匿名化演示数据与课程材料；提交前再次脱敏"],
        ["模型/服务配置", ".env.prod.example、docker-compose.prod.yml", "只提交模板，不提交真实 .env"],
        ["部署文件", "deploy/nginx.conf、frontend/backend/OpenMAIC Dockerfile", "完整生产编排"],
        ["测试资产", "tests/、frontend/src/**/*.test.ts、OpenMAIC/tests/", "后端、前端、课堂测试"],
        ["参赛文档", "docs/competition/作品设计实现方案-正式稿.docx/pdf", "设计、开发、测试、部署和 AI Coding 说明"],
    ], [1900, 3600, 3860])
    add_caption(doc, "表 B-2 初赛文件整理建议")

    heading(doc, 1, "附录 C AI Coding 工具使用说明")
    add_p(doc, "开发过程中使用 AI Coding 工具辅助需求梳理、代码生成、重构、测试编写、文档整理和问题定位。AI 工具不作为最终责任主体：核心业务逻辑由团队确认，AI 生成内容必须经过代码审查、自动化测试、构建验证和人工验收；涉及模型密钥、学生数据和部署凭据的内容不得交给外部不可信环境。")
    add_table(doc, ["使用场景", "辅助内容", "人工校验"], [
        ["需求与文档", "整理评分表、生成说明书初稿、梳理演示脚本。", "团队对照赛题要求修订。"],
        ["代码实现", "生成 API、组件、测试和类型定义草稿。", "运行单测、构建和人工 review。"],
        ["调试定位", "分析报错、定位模块、提出修复路径。", "最小复现和回归验证。"],
        ["测试补充", "生成边界用例和契约测试。", "确认测试覆盖真实业务风险。"],
    ], [1800, 4200, 3360])
    add_caption(doc, "表 C-1 AI Coding 使用场景与人工校验")
    add_image_if_exists(doc, FIGURE_DIR / "12-ai-coding-governance.png", 6.35, "图 C-1 AI Coding 使用与人工治理流程")
    add_table(doc, ["责任边界", "团队负责", "AI 工具可辅助"], [
        ["需求", "赛题理解、范围、优先级和验收标准", "整理材料、提出问题、生成初稿"],
        ["架构", "组件边界、数据安全、技术选型", "比较方案、检查一致性"],
        ["代码", "合并决策、业务正确性、许可证", "生成局部实现、重构建议"],
        ["测试", "风险识别、覆盖判断、结果确认", "生成用例、分析失败日志"],
        ["文档", "事实、数据、案例、最终表述", "排版、结构化、术语一致性"],
        ["提交", "脱敏、授权、可运行性和诚信声明", "生成清单、执行静态检查"],
    ], [1800, 3700, 3860])
    add_caption(doc, "表 C-2 AI Coding 责任边界")


def write_markdown(doc: Document) -> None:
    lines = ["# 基于大模型的个性化资源生成与学习多智能体系统开发", "", "作品设计实现方案", ""]
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            paragraph = Paragraph(child, doc._body)
            value = paragraph.text.strip()
            if not value or value == "目录将在打开文档时自动更新":
                continue
            style = paragraph.style.name if paragraph.style else ""
            if style == "Heading 1":
                lines.extend([f"# {value}", ""])
            elif style == "Heading 2":
                lines.extend([f"## {value}", ""])
            elif style == "Heading 3":
                lines.extend([f"### {value}", ""])
            elif style.startswith("List Bullet"):
                lines.append(f"- {value}")
            elif style.startswith("List Number"):
                lines.append(f"1. {value}")
            else:
                lines.extend([value, ""])
        elif child.tag == qn("w:tbl"):
            table = Table(child, doc._body)
            rows = [[cell.text.strip().replace("\n", "<br>") for cell in row.cells] for row in table.rows]
            if not rows:
                continue
            lines.append("| " + " | ".join(rows[0]) + " |")
            lines.append("| " + " | ".join(["---"] * len(rows[0])) + " |")
            for row in rows[1:]:
                lines.append("| " + " | ".join(row) + " |")
            lines.append("")
    MARKDOWN_PATH.write_text("\n".join(lines), encoding="utf-8")


def build() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    generate_figures()
    doc = Document()
    configure_document(doc)
    set_running_header_footer(doc.sections[0])
    doc.core_properties.title = "基于大模型的个性化资源生成与学习多智能体系统开发 - 作品设计实现方案"
    doc.core_properties.subject = "第十五届中国软件杯大学生软件设计大赛 A3 赛题参赛文档"
    doc.core_properties.author = "参赛团队"
    doc.core_properties.keywords = "多智能体, 个性化学习, RAG, 知识图谱, OpenMAIC"
    add_cover(doc)
    add_summary(doc)
    add_toc(doc)
    chapter_1(doc)
    chapter_2(doc)
    chapter_3(doc)
    chapter_4(doc)
    chapter_5(doc)
    chapter_6(doc)
    chapter_7(doc)
    references(doc)
    appendices(doc)
    doc.save(OUT_PATH)
    write_markdown(doc)
    print(OUT_PATH)


if __name__ == "__main__":
    build()
