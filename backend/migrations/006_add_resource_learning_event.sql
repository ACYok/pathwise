CREATE TABLE resource_learning_event (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INT NOT NULL,
  course_id INT NOT NULL,
  resource_item_id INT NOT NULL,
  knowledge_node_id VARCHAR(200) NOT NULL,
  resource_type VARCHAR(20) NOT NULL,
  event_type VARCHAR(30) NOT NULL,
  progress_percent INT,
  duration_seconds INT,
  rating INT,
  note TEXT,
  occurred_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX ix_resource_learning_event_user_id
ON resource_learning_event (user_id);

CREATE INDEX ix_resource_learning_event_course_id
ON resource_learning_event (course_id);

CREATE INDEX ix_resource_learning_event_resource_item_id
ON resource_learning_event (resource_item_id);

CREATE INDEX ix_resource_learning_event_knowledge_node_id
ON resource_learning_event (knowledge_node_id);
