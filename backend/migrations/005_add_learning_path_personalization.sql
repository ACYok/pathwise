ALTER TABLE learning_path_node
  ADD COLUMN personalization_strategy VARCHAR(30) DEFAULT 'standard';

ALTER TABLE learning_path_node
  ADD COLUMN resource_plan_json TEXT;

ALTER TABLE learning_path_node
  ADD COLUMN task_profile_json TEXT;

ALTER TABLE learning_path_node
  ADD COLUMN personalization_reason TEXT;

ALTER TABLE learning_path_node
  ADD COLUMN success_criteria TEXT;

ALTER TABLE learning_path_node
  ADD COLUMN remediation_strategy TEXT;

ALTER TABLE learning_path_node
  ADD COLUMN priority_score INT DEFAULT 50;
