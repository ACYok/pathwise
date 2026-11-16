-- MySQL migration. SQLite/local development databases are upgraded by
-- backend.app.models.learning_path at application startup.
-- Deduplicate historical branches before enforcing one branch row per node.

DELETE older
FROM learning_path_branch older
JOIN learning_path_branch newer
  ON older.node_id = newer.node_id AND older.id < newer.id;

ALTER TABLE learning_path_branch
  ADD CONSTRAINT uq_learning_path_branch_node UNIQUE (node_id);
