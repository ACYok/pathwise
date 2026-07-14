-- MySQL migration. SQLite/local development databases are upgraded by
-- backend.app.models.user.ensure_user_schema at application startup.

ALTER TABLE user
  ADD COLUMN email VARCHAR(255) NULL;

ALTER TABLE user
  ADD COLUMN phone VARCHAR(20) NULL;

UPDATE user u
JOIN (
  SELECT LOWER(username) AS account_email
  FROM user
  WHERE username REGEXP '^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$'
  GROUP BY LOWER(username)
  HAVING COUNT(*) = 1
) unique_email ON LOWER(u.username) = unique_email.account_email
SET u.email = unique_email.account_email
WHERE u.email IS NULL;

UPDATE user u
JOIN (
  SELECT username AS account_phone
  FROM user
  WHERE username REGEXP '^1[3-9][0-9]{9}$'
  GROUP BY username
  HAVING COUNT(*) = 1
) unique_phone ON u.username = unique_phone.account_phone
SET u.phone = unique_phone.account_phone
WHERE u.phone IS NULL;

CREATE UNIQUE INDEX ix_user_email ON user (email);

CREATE UNIQUE INDEX ix_user_phone ON user (phone);
