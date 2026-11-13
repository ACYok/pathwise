# 贡献指南

> 项目简称「智径课堂」。开发前请先读根目录 [CLAUDE.md](CLAUDE.md)（约束规则），本文档说明贡献流程与**文档同步约定**。

## 一、开发流程

1. **动手前**：定位相关代码，读 CLAUDE.md 对应章节，确认改动不重复已有能力
2. **后端改动**：改 SQLAlchemy 模型 → 同步 `migrations/` 增量 SQL → 改 API → 补测试
3. **前端改动**：遵循 CLAUDE.md §9 → `npm run typecheck` 无错误
4. **收尾**：按 CLAUDE.md §15 验收标准逐条自查

## 二、文档同步清单（改了代码必须同步文档）

| 本次改动 | 必须同步 |
|---------|---------|
| 新增/删除目录 | [docs/项目结构.md](docs/项目结构.md) 目录树 |
| 新增/删除接口 | [docs/项目结构.md](docs/项目结构.md)（后端 API 清单） |
| 新增/删除/改模型或表 | CLAUDE.md §6.2 + `backend/migrations/` 增量 SQL |
| 新增/删除 Agent | [docs/agents.md](docs/agents.md) |
| 新增/删除配置项 | `backend/.env.example`（本地）+ `.env.prod.example` 与 `docker-compose.prod.yml` 的 `backend.environment`（生产）+ [docs/配置说明.md](docs/配置说明.md) |
| 部署方式 / 脚本变化 | [docs/部署.md](docs/部署.md) + [README.md](README.md) + CLAUDE.md §13 |
| 新增/删除前端路由 | [docs/项目结构.md](docs/项目结构.md)「前端路由」 + `router/index.ts` |
| 依赖/技术栈变化 | [docs/技术栈.md](docs/技术栈.md) + [README.md](README.md) |

> 原则：**单一真相源**——每个事实只在一处维护，其余用指针引用，不重复。

## 三、提交规范

- 主分支 `master`，提交格式 `<type>: <简短描述>`（`feat`/`fix`/`refactor`/`docs`/`chore`）
- 禁止提交 `.env`、`.env.prod`、`node_modules/`、`__pycache__/`、`storage/`、`.venv/`
- 提交前确保代码能运行，后端 `pytest -v` + `ruff check` 通过

## 四、验证命令

```bash
# 后端（仓库根目录）
pytest -v
ruff check
python scripts/check_docs.py   # 文档一致性检查

# 前端
cd frontend && npm run typecheck
cd frontend && npm run test
```
