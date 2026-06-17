CREATE TABLE IF NOT EXISTS daily_learning_goal (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    course_id INT NOT NULL,
    target_nodes INT NOT NULL DEFAULT 3,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_daily_learning_goal_user_course UNIQUE (user_id, course_id),
    INDEX ix_daily_learning_goal_user_id (user_id),
    INDEX ix_daily_learning_goal_course_id (course_id)
);
