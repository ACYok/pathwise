import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem
from app.services.tutor_guidance import (
    build_socratic_reply_instruction,
    build_tutor_guidance_packet,
    classify_tutor_question_type,
    get_tutor_validation_cases,
)


def test_tutor_validation_cases_cover_five_required_answering_scenarios():
    cases = get_tutor_validation_cases()

    assert len(cases) >= 5
    question_types = {case["question_type"] for case in cases}
    assert {"concept", "exercise", "code", "relationship", "multimodal"}.issubset(question_types)
    assert all(case["modalities"] for case in cases)
    assert all(case["socratic_checks"] for case in cases)
    assert all("验证" in case["verification_focus"] for case in cases)


def test_classify_tutor_question_type_distinguishes_question_families():
    assert classify_tutor_question_type("这个概念是什么意思？") == "concept"
    assert classify_tutor_question_type("这道题我为什么选错了？") == "exercise"
    assert classify_tutor_question_type("这段 Python 代码为什么报错？") == "code"
    assert classify_tutor_question_type("它和 VC 维有什么关系？") == "relationship"
    assert classify_tutor_question_type("能结合视频或互动课堂讲一下吗？") == "multimodal"


def test_guidance_packet_contains_socratic_steps_and_real_multimodal_cards():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=7, course_id=3, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="bounded-difference",
            order_index=0,
            status="active",
        )
        db.add(node)
        db.flush()
        db.add_all([
            ResourceItem(
                user_id=7,
                course_id=3,
                knowledge_node_id="bounded-difference",
                resource_type="doc",
                title="有界差异讲义",
                content="从 Lipschitz 条件解释有界差异。",
                status="published",
            ),
            ResourceItem(
                user_id=7,
                course_id=3,
                knowledge_node_id="bounded-difference",
                resource_type="mindmap",
                title="有界差异知识关系图",
                content="McDiarmid -> 有界差异 -> 泛化界",
                status="published",
            ),
            ResourceItem(
                user_id=7,
                course_id=3,
                knowledge_node_id="bounded-difference",
                resource_type="code",
                title="概率界模拟代码",
                content="def bounded_difference_demo(): pass",
                status="published",
            ),
            ResourceItem(
                user_id=7,
                course_id=3,
                knowledge_node_id="bounded-difference",
                resource_type="video",
                title="有界差异 90 秒讲解",
                content="/media/video/bounded.mp4",
                status="published",
            ),
            ResourceItem(
                user_id=7,
                course_id=3,
                knowledge_node_id="bounded-difference",
                resource_type="openmaic_classroom",
                title="有界差异互动课堂",
                content="http://localhost:3000/classroom/bounded",
                metadata_json={"classroom_id": "bounded"},
                status="published",
            ),
        ])
        db.commit()

        packet = build_tutor_guidance_packet(
            db=db,
            user_id=7,
            course_id=3,
            node_id=node.id,
            message="这道题为什么要用 McDiarmid 不等式？能结合图和视频讲吗？",
            requested_modalities=["text", "diagram", "video"],
            sources=[{"chunk_id": 11, "content": "McDiarmid 不等式要求有界差异。", "score": 0.91}],
        )

    assert packet["guidance"]["style"] == "socratic"
    assert packet["guidance"]["question_type"] in {"exercise", "multimodal"}
    assert len(packet["guidance"]["socratic_prompts"]) >= 3
    assert len(packet["guidance"]["steps"]) >= 4
    assert {"doc", "mindmap", "code", "video", "openmaic_classroom"}.issubset(
        {card["resource_type"] for card in packet["multimodal_cards"]}
    )
    assert packet["case_evidence"]["total_cases"] >= 5
    assert packet["case_evidence"]["matched_case_ids"]


def test_multimodal_cards_do_not_expose_raw_markdown_json_or_urls_as_preview():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=7, course_id=3, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="model-eval",
            order_index=0,
            status="active",
        )
        db.add(node)
        db.flush()
        db.add_all([
            ResourceItem(
                user_id=7,
                course_id=3,
                knowledge_node_id="model-eval",
                resource_type="doc",
                title="模型讲解文档",
                content="# 模型\n\n## 1. 概念定义\n同学你好，**模型** 是对规律的抽象。",
                status="published",
            ),
            ResourceItem(
                user_id=7,
                course_id=3,
                knowledge_node_id="model-eval",
                resource_type="quiz",
                title="模型评估习题",
                content='{"questions":[{"question":"什么是过拟合？","answer":"训练好测试差"}]}',
                status="published",
            ),
            ResourceItem(
                user_id=7,
                course_id=3,
                knowledge_node_id="model-eval",
                resource_type="video",
                title="模型评估视频",
                content="/media/videos/model.mp4",
                status="published",
            ),
        ])
        db.commit()

        packet = build_tutor_guidance_packet(
            db=db,
            user_id=7,
            course_id=3,
            node_id=node.id,
            message="请讲解刚才评估中答错的题",
            requested_modalities=["text", "video", "exercise"],
            sources=[],
        )

    cards = {card["resource_type"]: card for card in packet["multimodal_cards"]}
    assert cards["doc"]["preview_format"] == "markdown"
    assert "# 模型" not in cards["doc"]["summary"]
    assert "**" not in cards["doc"]["summary"]
    assert cards["quiz"]["preview_format"] == "qa"
    assert "questions" not in cards["quiz"]["summary"]
    assert cards["quiz"]["summary"] == "什么是过拟合？"
    assert cards["video"]["preview_format"] == "media"
    assert cards["video"]["summary"] == "点击打开已生成的视频讲解资源。"
    assert cards["video"]["url"] == "/media/videos/model.mp4"


def test_socratic_reply_instruction_is_for_the_actual_tutor_answer():
    packet = {
        "guidance": {
            "question_type": "exercise",
            "socratic_prompts": [
                "你先判断题目真正考的是概念、条件还是推理步骤？",
                "你当时选择这个答案的依据是什么？",
            ],
        },
        "multimodal_cards": [
            {"resource_type": "doc", "title": "模型讲解文档", "modality": "text"},
            {"resource_type": "video", "title": "模型评估视频", "modality": "video"},
        ],
    }

    instruction = build_socratic_reply_instruction(packet)

    assert "先提出" in instruction
    assert "不要一上来直接给完整答案" in instruction
    assert "提示梯" in instruction
    assert "追问" in instruction
    assert "模型讲解文档" in instruction
    assert "不要输出资源 JSON" in instruction
