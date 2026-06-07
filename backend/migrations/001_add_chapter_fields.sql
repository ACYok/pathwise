-- 章节体系数据库迁移
-- 为现有表添加章节相关字段

-- 1. CourseKnowledgeBase: 添加章节树 JSON 字段
ALTER TABLE course_knowledge_base
  ADD COLUMN IF NOT EXISTS chapter_tree_json TEXT NULL;

-- 2. CourseMaterialChunk: 添加章节名
ALTER TABLE course_material_chunk
  ADD COLUMN IF NOT EXISTS chapter_name VARCHAR(200) NULL;

-- 3. Neo4j 节点添加章节索引（需在 Neo4j Browser 中手动执行）:
-- CREATE INDEX IF NOT EXISTS FOR (n:KnowledgeNode) ON (n.chapter_name);
