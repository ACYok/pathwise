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
    _box(draw, (820, 220, 1380, 340), "智径课堂", fill="#E8F3F0", outline="#138A72", title=True, width=18)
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

    image, draw = _canvas("智径课堂系统总体架构图", "用户目标、交互界面、业务服务、智能体、AI 能力与数据基础设施分层协同")
    layers = [
        ("用户与目标层", "大学生 / 课程目标 / 学习时间 / 已有基础 / 当前薄弱点 / 资源偏好", "#F7F2F1"),
        ("交互层", "Vue 3 / TypeScript / Ant Design Vue / ECharts / Markmap / SSE 状态反馈", "#EEF4FA"),
        ("业务服务层", "FastAPI：画像、知识库、图谱、路径、资源、课堂、辅导、评估与统计", "#F6F8FB"),
        ("智能体编排层", "LangGraph Supervisor：规划、生成、质量审查、评估、补强、画像更新与辅导", "#E8F3F0"),
        ("AI 能力层", "DeepSeek 兼容接口 / MinerU / BGE-M3 / Remotion / OpenMAIC / 视觉与图像模型", "#FFF7E8"),
        ("数据基础设施层", "MySQL / Redis / Neo4j / Milvus / MinIO / etcd / Docker Compose / Nginx", "#F7F2F1"),
    ]
    for i, (name, body, fill) in enumerate(layers):
        y = 205 + i * 155
        _box(draw, (120, y, 430, y + 108), name, fill=fill, title=True)
        _box(draw, (485, y, 2080, y + 108), body, fill=fill, width=32)
        if i < len(layers) - 1:
            _arrow(draw, (1100, y + 108), (1100, y + 155))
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
    if level == 1 and len(doc.element.body):
        last = doc.element.body[-1]
        if (
            last.tag == qn("w:p")
            and not Paragraph(last, doc._body).text.strip()
            and not last.findall(".//" + qn("w:fldChar"))
            and not last.findall(".//" + qn("w:instrText"))
        ):
            doc.element.body.remove(last)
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
        # Keep compact rows intact, but let dense narrative rows flow across
        # pages so long tables do not leave half-empty pages before chapters.
        if sum(len(str(value)) for value in row) <= 90:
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


def add_screenshot_placeholder(
    doc: Document,
    caption: str,
    suggested_screen: str,
    operation_state: str,
    evidence_focus: str,
) -> None:
    """Reserve a stable, replaceable screenshot area without embedding a UI image."""
    table = doc.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    set_table_width(table, [9360])
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    row = table.rows[0]
    tr_pr = row._tr.get_or_add_trPr()
    height = OxmlElement("w:trHeight")
    height.set(qn("w:val"), "4700")
    height.set(qn("w:hRule"), "atLeast")
    tr_pr.append(height)

    cell = row.cells[0]
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    set_cell_margins(cell, top=240, start=320, bottom=240, end=320)
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right"):
        border = borders.find(qn(f"w:{edge}"))
        if border is None:
            border = OxmlElement(f"w:{edge}")
            borders.append(border)
        border.set(qn("w:val"), "dashed")
        border.set(qn("w:sz"), "10")
        border.set(qn("w:color"), "AAB4AE")

    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    title = p.add_run("系统截图预留")
    set_run_font(title, "Microsoft YaHei", 15, RGBColor(120, 132, 125), True)
    for label, value in (
        ("建议截图", suggested_screen),
        ("操作状态", operation_state),
        ("取证重点", evidence_focus),
    ):
        p = cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(4)
        r1 = p.add_run(f"{label}：")
        set_run_font(r1, "Microsoft YaHei", 10.5, RGBColor(120, 132, 125), True)
        r2 = p.add_run(value)
        set_run_font(r2, "SimSun", 10.5, RGBColor(120, 132, 125))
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
    run = header.add_run("第十五届中国软件杯大学生软件设计大赛 - 智径课堂作品设计实现方案")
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
    add_p(doc, "智径课堂", align=WD_ALIGN_PARAGRAPH.CENTER, size=26, bold=True, font="Microsoft YaHei", color=DARK_BLUE, after=8)
    add_p(doc, "基于大模型的个性化资源生成与学习多智能体系统", align=WD_ALIGN_PARAGRAPH.CENTER, size=15, font="Microsoft YaHei", color=MUTED, after=28)
    table = doc.add_table(rows=3, cols=2)
    table.style = "Table Grid"
    set_table_width(table, [2100, 6000])
    rows = [
        ("赛题名称", "基于大模型的个性化资源生成与学习多智能体系统开发"),
        ("作品名称", "智径课堂"),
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
        "智径课堂是一套面向高等教育课程的个性化资源生成与学习多智能体系统。“智”表示由多智能体围绕学习目标持续决策，“径”表示学习路径会随画像、掌握度和评估结果动态变化，“课堂”表示系统把资源、互动、辅导与评估组织为真实学习过程。它不是资源展示平台，也不是通用大模型问答工具，而是一套围绕课程证据、学生状态和学习结果持续决策的学习闭环系统。",
        "系统以八维对话式画像为入口，以课程私有知识库和知识图谱为事实与结构底座，通过 LangGraph Supervisor 编排画像、路径、资源、质量审查、评估、补强、课堂与辅导等专业 Agent，形成“画像构建 - 材料入库 - 图谱约束 - 摸底诊断 - 路径规划 - 资源与课堂生成 - 三维评估 - 补强与路径调整 - 画像更新”的完整闭环。",
    ]:
        add_p(doc, text)
    add_bullets(doc, [
        "课程知识底座：上传课程材料后，系统通过 MinerU 解析、BGE-M3 向量化、Milvus 语义召回、Neo4j 知识图谱建模和 MySQL 原文切片存储，支撑后续生成与规划。",
        "多智能体协同：后端包含 Supervisor、Path Planner、Resource Agents、Evaluator、Tutor、Classroom Agent 等角色，并通过统一 API 服务学习页面。",
        "多模态资源生成：系统支持讲解文档、练习题、思维导图、代码案例、Remotion 教学视频和 OpenMAIC 智径互动课堂六类资源，并以五维独立质量审查控制事实依据、知识对齐、个性化、格式有效性与学习价值。",
        "个性化学习闭环：节点评估从概念理解、细节回忆和实践应用三个维度判定达标情况，并通过 BKT 掌握度、反馈事件和资源行为驱动补强分支、路径重规划和画像更新。",
        "多模态智能辅导：导师可结合课程材料、当前路径、评估结果和高质量资源进行苏格拉底式辅导，支持识别题目截图、公式、图表和报错，并可按讲解需要生成配图。",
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
    add_callout(doc, "本章回答的问题", "智径课堂如何把学生需求、课程知识、大模型能力和学习结果组织为一个可运行、可追踪、可部署的系统，而不是把多个 AI 功能简单堆叠在同一页面。")

    heading(doc, 2, "2.1 总体设计思路")
    add_p(doc, "智径课堂以“学习闭环优先、课程证据优先、状态契约优先”为总体设计原则。学习闭环优先，是指画像、知识、路径、资源、课堂、评估和反馈必须前后连接；课程证据优先，是指生成和辅导尽量从当前课程材料、知识节点和图谱关系取得依据；状态契约优先，是指长耗时生成、节点达标、补强分支和路径调整均以可持久化状态表达，前端展示真实进度而非模拟动画。")
    add_p(doc, "系统以学生的课程目标为起点：先完成八维画像，再把课程材料转化为可检索知识库和可推理知识图谱；随后结合知识点摸底、掌握度和先修关系生成可执行路径；学习节点内生成资源和互动课堂；节点评估结果继续更新掌握度、画像和路径。由此，“个性化”不只体现在回答语气上，而是落在学习顺序、资源组合、任务深度、达标标准和补强动作上。")
    add_image_if_exists(doc, FIGURE_DIR / "03-learning-loop.png", 6.35, "图 2-1 智径课堂个性化学习业务闭环")

    heading(doc, 2, "2.2 六层系统架构")
    add_table(doc, ["架构层", "核心组成", "输入与输出", "设计价值"], [
        ["用户与目标层", "学生、课程、学习目标、时间预算、已有基础", "输入学习诉求；输出可验证的阶段目标", "把技术能力始终约束在具体学习任务中。"],
        ["交互呈现层", "Vue 3、TypeScript、Ant Design Vue、ECharts、Markmap", "输入用户操作；输出路径、资源、图谱、评估与进度", "用同一课程上下文串联页面，降低跨模块切换成本。"],
        ["业务服务层", "FastAPI、Pydantic、SQLAlchemy、SSE/状态接口", "接收业务请求；返回鉴权后的领域数据与任务状态", "隔离前端、模型和存储变化，形成稳定 API 契约。"],
        ["智能体编排层", "LangGraph Supervisor 与专业 Agent", "读取共享状态；输出阶段结果、事件和下一跳", "让规划、生成、审查、评估和辅导各自承担单一职责。"],
        ["AI 能力层", "DeepSeek 兼容接口、MinerU、BGE-M3、Remotion、OpenMAIC、视觉/图像模型", "提供解析、检索、生成、渲染、互动和多模态理解", "按任务选择模型和工具，避免单模型包办所有流程。"],
        ["数据基础设施层", "MySQL、Redis、Neo4j、Milvus、MinIO、etcd", "保存业务事实、事件、关系、向量、文件和任务状态", "保证过程可恢复、结果可复用、决策可追踪。"],
    ], [1350, 2650, 2880, 2480])
    add_caption(doc, "表 2-1 智径课堂六层架构及职责")
    add_image_if_exists(doc, FIGURE_DIR / "02-system-architecture.png", 6.35, "图 2-2 智径课堂系统总体架构图")
    add_p(doc, "六层架构的关键边界是：浏览器只访问本项目统一入口；FastAPI 负责鉴权、课程上下文和领域规则；LangGraph 负责跨 Agent 状态流转；OpenMAIC 与 Remotion 作为专业生成引擎被适配而非侵入主业务；MySQL 保存可审计事实，Milvus 负责语义召回，Neo4j 负责关系约束。模型或外部能力可以替换，但画像、路径、资源、评估和反馈的数据契约保持稳定。")

    heading(doc, 2, "2.3 前端界面与学习工作流实现")
    add_p(doc, "前端采用 Vue 3 + Vite + TypeScript，页面不是按技术组件罗列，而是按学生的学习任务组织。DashboardView 通过四步引导把首次使用者依次带到画像、教材、图谱和学习路径；LearningView 负责摸底、路径解释和推荐动作；NodeStudyView 把概念学习、智径互动课堂、实践练习和学习评估组织为同一节点内的连续阶段；TutorView、AssessmentHistoryView 和 StatisticsView 分别承担辅导、证据回顾和学习分析。React 19 仅用于 Remotion 教学视频渲染，不是主前端框架。")
    add_table(doc, ["用户任务", "主要页面", "核心交互", "系统状态依据"], [
        ["完成初始准备", "DashboardView、ProfileChatView", "四步引导、八维画像采集、完成卡片", "profile_complete、材料数、图谱状态、path_planned"],
        ["建立课程知识", "KnowledgeView、KnowledgeGraphView", "上传材料、提取知识点、构建图谱、结构/掌握度切换", "material.status、node/edge_count、mastery"],
        ["规划学习顺序", "LearningView", "知识点摸底、生成/调整路径、查看推荐动作和目标覆盖", "path、node status、priority、goal contract"],
        ["完成知识节点", "NodeStudyView", "浏览六类资源、生成课堂、实践、提交评估、进入补强", "resource task、classroom progress、evaluation、branch"],
        ["获得即时帮助", "TutorView", "选择课程/节点、上传附件、流式问答、查看资源来源", "path context、attachments、quality_score、conversation"],
        ["回顾学习证据", "AssessmentHistoryView、StatisticsView", "筛选评估、查看薄弱点、趋势、雷达与热力图", "assessment、feedback、mastery、study session"],
    ], [1650, 2250, 3050, 2410])
    add_caption(doc, "表 2-2 前端页面与学习任务映射")

    heading(doc, 2, "2.4 用户体验与长流程状态设计")
    add_table(doc, ["策略", "实现方式", "体验价值"], [
        ["前置门控", "画像未完成时，路径页显示完成画像入口；画像和图谱未就绪时不允许直接规划。", "避免在缺少个性化依据时生成看似个性化的路径。"],
        ["下一步明确", "学习中心和路径页根据当前状态生成继续学习、复习、补强或规划动作。", "学生进入系统后无需自行判断应该先做什么。"],
        ["节点内聚合", "概念、课堂、实践、评估和补强在同一 NodeStudyView 内连续完成。", "减少跳转并保持知识点、资源和评估上下文一致。"],
        ["真实进度", "资源任务、Agent SSE 和课堂进度返回步骤、百分比、消息与场景数量。", "长耗时 AI 任务可感知、可恢复、可重试。"],
        ["结果可解释", "路径显示个性化原因和成功标准，评估显示三维分数，资源显示质量信息。", "把系统判断转化为学生可理解的学习依据。"],
        ["复用与恢复", "资源、课堂、会话和评估均持久化；路由加载失败有恢复处理。", "刷新或再次进入后仍能继续学习，避免一次性生成。"],
    ], [1700, 4600, 3060])
    add_caption(doc, "表 2-3 关键用户体验策略")

    heading(doc, 2, "2.5 后端领域服务与数据契约")
    add_p(doc, f"后端按 API、Schema、Service、Agent 和 Model 分层。app.main 注册 {EVIDENCE['route_domains']} 个业务路由域，覆盖 auth、chat、classroom、knowledge、knowledge_graph、mastery、path、profile、resource、tutor、assessment、feedback、code、agents、conversation、courses、statistics 和 dashboard。静态统计得到 {EVIDENCE['api_endpoints']} 个 API 端点，说明系统已经形成从界面操作到领域数据持久化的完整接口面。")
    add_table(doc, ["领域服务", "关键输入", "持久化结果", "下游使用者"], [
        ["画像服务", "多轮对话、八维信息", "StudentProfile、StudentProfileVersion、resource_blueprint", "路径、资源、课堂、导师"],
        ["知识服务", "课程材料、course_id", "材料、chunk、章节树、知识点、向量", "检索、图谱、资源生成"],
        ["路径服务", "画像、图谱、自评、掌握度、目标", "路径、节点、分支、候选快照、调整日志", "节点学习、推荐动作、统计"],
        ["资源服务", "知识节点、课程证据、画像、资源计划", "ResourceTask、ResourceItem、质量 metadata", "节点页、资源中心、导师"],
        ["课堂服务", "画像、路径节点、资源包、薄弱点", "run 状态、课堂资源、学习事件", "节点学习、反馈与统计"],
        ["评估服务", "答案、代码结果、节点上下文", "三维分数、掌握度、反馈、补强分支", "路径调整、导师、画像更新"],
    ], [1500, 2600, 3100, 2160])
    add_caption(doc, "表 2-4 核心领域服务的数据契约")
    add_p(doc, "长任务不依赖单个 HTTP 请求一直保持连接。资源生成使用任务状态，课堂生成返回 run_id，Tutor 使用 SSE 流式输出，Supervisor 将每个阶段发布为可观测事件；前端通过轮询或事件流更新状态。服务同时识别超时的 pending/running 任务并允许恢复，防止页面永久卡在“生成中”。")

    heading(doc, 2, "2.6 数据库、知识与事件存储实现")
    add_table(doc, ["存储组件", "作用", "典型数据"], [
        ["MySQL", "可审计业务主库", "用户、画像及版本、课程、材料 chunk、知识点、路径/分支、资源、评估、会话与反馈事件。"],
        ["Redis", "任务与短期状态", "Celery broker/result、异步任务状态、阶段进度。"],
        ["Neo4j", "课程知识关系", "知识节点、先修边、相关边、章节结构及掌握状态映射。"],
        ["Milvus", "课程语义检索", "BGE-M3 1024 维向量及 course_id、material_id 等标量元数据。"],
        ["MinIO/本地卷", "文件和媒体", "课程原始材料、生成视频、资源附件和后端 storage。"],
        ["OpenMAIC data", "互动课堂结果", "课堂规格、场景、媒体、生成状态和可复用课堂目录。"],
    ], [1800, 3300, 4260])
    add_caption(doc, "表 2-5 数据、知识与事件存储组件")
    add_p(doc, "课程隔离并非只写在接口说明中：向量检索带 course_id 标量过滤；路径、掌握度、资源、统计和课堂查询组合 user_id 与 course_id；课堂资源还校验 knowledge_node_id 和所有者。反馈事件、资源学习事件和评估记录保留“何时、在哪个课程/节点、发生了什么”的过程证据，为后续路径与画像更新提供统一数据源。")

    heading(doc, 2, "2.7 LangGraph 多智能体编排实现")
    add_p(doc, f"系统共实现 {EVIDENCE['base_agents']} 个 BaseAgent 角色。SupervisorState 作为共享黑板，携带 user_id、course_id、task_type、profile、path、resource_blueprint、quiz、code_result、assessment、node_id、branch_id、run_id、agent_results 和 global_status 等字段。Supervisor 不直接完成所有教学任务，而是以 StateGraph 定义节点和条件边，使每个专业 Agent 在清晰输入输出契约下协作。")
    add_table(doc, ["编排阶段", "专业角色", "输出与路由"], [
        ["输入校验", "Supervisor", "校验用户、课程和 task_type，选择完整闭环或单项任务。"],
        ["认知准备", "Profile Builder、Knowledge Graph Agent", "形成画像、资源蓝图或课程图谱。"],
        ["学习决策", "Path Planner、Path Adjuster", "生成路径、节点任务、候选快照和调整理由。"],
        ["内容供给", "Doc/Quiz/Mindmap/Code/Video/Classroom Agents", "生成六类资源并持续发布任务事件。"],
        ["质量与效果", "Resource Quality、Node/Course Evaluator", "输出质量结论、三维分数、达标状态和薄弱点。"],
        ["反馈行动", "Reinforcement、Profile Update、Tutor", "未达标进入补强；达标更新画像、调整路径并提供辅导。"],
    ], [1700, 3300, 4360])
    add_caption(doc, "表 2-6 多智能体阶段、角色与路由")
    add_image_if_exists(doc, FIGURE_DIR / "04-multi-agent.png", 6.35, "图 2-3 LangGraph 多智能体协同架构")

    heading(doc, 2, "2.8 OpenMAIC、Remotion 与多模态能力集成")
    add_p(doc, "智径互动课堂通过 PersonalizedClassroomSpec 适配层接入 OpenMAIC。后端读取当前课程、知识节点、八维画像、路径任务、薄弱点、成功标准和已发布资源，构造课堂规格并启动 job；前端看到 initializing、generating_outlines、generating_scenes、generating_media、generating_tts、persisting 等真实步骤，以及进度百分比和场景数量。完成后的课堂保存为 openmaic_classroom 资源，并回写浏览、时长、评分和备注事件。")
    add_p(doc, "教学视频采用“视频 Agent 生成教学分镜 + Remotion 渲染 MP4”的双阶段实现。主前端仍为 Vue；React 19 仅服务于 Remotion 渲染。智能导师则通过兼容视觉模型识别图片附件中的题目、公式、图表和报错，并可调用图像生成接口制作解释配图。这三类能力都通过后端适配器进入统一课程上下文，避免形成互不关联的独立演示。")
    add_image_if_exists(doc, FIGURE_DIR / "08-openmaic-flow.png", 6.35, "图 2-4 智径互动课堂生成、持久化与反馈回写")

    heading(doc, 2, "2.9 生产部署架构")
    add_p(doc, "docker-compose.prod.yml 编排 Nginx、frontend、backend、openmaic、mysql、redis、neo4j、etcd、minio 和 milvus 共 10 个服务。Nginx 提供统一外部入口；后端依赖数据库、缓存、图数据库、向量库和课堂服务；Milvus 使用 etcd 和 MinIO。backend-storage、openmaic-data、mysql-data、redis-data、neo4j-data 和 milvus-data 等卷保证容器重启后数据仍然存在。")
    add_image_if_exists(doc, FIGURE_DIR / "09-deployment-topology.png", 6.35, "图 2-5 智径课堂生产部署拓扑")
    add_p(doc, "生产配置明确区分容器内部地址和浏览器公开地址：后端通过 http://openmaic:3000 访问课堂服务，浏览器使用 OPENMAIC_PUBLIC_BASE_URL；CORS、数据库密码、JWT 密钥、Neo4j、Milvus、DeepSeek、MinerU、资源质量模型、视觉模型和图像模型均通过 .env.prod 注入。该设计支持 IP 部署和域名部署，也避免把开发环境 localhost 或密钥写进源码。")

    heading(doc, 2, "2.10 技术选型与职责边界")
    add_table(doc, ["技术域", "选型", "在智径课堂中的职责", "不承担的职责"], [
        ["主前端", "Vue 3、Vite、TypeScript、Ant Design Vue", "学习工作流、状态展示、图谱与资源交互", "不直接访问模型和 OpenMAIC 内部接口"],
        ["视频渲染", "React 19、Remotion", "把规范化教学分镜渲染为 MP4", "不是系统主前端框架"],
        ["业务后端", "FastAPI、Pydantic、SQLAlchemy", "鉴权、领域规则、数据契约和外部能力适配", "不把所有任务塞进同步请求"],
        ["智能体", "LangGraph、OpenAI 兼容 SDK、DeepSeek", "共享状态、条件路由和专业 Agent 调用", "不替代业务持久化和权限校验"],
        ["知识底座", "MinerU、BGE-M3、Milvus、Neo4j", "解析、语义召回、原文追踪和先修约束", "不以向量相似度单独决定学习顺序"],
        ["交付运行", "Docker Compose、Nginx、MySQL、Redis、MinIO、etcd", "统一部署、持久化、健康检查和服务发现", "不保存明文生产密钥到仓库"],
    ], [1300, 2350, 3300, 2410])
    add_caption(doc, "表 2-7 技术选型及职责边界")
    heading(doc, 2, "2.11 系统实现小结")
    add_p(doc, "智径课堂的实现重点不是技术栈数量，而是边界和契约：Vue 负责学习工作流，FastAPI 负责领域规则与权限，LangGraph 负责跨 Agent 状态流转，专业引擎负责解析、检索、视频和课堂，数据库与事件表负责保存事实。模型能力可以替换，学习闭环的数据关系不随之失效。")
    add_bullets(doc, [
        "前端始终围绕学生下一步行动组织界面，并展示真实任务状态。",
        "后端以用户、课程、节点和任务为统一上下文，避免能力之间的数据断链。",
        "多智能体通过条件路由协作，评估结果能够决定补强、画像更新和路径调整。",
        "生产部署覆盖入口、应用、课堂、业务库、缓存、图数据库、向量库和对象存储。",
    ])


def chapter_3(doc: Document) -> None:
    heading(doc, 1, "第三章 核心技术")
    add_callout(doc, "核心技术主线", "智径课堂的技术链路不是“调用大模型并展示结果”，而是“建立学生状态和课程证据 → 由多智能体作出学习决策 → 生成可消费资源 → 用评估结果修正下一轮决策”。")

    heading(doc, 2, "3.1 八维对话画像与完成度门控")
    add_p(doc, "系统首先解决“尚不了解学生时能否生成个性化方案”的问题。画像提示词要求覆盖专业与年级、机器学习基础、数学基础、编程基础、学习目标、时间与节奏、认知风格与学习习惯、薄弱点与资源偏好八个维度。每轮只追问 1-2 个缺失维度，全部确认后输出 [PROFILE_COMPLETE]，再从完整对话抽取结构化 JSON。")
    add_p(doc, "画像完成不是一个前端勾选框，而是后端状态契约。StudentProfile 保存当前结构化画像和 resource_blueprint，StudentProfileVersion 保存历史版本；Dashboard 和 LearningView 根据 profile_complete 决定是否开放路径规划。学习过程中由评估、资源行为和反馈事件增量更新画像，避免每次重新访谈。")
    add_table(doc, ["画像维度", "典型问题", "直接影响的系统决策"], [
        ["专业与年级", "处于什么课程阶段、具备哪些先修", "案例领域、术语密度和路径起点"],
        ["机器学习基础", "学过哪些算法、有无项目经验", "压缩重复内容、选择理论或迁移任务"],
        ["数学基础", "线代、概率、微积分掌握情况", "公式推导深度与数学补强节点"],
        ["编程基础", "Python、NumPy、Pandas 等使用情况", "代码示例复杂度和实践任务门槛"],
        ["学习目标", "课程通过、求职、竞赛或项目", "目标覆盖、成功标准和任务类型"],
        ["时间与节奏", "每周投入和偏好快慢", "节点时长、路径长度和学习深度"],
        ["认知风格", "先理论后实践、视觉化或项目驱动", "资源顺序、解释方式和课堂策略"],
        ["薄弱点与偏好", "困难、易错点和偏好资源", "补强策略、资源蓝图和导师推荐"],
    ], [1600, 3300, 4460])
    add_caption(doc, "表 3-1 八维画像与下游决策映射")

    heading(doc, 2, "3.2 课程私有知识库与可追溯语义检索")
    add_p(doc, "系统把课程材料作为生成与辅导的主要事实边界。PDF 上传后先创建 course_material 记录并进入解析状态；MinerU 负责复杂版面结构化解析，外部解析不可用或返回为空时回退到 PyPDF 文本提取。解析结果经过章节树识别、章节标注、页码保留和语义分块，MySQL 保存原始 chunk，确保后续内容能够追溯到材料与页码。")
    add_p(doc, "chunk 按批次调用 BGE-M3 生成向量，默认维度为 1024，并写入 Milvus。每条向量携带 course_id、material_id、page_range、token_count 和 vector_id；检索时首先在 course_id 范围内执行近邻召回，召回不足时使用 MySQL 关键词检索补齐。该混合策略兼顾中文语义相似、公式术语精确匹配和课程隔离。")
    add_table(doc, ["流水线阶段", "关键处理", "形成的数据", "可验证结果"], [
        ["材料入库", "保存文件、课程归属和解析状态", "CourseMaterial", "材料列表可见上传/解析/完成/失败状态"],
        ["结构解析", "MinerU 主解析，PyPDF 回退", "Markdown/纯文本、章节线索", "复杂文档可解析，失败路径不阻塞全部流程"],
        ["语义分块", "章节标注、长度控制、页码保留", "CourseMaterialChunk", "检索结果可显示材料名和页码"],
        ["向量索引", "BGE-M3 embedding、Milvus 标量元数据", "1024 维课程向量", "按 course_id 检索，不跨课程召回"],
        ["知识抽取", "按章节并行抽取知识点、摘要和关系", "CourseKnowledgePoint、章节树", "知识库页面可查看结构化知识点"],
    ], [1500, 2800, 2460, 2600])
    add_caption(doc, "表 3-2 课程知识库构建与验证链路")

    heading(doc, 2, "3.3 知识图谱约束的 Agentic RAG")
    add_p(doc, "普通 RAG 主要回答“哪些文本与问题相似”，但课程学习还必须回答“学生是否具备先修基础、当前节点处于什么位置、哪些相关知识应同时补强”。智径课堂因此把 Milvus 语义召回、MySQL 原文、Neo4j 先修关系和学生掌握度组合为双重证据：文本证据约束事实，图结构证据约束学习顺序。")
    add_p(doc, "Agent 根据任务调用检索、图谱、生成和质量审查工具，而不是一次性把 Top-K 文本全部塞入提示词。资源 Agent 读取当前节点的课程证据，Path Planner 读取先修与掌握状态，Tutor 读取节点证据和已发布资源，Quality Evaluator 再用同一证据审查输出。由此，RAG 从单次问答增强扩展为贯穿规划、生成、辅导和审查的课程证据服务。")
    add_image_if_exists(doc, FIGURE_DIR / "05-rag-pipeline.png", 6.35, "图 3-1 课程证据与知识图谱双约束的 Agentic RAG")
    add_table(doc, ["常见风险", "仅依赖通用模型/相似度", "智径课堂的控制机制"], [
        ["教材外幻觉", "依赖模型参数记忆，来源不可见", "课程 chunk、材料名、页码和知识节点共同进入上下文"],
        ["先修顺序错误", "相似内容可能越过基础节点", "Neo4j 先修边、路径 depth 和 prerequisite 检查"],
        ["跨课程污染", "相似主题可能召回其他课程", "Milvus course_id 过滤与后端课程权限校验"],
        ["输出不可用", "题目 JSON、导图或代码可能损坏", "专业 Agent schema、解析校验和 format_validity 审查"],
        ["错误直接发布", "生成结果缺少独立复核", "五维质量评分、风险清单和 pass/revision/fail 判定"],
    ], [1750, 3350, 4260])
    add_caption(doc, "表 3-3 Agentic RAG 的风险控制点")

    heading(doc, 2, "3.4 LangGraph 状态机式多智能体协作")
    add_p(doc, "Supervisor 使用 LangGraph StateGraph 定义明确的节点和条件边。完整学习周期按 validate_input → build_profile → profile_resources → plan_path → generate_resources → evaluate_node 运行；评估通过后进入 update_profile → adjust_path → tutor_respond，未通过则进入 generate_reinforcement。课程评估任务则从 assess_course 进入画像更新与路径调整。单项任务也可以直接路由到图谱、路径、评估或导师。")
    add_p(doc, "这种编排方式的优势在于：每个阶段可以单独测试和重试，阶段输出写入共享状态，前端通过事件看到当前步骤，错误被记录为具体 Agent 结果。系统不会把“多智能体”简化为多个提示词并行调用，而是以条件路由体现真实协作关系：评估结果决定是否补强，画像更新影响路径，路径节点决定资源，资源与评估共同进入导师上下文。")
    add_image_if_exists(doc, FIGURE_DIR / "04-multi-agent.png", 6.35, "图 3-2 智径课堂多智能体状态编排")
    add_table(doc, ["共享状态类别", "代表字段", "协作作用"], [
        ["身份与任务", "user_id、course_id、task_type", "限定数据范围并选择工作流入口"],
        ["认知状态", "profile、resource_blueprint、mastery", "控制难度、节奏、资源形态和补强方向"],
        ["学习状态", "path、path_id、node_id、branch_id", "确定当前任务、先后顺序和分支位置"],
        ["作答证据", "quiz_answers、code_result、assessment", "判断达标、更新掌握度和生成反馈"],
        ["运行证据", "run_id、agent_results、global_status", "支撑进度展示、错误定位、恢复和审计"],
    ], [1700, 3300, 4360])
    add_caption(doc, "表 3-4 SupervisorState 共享状态及作用")

    heading(doc, 2, "3.5 六类个性化资源与五维独立质量审查")
    add_p(doc, "系统由 Doc、Quiz、Mindmap、Code、Video 五类资源 Agent 生成讲解文档、练习题、思维导图、代码案例和教学视频；PersonalizedClassroomAgent 生成第六类资源“智径互动课堂”。资源类型并非只改变文件格式：每个 Agent 都有独立结构契约、教学目标和消费方式。Resource Service 根据路径节点的 resource_plan_json、画像 resource_blueprint、课程证据和节点成功标准选择资源组合。")
    add_p(doc, "生成完成后，ResourceQualityEvaluatorAgent 通过与生成端解耦的模型执行五维审查：factual_grounding、knowledge_alignment、personalization、format_validity 和 learning_value。综合分不低于 75 判定 pass，60-74 判定 needs_revision，低于 60 判定 fail；只有 pass 且分数不低于 75 才可标记 case_ready。外部评估模型未配置或失败时返回 local-fallback 并记录风险，避免降级结果被包装成高质量资源。")
    add_table(doc, ["资源类型", "专用生成契约", "个性化落点", "质量检查重点"], [
        ["讲解文档", "Markdown、公式、示例、要点与小结", "解释深度、案例领域、理论/实践顺序", "事实依据、知识对齐、学习价值"],
        ["练习题", "可解析题目 JSON、答案与解析", "题型、难度、薄弱维度和成功标准", "答案一致、格式有效、难度匹配"],
        ["思维导图", "Markmap 层级大纲", "知识结构、关联节点和视觉偏好", "层级完整、关系清晰、无孤立概念"],
        ["代码案例", "可运行代码、依赖、解释与任务", "编程基础、项目目标和调参困难", "可执行、输出合理、知识点对应"],
        ["教学视频", "教学目标、镜头、教师讲解、板书、检查题", "节奏、重点、时长和视觉表达", "分镜完整、时长安全、渲染可用"],
        ["互动课堂", "课堂规格、多场景、讨论、白板与测验", "画像、路径节点、薄弱点和资源包", "规格映射、场景进度、事件回写"],
    ], [1400, 2850, 2700, 2410])
    add_caption(doc, "表 3-5 六类资源的生成与质量契约")
    add_image_if_exists(doc, FIGURE_DIR / "06-quality-loop.png", 6.35, "图 3-3 资源生成、独立审查与发布决策")

    heading(doc, 2, "3.6 可执行、可解释的动态学习路径")
    add_p(doc, "路径规划不是输出一串知识点名称。PathPlannerAgent 读取八维画像、资源蓝图、课程图谱、知识点摸底、BKT 掌握度、历史评估和目标约束，为每个 learning_path_node 生成 depth、priority_score、personalization_strategy、success_criteria、remediation_strategy、resource_plan_json 和 task_profile_json。节点因此是一份可执行学习合同：学什么、为什么现在学、用什么资源、做到什么程度、失败后如何补强。")
    add_p(doc, "路径状态包括 locked、active、evaluating、passed、branching、branch_passed 和 completed。未达标时创建 LearningPathBranch 并生成补强资源；补强通过后回到主路径。PathAdjuster 保存候选路径快照与调整日志，前端可以展示个性化原因和后续动作，后台可以追踪“为什么调序、为什么增补、调整依据是什么”。")
    add_image_if_exists(doc, FIGURE_DIR / "07-path-state.png", 6.35, "图 3-4 主路径、评估与补强分支状态机")
    add_table(doc, ["路径决策输入", "作用", "可解释输出"], [
        ["画像与资源蓝图", "控制节奏、深度、表达和资源类型", "personalization_strategy、resource_plan_json"],
        ["图谱与章节", "约束先修顺序并保留课程结构", "order、depth、先修原因"],
        ["摸底与 BKT", "识别已掌握、待学习和高风险节点", "priority_score、跳过/复习/深入策略"],
        ["目标与时间", "决定路径覆盖范围和节点时长", "goal contract、duration、success_criteria"],
        ["评估与反馈", "发现无效策略和薄弱维度", "remediation_strategy、branch、adjustment log"],
    ], [1800, 3500, 4060])
    add_caption(doc, "表 3-6 路径输入、决策作用与解释字段")

    heading(doc, 2, "3.7 OpenMAIC 智径互动课堂")
    add_p(doc, "课堂能力通过后端适配而不是前端直接拼接外链。PersonalizedClassroomSpec 汇总课程、知识节点、画像摘要、当前路径深度、任务目标、补强策略、成功标准、薄弱点和已发布资源，OpenmaicClient 再映射为 OpenMAIC 请求。这样，同一知识点对不同学生可产生不同课堂节奏、讲解重点、讨论问题和检查任务。")
    add_p(doc, "课堂任务返回 run_id、progress_percent、progress_step、progress_message、scenes_generated 和 total_scenes。完成后课堂以 openmaic_classroom 类型写入 ResourceItem；学习页、复习入口和资源中心可以复用。浏览、进度、时长、评分和备注写入 ResourceLearningEvent 与 FeedbackEvent，使课堂参与真正进入掌握度分析和下一轮学习决策。")
    add_image_if_exists(doc, FIGURE_DIR / "08-openmaic-flow.png", 6.35, "图 3-5 智径互动课堂数据流与进度契约")

    heading(doc, 2, "3.8 看图识题、生成配图与苏格拉底式智能辅导")
    add_p(doc, "TutorAgent 的上下文不仅包含聊天历史，还包含当前 course_id、node_id、学习路径、评估结果、薄弱点、资源偏好、课程检索证据和已发布资源。tutor_guidance 先识别概念理解、公式推导、代码错误、错题复盘或资源选择等问题类型，再构造“询问依据 → 渐进提示 → 必要解释 → 迁移练习”的苏格拉底式辅导包。")
    add_p(doc, "学生最多可上传 4 个附件。对于图片，视觉模型提取题目、公式、图表、报错或学习材料摘要，并明确不确定内容；文本、PDF、代码等附件则通过统一附件契约进入提示上下文。导师还提供图像生成接口，可根据讲解需要生成 512-2048 像素的示意配图。资源推荐会携带 modality 和 quality_score，优先使用当前节点的高质量资源。")
    add_table(doc, ["辅导场景", "输入证据", "导师行动", "闭环结果"], [
        ["概念混淆", "问题文本、节点、概念维度低分", "追问概念边界，给反例和检查题", "推荐文档/导图并记录复盘"],
        ["公式截图", "图像识别摘要、课程材料、当前节点", "识别符号和前提，分步提示推导", "生成迁移题或讲解配图"],
        ["代码报错", "代码附件、错误输出、应用维度", "定位最小错误，解释原因并要求再运行", "代码结果进入 application 评估"],
        ["错题补强", "答案、三维分数、薄弱点", "提示梯、同类题和资源切换", "触发补强分支或路径调整"],
        ["学习停滞", "资源行为、偏好、质量分", "切换视频/导图/课堂/文档模态", "反馈事件更新资源偏好"],
    ], [1500, 2850, 3000, 2010])
    add_caption(doc, "表 3-7 多模态智能辅导场景")

    heading(doc, 2, "3.9 三维学习评估、BKT 掌握度与补强闭环")
    add_p(doc, "节点评估以学生作答和代码结果为第一判据，画像只用于解释与建议，不参与人为加权。系统分别计算 concept_understanding、detail_recall 和 application；总分不低于 70 且三个维度均不低于 60 才通过。代码能运行且输出正确会对 application 维度加分，语法或逻辑错误会扣分；缺少某类题型时用其他有效维度均值补齐，避免无题目维度被凭空扣分。")
    add_p(doc, "每次评估同步更新 StudentKnowledgeMastery。BKT 初始已知概率为 0.3，学习转移概率为 0.2，失误概率为 0.1，猜测概率为 0.2；系统根据本次是否达标更新 p_known，并与三维分数、状态和薄弱点共同保存。未通过时生成补强分支和同类练习，通过时解锁后续节点；课程评估再汇总整体掌握、知识完整度和实践能力。")
    add_table(doc, ["评估层次", "输入", "输出", "驱动动作"], [
        ["资源/练习", "答案、代码运行、学习事件", "正确性、应用证据、资源反馈", "补充提示、切换资源或继续练习"],
        ["知识节点", "题目分类、三维分数、成功标准", "passed、weak_points、recommendation", "解锁下一节点或创建补强分支"],
        ["掌握度", "历史 p_known 与本次结果", "更新后的 BKT、三维掌握分量", "图谱着色、路径优先级与诊断"],
        ["课程综合", "节点历史、掌握度与反馈事件", "整体掌握、完整度、实践能力、优势与薄弱", "画像版本更新和后续课程建议"],
    ], [1600, 2800, 2900, 2060])
    add_caption(doc, "表 3-8 多层评估结果与闭环动作")

    heading(doc, 2, "3.10 数据隔离、失败降级与可部署性")
    add_p(doc, "智径课堂把安全与可靠性放在每一层处理。JWT access/refresh token 识别用户；课程知识、向量、路径、资源、课堂、评估和统计均校验 course_id；用户私有对象继续校验 user_id；课堂 run_id 解析后仍需核验所有者。生产密钥全部通过环境变量注入，不进入源码和镜像。")
    add_p(doc, "对外部能力失败，系统采用“可见降级”而非静默伪成功：MinerU 不可用时回退 PyPDF；资源质量模型失败时返回 local-fallback 和风险说明；视觉模型未配置时保留附件但不伪造识别摘要；课堂和资源任务保留失败状态与重试入口；持久化资源避免每次刷新重复生成。十服务 Docker Compose 与健康检查则保证各存储和生成引擎可独立运行和替换。")
    add_table(doc, ["控制点", "实现机制", "降低的风险"], [
        ["身份与所有权", "JWT、user_id、course_id、资源/课堂所有者校验", "越权访问和跨用户资源泄露"],
        ["课程知识边界", "Milvus course_id 过滤、MySQL/Neo4j 课程条件", "跨课程知识污染和错误引用"],
        ["外部能力降级", "PyPDF 回退、local-fallback、失败状态和重试", "依赖异常被误判为成功"],
        ["任务恢复", "ResourceTask、run_id、SSE/轮询和 stale 状态处理", "长流程中断后永久卡住"],
        ["配置安全", ".env.prod、容器内部/公开 URL 分离", "密钥泄露和部署地址错配"],
        ["数据持久化", "数据库、文件卷、OpenMAIC data 和事件记录", "刷新丢失、结果不可复用和证据断链"],
    ], [1700, 4100, 3560])
    add_caption(doc, "表 3-9 安全、降级与恢复机制")

    heading(doc, 2, "3.11 核心技术闭环小结")
    add_p(doc, "上述技术并非彼此独立。智径课堂以统一的数据对象把它们组织成一条可核验链路：画像定义学生状态，知识库与图谱定义课程边界，LangGraph 依据共享状态组织决策，路径节点定义学习任务，六类资源和课堂承载学习过程，三维评估与 BKT 形成结果证据，反馈事件再更新画像和路径。")
    add_table(doc, ["闭环环节", "关键输入", "系统决策", "形成的证据", "流向下一环节"], [
        ["理解学生", "八维对话、历史画像", "判断画像是否完整并生成资源蓝图", "StudentProfile、ProfileVersion", "进入摸底与路径规划"],
        ["理解课程", "课程材料、章节、知识点", "解析、检索并建立先修关系", "chunk、页码、向量、图谱", "约束路径、资源和辅导"],
        ["规划学习", "画像、图谱、自评、BKT、目标", "确定节点顺序、深度、资源和达标标准", "PathNode、task profile、candidate snapshot", "进入节点学习"],
        ["执行学习", "节点合同、课程证据、资源蓝图", "生成资源、课堂并提供导师辅导", "ResourceItem、课堂 run、学习事件", "进入节点评估"],
        ["评价与调整", "答案、代码、课堂与资源行为", "三维评分、更新 BKT、补强或调路", "Assessment、Mastery、FeedbackEvent", "更新画像并开始下一轮"],
    ], [1300, 1900, 2450, 2050, 1660])
    add_caption(doc, "表 3-10 智径课堂核心技术的数据闭环")


def chapter_4(doc: Document) -> None:
    heading(doc, 1, "第四章 技术与功能创新")
    add_p(doc, "智径课堂的创新不以“接入了多少模型”衡量，而以学习决策是否连续、生成内容是否有证据、系统动作是否可解释、学习结果是否能改变下一步为判断标准。项目把大模型从一次性内容生成器转变为受课程事实、图谱关系、学生状态和评估结果共同约束的协作角色。")

    heading(doc, 2, "4.1 项目定位与差异化优势")
    add_callout(doc, "一句话定位", "智径课堂不是资源展示平台，也不是通用大模型问答工具，而是围绕课程证据、学生状态和学习结果持续决策的个性化学习闭环系统。")
    add_table(doc, ["比较维度", "传统在线学习平台", "通用大模型学习助手", "智径课堂"], [
        ["学生理解", "依赖注册信息或少量偏好标签", "主要依赖当前对话上下文", "八维对话画像、完成度门控、画像版本和学习后更新"],
        ["课程依据", "固定目录和预制资源", "依赖模型参数或临时上传文件", "课程私有知识库、原文页码、Milvus 检索与 Neo4j 先修关系"],
        ["学习路径", "全体学生使用同一章节顺序", "给出自然语言建议，难以执行", "节点级任务合同、摸底/BKT、主路径、补强分支和调整日志"],
        ["资源生成", "统一资源或人工预制", "单次生成文本、题目或代码", "六类专业 Agent 资源、节点绑定、质量审查、持久化与复用"],
        ["课堂与辅导", "视频播放、讨论区或人工答疑", "直接问答，课程状态有限", "互动课堂、看图识题、生成配图、苏格拉底提示梯和高质量资源推荐"],
        ["学习评价", "测验后显示分数", "给出主观反馈，难以回流系统", "三维评估、BKT 掌握度、反馈事件、补强与路径自动调整"],
        ["工程交付", "平台能力成熟但个性化改造成本高", "原型开发快但状态与审计薄弱", "前后端、智能体、存储、课堂、视频和十服务部署一体化交付"],
    ], [1400, 2450, 2450, 3060])
    add_caption(doc, "表 4-1 智径课堂与常见学习产品形态对比")

    heading(doc, 2, "4.2 从“功能拼接”到“学习闭环决策”")
    add_p(doc, "许多 AI 教育应用拥有画像、推荐、生成和问答功能，但各模块之间缺少状态传递。智径课堂使用统一的课程、节点、画像、路径、资源、评估和事件对象连接全过程：画像影响摸底与路径，路径生成节点资源计划，资源和课堂产生学习行为，评估更新掌握度，掌握度与反馈再调整路径和画像。每一次用户操作都能落到下一步决策，而不是停留在孤立页面。")
    add_p(doc, "这一创新的直接价值是减少“个性化失真”。系统只有在画像完成后才允许生成路径；只有完成知识点摸底并具备图谱时才规划顺序；只有评估达标才解锁后续节点；未达标会进入补强分支。个性化因此由界面文案转化为可执行门控和状态迁移。")

    heading(doc, 2, "4.3 课程证据与知识关系双约束")
    add_p(doc, "智径课堂把“内容是否来自课程”和“学习顺序是否符合知识依赖”分开处理。Milvus + MySQL 提供课程 chunk、材料名和页码证据，Neo4j 提供先修和相关关系；资源、路径、导师和质量审查共享这两类证据。与仅做 Top-K 文本拼接相比，系统既降低教材外幻觉，又避免因语义相似而推荐尚未具备基础的高级知识。")
    add_p(doc, "该机制还支持课程级数据隔离。语义检索显式使用 course_id 过滤，图谱、材料、知识点和路径均按课程归属访问；用户私有资源与课堂继续校验 user_id。技术创新同时服务于内容可信和数据安全。")

    heading(doc, 2, "4.4 异构多智能体与独立质量闭环")
    add_p(doc, "项目中的 Agent 不是同一提示词的多个副本。Path Planner 负责可执行路径，Resource Agents 负责不同资源 schema，Evaluator 负责学习效果，Quality Evaluator 负责资源事实与格式审查，Reinforcement 负责补强，Tutor 负责辅导，Classroom Agent 负责互动课堂规格。LangGraph 条件边根据评估状态决定下一步，体现真实的职责分工和协作。")
    add_p(doc, "生成端与审查端解耦是关键实践。五维质量结果包含综合分、结论、幻觉风险、缺失点、修订建议和 case_ready；外部模型失败时明确标记 local-fallback。系统不把“有内容”当成“内容可靠”，也不把模型不可用时的降级结果伪装为通过。")
    add_image_if_exists(doc, FIGURE_DIR / "06-quality-loop.png", 6.35, "图 4-1 异构资源 Agent 与独立质量审查闭环")

    heading(doc, 2, "4.5 从推荐列表到可执行学习路径")
    add_p(doc, "传统推荐通常输出“建议学习哪些知识点”，而智径课堂的每个路径节点都包含任务标题、个性化原因、优先级、学习深度、预计时长、资源计划、成功标准和补救策略。学生看到的不只是顺序，还能理解“为什么现在学、完成什么算达标、如果没通过系统会怎么处理”。")
    add_p(doc, "路径调整不是覆盖原结果。系统保存候选快照和调整日志，补强以独立分支存在，分支通过后再回到主路径；学习目标达到阈值时还允许继续完成 100% 或按当前达标结束。该设计兼顾个性化、可解释性和学习者自主权。")

    heading(doc, 2, "4.6 从生成内容到可消费、可复用的学习资源")
    add_p(doc, "六类资源均有明确消费界面：Markdown 文档用于系统讲解，Markmap 用于知识结构，题目 JSON 用于作答与评估，代码案例用于实践，Remotion 视频用于教师式讲解，OpenMAIC 课堂用于多场景互动。资源生成后绑定用户、课程和知识节点，保存版本、来源模型、文件/内容、状态和质量 metadata，可在节点学习、资源中心、复习和导师推荐中重复使用。")
    add_p(doc, "Remotion 视频采用“分镜先行”而非文本转幻灯片：每个镜头具有教师讲解、板书/图示、持续时间和教学目的，并包含检查题与总结。互动课堂则将画像、路径和已发布资源转化为课堂规格。这两类实现说明多模态资源不是装饰，而是与学习任务和评估相连的教学媒介。")

    heading(doc, 2, "4.7 OpenMAIC 课堂的个性化适配与事件回写")
    add_p(doc, "项目没有简单嵌入 OpenMAIC 页面，而是增加 PersonalizedClassroomSpec、后端生成代理、进度归一化、课堂资源持久化、用户权限和事件回写。课堂主题、节奏、薄弱点、资源包和成功标准由智径课堂决定；OpenMAIC 专注于生成和呈现多场景互动课堂。该边界既复用成熟引擎，又保留本项目的个性化决策权。")
    add_p(doc, "课堂完成后不成为外部孤岛。viewed、progress、duration、rating 和 note 等事件进入 ResourceLearningEvent 与 FeedbackEvent，后续统计、画像更新和路径调整能够使用课堂参与证据。这是“接入第三方能力”和“形成系统闭环”的本质区别。")

    heading(doc, 2, "4.8 多模态苏格拉底导师")
    add_p(doc, "导师创新体现在“理解当前学习状态”和“引导而非代答”。它自动携带课程、节点、路径、评估、薄弱点和资源上下文，先要求学生解释判断依据，再提供分层提示、必要解释和迁移练习。对于公式、题目、图表或报错截图，视觉模型生成可引用摘要；需要空间或过程解释时，导师可生成配图。")
    add_p(doc, "与纯文本聊天相比，导师能把辅导结果落回系统：推荐已发布且质量可见的资源，记录会话，触发错题补强，并把代码结果计入应用能力。学生无需反复描述“我正在学什么、哪里没通过”，降低了求助成本。")

    heading(doc, 2, "4.9 可见、可控、可恢复的用户体验")
    add_p(doc, "智径课堂把 AI 的不确定性显式呈现给用户。画像页显示维度采集进度；路径页显示前置条件、推荐动作和个性化原因；资源页显示生成状态和质量信息；互动课堂显示真实步骤、百分比和场景数；评估页显示三维分数、薄弱点和路径调整结果；失败任务提供重试入口。")
    add_p(doc, "同时，系统减少不必要跳转。NodeStudyView 把概念、课堂、实践、评估和补强组织在同一页面，Tutor 可选择当前路径节点作为上下文，评估历史把节点、分支、课程和资源行为整合为时间线。设计重点不是展示更多 AI 功能，而是让学生始终知道当前状态和下一步动作。")

    heading(doc, 2, "4.10 工程化与可验证优势")
    add_p(doc, "项目已形成完整工程交付链：Vue 主前端、FastAPI 后端、LangGraph 智能体、OpenMAIC 课堂、Remotion 视频、MySQL/Redis/Neo4j/Milvus/MinIO/etcd 数据基础，以及 Nginx + Docker Compose 生产部署。文档中出现的角色、字段、状态、端点、服务和测试均可在源码或配置中定位。")
    add_table(doc, ["评分关注点", "智径课堂优势", "可验证证据", "演示位置"], [
        ["应用价值", "解决资源统一、路径静态、反馈断裂和辅导缺少上下文", "八维画像、动态路径、补强分支、导师上下文", "第五章步骤 2、6、9、10"],
        ["前沿 AI 融合", "RAG、知识图谱、LangGraph、多模态模型、OpenMAIC 与 Remotion协同", "架构图、状态图、课堂进度和六类资源", "第二、三章与步骤 4-8"],
        ["创新价值", "课程证据 + 学生状态 + 学习结果持续决策", "门控、事件回写、BKT、候选快照与调整日志", "第四章与步骤 6、9、11"],
        ["功能完整", "画像、知识、图谱、路径、资源、课堂、辅导、评估和统计闭环", "18 个路由域、真实页面和数据库对象", "第五章完整流程"],
        ["可信与可用", "五维质量审查、降级标记、权限隔离和十服务部署", "quality metadata、fallback、course/user 过滤、Compose", "步骤 7、第六章、附录 A"],
    ], [1450, 3000, 3000, 1910])
    add_caption(doc, "表 4-2 项目优势、证据与答辩展示映射")
    heading(doc, 2, "4.11 创新价值小结")
    add_callout(doc, "创新判断", "智径课堂的优势来自一组相互增强的机制，而不是单点功能：课程证据降低幻觉，图谱约束保证顺序，多智能体明确职责，质量审查控制发布，三维评估与 BKT 形成反馈，事件回写再改变画像和路径。")
    add_p(doc, "因此，评审可以从三个层面验证创新：在界面上观察个性化原因、真实进度、质量结果和路径变化；在接口与数据库中检查状态、事件和版本；在源码与部署配置中定位 Agent、数据契约和运行组件。创新叙事与工程证据保持一致。")


def chapter_5(doc: Document) -> None:
    heading(doc, 1, "第五章 全流程案例演示")
    add_p(doc, "本章以一名匿名化的“计算机专业大三学生”完成机器学习课程为案例。该学生具备 Python、NumPy、Pandas 和房价预测项目经验，线性代数与概率基础较好，微积分薄弱；每周可投入约 10 小时，偏好先理论后实践、视频与文档，主要困难是代码调参与公式迁移。案例不包含真实姓名、账号、联系方式或模型密钥。")
    add_callout(doc, "截图使用说明", "下列灰色虚线框均为系统截图预留位，未嵌入现有界面图片。后续请按框内“建议截图、操作状态、取证重点”替换为实际运行画面；建议统一使用 16:9 或接近 16:9 的清晰截图，并保留关键状态、课程名和操作结果。")

    heading(doc, 2, "5.1 案例目标与演示路线")
    add_p(doc, "案例目标不是展示若干互不关联的功能，而是证明系统能够完成一轮真实学习决策：理解学生 → 建立课程边界 → 生成学习路径 → 提供资源和课堂 → 评价学习结果 → 对未达标部分补强 → 更新画像与后续路径。")
    add_table(doc, ["步骤", "用户动作", "系统核心处理", "本步骤证明的优势"], [
        ["1", "登录并进入课程", "读取画像、知识库、路径、目标和最近反馈", "系统能判断当前状态并给出下一步"],
        ["2", "完成八维画像", "多轮追问、结构化抽取、完成度门控", "个性化依据可解释、可持久化"],
        ["3", "上传课程材料", "解析、分块、向量化和知识点抽取", "生成内容有课程事实边界"],
        ["4", "构建知识图谱", "生成先修/相关关系并叠加掌握度", "学习顺序受知识结构约束"],
        ["5", "知识点摸底并规划路径", "画像 + 图谱 + 自评 + 目标联合决策", "路径节点可执行、可解释"],
        ["6-7", "学习资源与互动课堂", "六类资源生成、质量审查、课堂进度与复用", "多模态内容进入同一学习节点"],
        ["8-9", "提交评估并完成补强", "三维评分、BKT、分支和路径调整", "学习结果真正改变下一步"],
        ["10-11", "使用导师并查看更新", "看图识题、提示梯、反馈回写与画像版本", "辅导、画像和路径形成持续循环"],
    ], [700, 2200, 3700, 2760])
    add_caption(doc, "表 5-1 全流程案例演示路线")

    heading(doc, 2, "5.2 步骤一：登录、进入课程与识别下一步")
    add_p(doc, "学生登录后进入学习中心。Dashboard Service 一次读取当前课程、画像完成状态、材料和图谱状态、学习路径、节点完成率、今日目标、最近反馈和推荐动作。首次使用时，页面按“采集画像 → 上传教材 → 构建图谱 → 开始学习”显示四步引导；已有学习记录时，则显示继续当前节点、复习薄弱点或调整路径。")
    add_numbers(doc, [
        "使用参赛演示账号登录系统，确认进入智径课堂学习中心。",
        "选择“机器学习”课程，观察四步引导、学习进度和下一步推荐动作。",
        "说明推荐动作来自真实状态字段，而不是固定欢迎文案。",
    ])
    add_screenshot_placeholder(doc, "图 5-1 智径课堂学习中心与下一步推荐", "DashboardView 学习中心首页", "已登录并选择机器学习课程；四步引导或继续学习动作可见", "课程名称、画像/材料/图谱/路径状态、推荐动作和学习概览")

    heading(doc, 2, "5.3 步骤二：完成八维对话式学生画像")
    add_p(doc, "学生进入画像对话。系统先了解专业年级和机器学习经历，再追问数学、编程、目标、时间节奏、认知风格、薄弱点和资源偏好。案例学生的“微积分薄弱、希望求职、每周 10 小时、先理论后实践、偏好视频和文档、调参困难”会被抽取为结构化字段，并进一步生成资源蓝图。")
    add_table(doc, ["学生表达", "结构化字段", "后续策略"], [
        ["“计算机大三，做过房价预测”", "major、grade、knowledge_base", "从项目经验出发，减少基础工具重复讲解"],
        ["“线代和概率还可以，微积分没系统学”", "knowledge_base、weak_points", "在优化类节点前安排梯度和微积分补强"],
        ["“目标是 AI/CV 求职，每周 10 小时”", "learning_goal、learning_pace", "采用稳步路径，突出模型迁移和代码任务"],
        ["“先学理论再实践，喜欢视频和文档”", "cognitive_style、resource_preference", "文档/视频优先，代码和测验用于巩固"],
    ], [3000, 2300, 4060])
    add_caption(doc, "表 5-2 画像对话到系统策略的映射")
    add_numbers(doc, [
        "与 AI 导师完成八个维度的对话，观察右侧维度采集进度。",
        "当系统显示“学习画像采集完成”后，进入画像卡片确认字段与资源偏好。",
        "返回学习路径页，验证画像门控已经解除。",
    ])
    add_screenshot_placeholder(doc, "图 5-2 八维画像采集完成与画像卡片", "ProfileChatView 对话页或 ProfileCardView 画像卡片", "八个维度已完成，页面出现画像完成卡片或结构化画像", "维度进度、学习目标、薄弱点、认知风格、资源偏好和完成状态")

    heading(doc, 2, "5.4 步骤三：上传教材并建立课程知识库")
    add_p(doc, f"学生创建或选择“机器学习”课程并上传课程 PDF。材料经历 uploaded → parsing → completed 状态；MinerU 解析版面，章节和页码信息进入语义分块，BGE-M3 向量写入 Milvus，MySQL 保存原始 chunk。演示快照中形成 {EVIDENCE['material_chunks']} 个材料切片和 {EVIDENCE['knowledge_points']} 个课程知识点。")
    add_numbers(doc, [
        "在课程知识库页面上传机器学习 PDF，观察材料状态变化。",
        "等待解析完成后点击“提取知识点”，查看按章节组织的知识点树。",
        "搜索一个课程概念并打开知识点详情，验证摘要、关键概念、前置知识和材料来源。",
    ])
    add_table(doc, ["结果对象", "案例数量", "界面验证点"], [
        ["课程材料", "1 份", "文件名、类型、大小、解析状态和上传时间"],
        ["材料切片", str(EVIDENCE['material_chunks']), "搜索结果包含文本、材料名、页码和相关度"],
        ["课程知识点", str(EVIDENCE['knowledge_points']), "章节树、摘要、关键概念和前置知识"],
        ["知识库状态", "ready", "材料可检索，知识点可用于图谱和路径"],
    ], [2200, 1400, 5760])
    add_caption(doc, "表 5-3 课程知识库案例结果")
    add_screenshot_placeholder(doc, "图 5-3 教材解析完成后的课程知识库", "KnowledgeView 教材列表、知识点树与详情区域", "材料状态为已完成，知识点已提取并选中一个知识点", "材料状态、章节树、知识点摘要、关键概念、前置知识和来源信息")

    heading(doc, 2, "5.5 步骤四：构建知识图谱并检查先修关系")
    add_p(doc, "学生点击“构建图谱”，系统将课程知识点写入 Neo4j 并建立先修、后继和相关关系。图谱页面支持类别/章节视图、结构/掌握度模式、筛选、搜索、缩放和全屏；点击节点可查看摘要、材料页码、前置知识、后继知识和相关知识。")
    add_p(doc, "案例学生微积分薄弱但线性代数较好。Path Planner 读取图谱后，会在凸优化等高级节点前保留梯度与必要数学基础；已经掌握的基础节点可降为复习或降低优先级。图谱因此既是可视化页面，也是路径规划的结构约束。")
    add_numbers(doc, [
        "点击“构建知识图谱”，等待节点数、关系数和前置关系数返回。",
        "切换结构与掌握度模式，搜索并选中一个知识节点。",
        "在详情侧栏展示前置、后继和相关知识，说明这些关系如何约束路径。",
    ])
    add_screenshot_placeholder(doc, "图 5-4 课程知识图谱与节点先修关系", "KnowledgeGraphView 图谱全景和节点详情侧栏", "图谱构建完成并选中一个具有前置关系的知识点", "节点/边数量、结构或掌握度模式、前置/后继/相关知识和材料来源")

    heading(doc, 2, "5.6 步骤五：知识点摸底与个性化路径生成")
    add_p(doc, "进入学习路径页后，系统先检查画像与图谱是否完成，再弹出知识点摸底。学生为每个课程知识点标记熟悉程度，这些自评写入掌握度档案；Path Planner 将八维画像、知识图谱、自评/BKT、学习目标和历史反馈结合，生成主路径。")
    add_p(doc, f"演示快照包含 {EVIDENCE['learning_paths']} 条路径、{EVIDENCE['path_nodes']} 个路径节点和 {EVIDENCE['path_adjustments']} 条调整记录。每个节点包含个性化原因、预计时长、学习深度、资源计划、成功标准和补救策略；页面同时展示当前节点、前后知识关系、AI 诊断、推荐动作和阶段目标。")
    add_numbers(doc, [
        "点击“生成学习路径”，在摸底弹窗中标记知识点熟悉程度。",
        "保存摸底并等待路径生成，查看当前节点、前序/后序节点和个性化原因。",
        "展开推荐动作和阶段目标，说明路径并非固定章节目录。",
    ])
    add_screenshot_placeholder(doc, "图 5-5 知识点摸底与个性化学习路径", "LearningView 摸底弹窗及生成后的路径页面", "路径已生成，当前节点、推荐动作和个性化原因可见", "摸底等级、路径节点顺序、当前状态、预计时长、个性化原因和阶段目标")

    heading(doc, 2, "5.7 步骤六：进入节点并使用六类个性化资源")
    add_p(doc, f"学生进入当前知识节点。NodeStudyView 将学习过程组织为概念学习、智径互动课堂、实践练习和学习评估四个阶段，并根据 resource_plan_json 显示推荐资源。演示快照共有 {EVIDENCE['resource_items']} 条 ResourceItem，覆盖讲解文档、练习题、思维导图、代码案例、教学视频和互动课堂六类。")
    add_p(doc, "资源生成时注入当前知识点、课程 chunk、画像摘要、路径任务、成功标准和薄弱点；完成后执行五维独立质量审查。资源记录包含用户、课程、知识节点、难度、内容/文件地址、来源模型、版本、状态和质量 metadata，可在节点学习、资源中心和导师推荐中复用。")
    add_table(doc, ["资源", "案例个性化依据", "演示时重点证明"], [
        ["讲解文档", "已有房价预测经验、理论优先", "引用课程概念，并用熟悉项目解释"],
        ["思维导图", "需要建立知识结构", "展示概念层级、先修和关联关系"],
        ["练习题", "应用能力待提升", "题型覆盖概念、细节和应用，答案可提交"],
        ["代码案例", "Python 基础较好但调参困难", "代码可运行，参数与输出有解释"],
        ["教学视频", "偏好教师讲解和视觉材料", "Remotion 分镜、板书、检查题和 MP4 播放"],
        ["互动课堂", "需要讨论、测验和即时检查", "画像/路径/资源包进入课堂规格"],
    ], [1500, 3900, 3960])
    add_caption(doc, "表 5-4 六类资源的案例差异")
    add_numbers(doc, [
        "进入当前知识节点，依次切换文档、导图、练习、代码和视频资源。",
        "展示资源的个性化理由、生成状态和质量信息。",
        "说明同一资源可从节点页、资源中心和复习入口再次打开。",
    ])
    add_screenshot_placeholder(doc, "图 5-6 节点学习页中的六类个性化资源", "NodeStudyView 概念阶段与资源标签区域", "当前节点资源生成完成，至少展示三类资源及质量信息", "节点任务、推荐资源、文档/导图/题目/代码/视频标签、质量分和资源来源")

    heading(doc, 2, "5.8 步骤七：生成并体验智径互动课堂")
    add_p(doc, "学生进入“智径互动课堂”阶段。后端先查询同一用户、课程和知识节点是否已有 openmaic_classroom 资源，存在则直接复用；否则根据画像、路径深度、成功标准、薄弱点和已发布资源构造课堂规格并启动 OpenMAIC job。")
    add_p(doc, "前端依次显示初始化、规划课堂场景、生成互动场景、生成媒体素材、生成语音讲解和保存课堂等步骤，同时展示百分比、消息和已生成场景数。课堂完成后以内嵌页面打开，并把浏览、进度、时长、评分和备注写回学习事件。")
    add_numbers(doc, [
        "点击进入智径互动课堂，截取生成中的真实进度状态。",
        "生成完成后打开课堂，展示讲解、白板/媒体、讨论或测验场景。",
        "重新进入同一节点，说明课堂资源被持久化并直接复用。",
    ])
    add_screenshot_placeholder(doc, "图 5-7 智径互动课堂生成进度与课堂场景", "NodeStudyView 课堂进度面板或完成后的 OpenMAIC 课堂", "生成中显示步骤和场景数，或课堂完成并可交互", "progress_step、progress_percent、scenes_generated、课堂主题和互动场景")

    heading(doc, 2, "5.9 步骤八：提交三维学习评估")
    add_p(doc, "完成概念、课堂和实践后，学生进入学习评估。Evaluator 根据题目分类、作答正确性和代码结果计算概念理解、细节回忆和实践应用三个维度；只有总分不低于 70 且各维度均不低于 60 才通过。页面展示总分、三维结果、逐题作答、薄弱点和后续建议。")
    add_numbers(doc, [
        "完成当前节点的选择、填空、简答或代码练习并提交。",
        "展示评估总分、三维分数、逐题结果和薄弱点。",
        "说明本次结果同步更新 BKT 掌握度和反馈事件。",
    ])
    add_screenshot_placeholder(doc, "图 5-8 节点三维学习评估结果", "NodeStudyView 学习评估结果区域", "已提交评估并显示总分、通过状态和三维结果", "concept_understanding、detail_recall、application、逐题结果、薄弱点和建议")

    heading(doc, 2, "5.10 步骤九：低分补强与路径自动调整")
    add_p(doc, "若总分或任一维度未达标，节点进入 branching，系统创建补强分支，生成针对薄弱维度的材料和同类题。学生完成补强并再次评估，通过后状态变为 branch_passed，再回到主路径；Path Adjuster 根据新掌握度和反馈决定是否调整后续顺序、深度或资源。")
    add_table(doc, ["案例节点", "初次结果", "补强过程", "最终状态"], [
        ["机器学习基本概念", "35 分，未达标", "补强讲解 + 同类练习 + 分支评估", "93 分，branch_passed"],
        ["Monte Carlo 相关节点", "25 分，多维度低", "多轮补强：25 → 20 → 25 → 65 → 68", "82 分，branch_passed"],
        ["KKT 条件", "35 分，概念与应用薄弱", "苏格拉底辅导 + 迁移题 + 再评估", "92 分，branch_passed"],
    ], [2100, 2000, 3300, 1960])
    add_caption(doc, "表 5-5 演示数据中的低分补强轨迹")
    add_numbers(doc, [
        "使用未达标评估结果触发补强分支，打开个性化巩固材料。",
        "完成同类题并再次评估，展示 branch_passed。",
        "返回路径页，展示“学习路径已根据本次表现自动调整”和新的推荐动作。",
    ])
    add_screenshot_placeholder(doc, "图 5-9 补强分支通过与更新后的学习路径", "NodeStudyView 补强结果或 LearningView 调整后路径", "补强通过并返回主路径，页面显示路径已调整或新推荐动作", "branching/branch_passed、补强资源、调整说明、下一节点和推荐动作")

    heading(doc, 2, "5.11 步骤十：使用多模态智能导师")
    add_p(doc, "学生打开智能导师并选择当前课程和路径节点。以 KKT 条件为例，学生上传公式截图并提问。视觉模型先识别符号、公式结构和可能的错误位置；导师结合课程材料、当前节点、三维低分和已发布高质量资源，先询问学生对可行性、互补松弛和梯度条件的判断依据，再按错误位置给提示，最后提供迁移练习。")
    add_p(doc, "对于难以用文字说明的决策边界、计算图或算法流程，学生还可点击生成讲解配图。对于代码报错，导师读取代码附件和错误输出，先定位最小问题，再要求学生修改和重新运行。辅导过程因此兼顾图片理解、文本推理、资源推荐和学习闭环。")
    add_numbers(doc, [
        "选择当前课程和知识节点，上传一张公式题或报错截图。",
        "提问后展示图像识别摘要、苏格拉底式提示和课程资源来源。",
        "根据讲解需要生成一张配图，或继续完成导师给出的迁移练习。",
    ])
    add_screenshot_placeholder(doc, "图 5-10 看图识题、苏格拉底提示与生成配图", "TutorView 智能导师对话页", "已选择当前节点并上传图片；导师返回识别与分步辅导，可见资源来源或生成配图", "附件、节点上下文、图像识别、提示梯、资源卡片、quality_score 和生成图片")

    heading(doc, 2, "5.12 步骤十一：画像、掌握度与下一轮路径更新")
    add_p(doc, "资源浏览、课堂参与、节点评估、补强结果、导师会话和路径调整持续形成 ResourceLearningEvent、FeedbackEvent、StudentKnowledgeMastery 和 Assessment 记录。课程综合评估汇总整体掌握、知识完整度和实践能力，更新薄弱领域、学习节奏和资源偏好，并保存新的 StudentProfileVersion。")
    add_p(doc, "学生回到统计或画像页面，可看到掌握度、评估历史、学习趋势和画像变化；再次进入路径页时，系统使用更新后的状态生成推荐动作。至此，案例从“第一次了解学生”回到“基于真实学习结果再次理解学生”，完成智径课堂的闭环。")
    add_numbers(doc, [
        "打开评估历史或统计页面，展示节点评估、补强、掌握度和学习趋势。",
        "打开画像卡片或画像版本，说明薄弱点和资源偏好如何随学习更新。",
        "返回学习路径，展示下一轮推荐动作，完成闭环演示。",
    ])
    add_screenshot_placeholder(doc, "图 5-11 学习证据汇总与下一轮推荐", "AssessmentHistoryView、StatisticsView 或 ProfileCardView", "至少显示评估历史、掌握度/趋势或更新后的画像，并返回路径查看推荐", "三维评估历史、BKT/掌握度、薄弱点、画像版本、趋势和下一步动作")

    heading(doc, 2, "5.13 全流程价值总结")
    add_table(doc, ["设计目标", "案例中的系统动作", "最终体现的优势"], [
        ["真正理解学生", "八维访谈、完成度门控、摸底和画像版本", "个性化依据不是临时提示词"],
        ["保证课程相关", "材料解析、页码证据、课程向量和图谱先修", "内容可信、顺序合理、课程隔离"],
        ["提供可执行学习", "节点任务、六类资源、课堂、成功标准和补强策略", "学生知道学什么、怎么学、做到什么程度"],
        ["让结果改变下一步", "三维评估、BKT、补强分支、调整日志和推荐动作", "学习路径动态而且可解释"],
        ["形成持续服务", "导师上下文、事件回写、资源复用和画像更新", "系统随学生学习而持续进化"],
    ], [1800, 3900, 3660])
    add_caption(doc, "表 5-6 全流程案例体现的智径课堂优势")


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
    heading(doc, 2, "6.6 测试结论")
    add_p(doc, "现有验证已覆盖画像门控、知识检索、路径状态、资源生成与质量 metadata、课堂进度、多模态导师、三维评估、补强分支、用户/课程隔离和生产构建。测试结果能够证明核心流程具备可运行性和契约稳定性，但不等同于大规模教学效果结论。")
    add_callout(doc, "提交前测试原则", "保留真实通过数、失败项和已知风险；答辩中只展示已执行的验证，不把未开展的并发压测、长期课堂研究或跨平台验证描述为已经完成。")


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
    add_callout(doc, "提交包核验说明", "提交前按“源码可运行、数据已脱敏、配置仅保留模板、模型密钥不入包、文档与演示一致”五项复核。第五章截图应使用最终部署版本重新采集，确保页面状态、课程名称、资源结果和文档描述一致。")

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
    lines = ["# 智径课堂", "", "基于大模型的个性化资源生成与学习多智能体系统", "", "作品设计实现方案", ""]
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
    doc.core_properties.title = "智径课堂 - 基于大模型的个性化资源生成与学习多智能体系统作品设计实现方案"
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
