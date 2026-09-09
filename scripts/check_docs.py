# -*- coding: utf-8 -*-
"""文档一致性检查：比对 docs 与代码，发现漂移则退出码 1。

检查项：
1. docs/agents.md 的 agent_id  ↔  backend/app/agents/*.py
2. docs/项目结构.md 的 api 模块  ↔  backend/app/api/*.py
3. docs/项目结构.md 的 models 模块 ↔  backend/app/models/*.py

用法：python scripts/check_docs.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _py_files(dirname: str) -> set:
    d = ROOT / "backend" / "app" / dirname
    return {f.stem for f in d.glob("*.py") if f.name != "__init__.py"}


def _diff(actual: set, documented: set, label: str, problems: list) -> None:
    for name in sorted(actual - documented):
        problems.append(f"[{label}] 代码有、文档漏: {name}")
    for name in sorted(documented - actual):
        problems.append(f"[{label}] 文档有、代码已无: {name}")


def check_agents(problems: list) -> None:
    actual: set = set()
    for f in (ROOT / "backend" / "app" / "agents").glob("*.py"):
        for m in re.finditer(r'agent_id\s*=\s*"([^"]+)"', f.read_text(encoding="utf-8")):
            actual.add(m.group(1))
    documented = set(re.findall(r'^\| `([a-z_]+)` \|', _read("docs/agents.md"), re.M))
    documented.discard("agent_id")  # 排除表头
    _diff(actual, documented, "agents.md", problems)


def check_modules(dirname: str, start_comment: str, end_comment: str, label: str, problems: list) -> None:
    actual = _py_files(dirname)
    doc = _read("docs/项目结构.md")
    section = doc[doc.index(start_comment):doc.index(end_comment)]
    documented = set(re.findall(r'(\w+)\.py', section))
    _diff(actual, documented, label, problems)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # 避免 Windows 控制台 GBK 乱码
    problems: list = []
    check_agents(problems)
    check_modules("api", "# API 路由", "# 核心配置", "api 模块", problems)
    check_modules("models", "# SQLAlchemy ORM 模型", "# Pydantic", "models 模块", problems)

    if problems:
        print("文档一致性检查失败：")
        for p in problems:
            print("  - " + p)
        return 1
    print("文档一致性检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
