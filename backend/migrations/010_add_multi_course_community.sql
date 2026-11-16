-- MySQL migration. SQLite/local development databases are upgraded by
-- backend.app.models.* ensure_* functions at application startup.
-- 数据回填（管理员标记、课程归属、选课记录）统一由应用启动时的
-- backend.app.services.course_bootstrap.bootstrap_multi_course 幂等执行，
-- 本文件只负责表结构。

ALTER TABLE user
  ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'student';

ALTER TABLE course
  ADD COLUMN owner_user_id INT NULL;

ALTER TABLE course
  ADD COLUMN visibility VARCHAR(20) NOT NULL DEFAULT 'private';

ALTER TABLE course
  ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP;

CREATE INDEX ix_course_owner_user_id ON course (owner_user_id);

CREATE TABLE IF NOT EXISTS student_course_enrollment (
  id INT NOT NULL AUTO_INCREMENT,
  user_id INT NOT NULL,
  course_id INT NOT NULL,
  role VARCHAR(20) NOT NULL DEFAULT 'learner',
  status VARCHAR(20) NOT NULL DEFAULT 'active',
  enrolled_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  last_accessed_at DATETIME NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_student_course_enrollment_user_course (user_id, course_id),
  KEY ix_student_course_enrollment_user_id (user_id),
  KEY ix_student_course_enrollment_course_id (course_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
