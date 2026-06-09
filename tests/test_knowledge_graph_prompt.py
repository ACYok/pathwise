import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class KnowledgeGraphPromptTests(unittest.TestCase):
    def test_extraction_prompt_requires_learning_dependency_direction(self):
        from app.prompts.knowledge_graph import KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT

        self.assertIn("A 是 B 的前置知识", KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT)
        self.assertIn("source=A", KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT)
        self.assertIn("target=B", KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT)
        self.assertIn("尽量为核心知识点补齐前置链和后继链", KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
