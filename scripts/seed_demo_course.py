"""示例社区课程种子脚本 CLI 入口：手动创建/重建「机器学习入门」公开课。

核心逻辑已迁至 app.services.demo_course_seed；应用启动时会按
DEMO_ACCOUNT_PASSWORD 自动幂等生成，本脚本主要用于 --force 手动重建。

用法（在 backend 目录执行，读取 backend/.env）：
    python ../scripts/seed_demo_course.py [--force]

- 密码为空或占位值 CHANGE_ME / changeme 直接失败（exit 1），不创建任何数据；
- 示例课程已存在且未指定 --force 时幂等返回 already_exists（exit 0）；
- --force 先清理示例课程已有教材与图谱，再重建（只影响示例课程）。
"""

import argparse
import json
import logging
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if _BACKEND_DIR.is_dir() and str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.services.demo_course_seed import seed_demo_course  # noqa: E402

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    """CLI 入口：退出码 0 表示成功（ok / already_exists），非 0 表示失败。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows 控制台 GBK 兼容

    parser = argparse.ArgumentParser(
        description="创建/重建示例社区课程「机器学习入门」（demo 账号）"
    )
    parser.add_argument("--force", action="store_true", help="清理示例课程已有教材与图谱后重建")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        result = seed_demo_course(db, force=args.force)
    except Exception as exc:
        logger.exception("示例课程种子执行失败: %s", exc)
        return 1
    finally:
        db.close()

    print(json.dumps(result, ensure_ascii=False, default=str))
    if result.get("status") == "missing_password":
        print(
            "提示：请先在 backend/.env（或环境变量）设置 DEMO_ACCOUNT_PASSWORD 后重试。",
            file=sys.stderr,
        )
    if result.get("status") == "already_exists":
        print(
            "提示：未指定 --force 时不会检查示例课程是否完整；若上次运行中途失败，请用 --force 重建。",
            file=sys.stderr,
        )
    if result.get("status") in ("ok", "already_exists"):
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
