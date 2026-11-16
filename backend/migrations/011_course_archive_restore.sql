-- MySQL migration. SQLite/local development databases are upgraded by
-- backend.app.models.student_profile.ensure_course_schema at application startup.
-- 课程归档/恢复：previous_* 保存归档前的可见性与状态，恢复时读回并清空。

ALTER TABLE course
  ADD COLUMN previous_visibility VARCHAR(20) NULL;

ALTER TABLE course
  ADD COLUMN previous_status VARCHAR(20) NULL;
