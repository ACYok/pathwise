ALTER TABLE resource_task
ADD COLUMN course_id INT NOT NULL DEFAULT 1;

CREATE INDEX ix_resource_task_course_id
ON resource_task (course_id);
