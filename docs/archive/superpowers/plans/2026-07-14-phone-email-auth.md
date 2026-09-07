# 手机号或邮箱登录注册实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 将登录注册从用户名改为手机号或邮箱账号，并在注册成功后自动登录。

**架构：** 前端以 `account` 字段接收手机号或邮箱，后端根据格式归一化到 `email` 或 `phone` 字段查询。数据库保留 `username` 兼容旧数据和既有 UI，新增 `email`、`phone` 唯一索引，新用户自动生成兼容用 `username`。

**技术栈：** Vue 3、Ant Design Vue、Pinia、FastAPI、SQLAlchemy、Pytest、Vitest。

---

## 文件结构

- 修改 `backend/app/models/user.py`：新增 `email`、`phone` 字段和旧库补列函数。
- 修改 `backend/app/main.py`：启动时调用用户表补列。
- 修改 `backend/app/schemas/auth.py`：请求从 `username` 改为 `account`，响应增加 `email`、`phone`。
- 修改 `backend/app/services/auth.py`：识别手机号/邮箱、注册唯一校验、登录查询、用户响应。
- 创建 `backend/migrations/008_add_user_contact_login.sql`：记录 MySQL 手动迁移。
- 创建 `tests/test_auth_service.py`：覆盖邮箱注册登录、手机号注册登录、重复账号、非法账号。
- 修改 `frontend/src/types/auth.ts`：同步 `account`、`email`、`phone` 类型。
- 修改 `frontend/src/views/login/LoginView.vue`：表单改为手机号/邮箱、确认密码、注册后自动登录、错误提示读取后端 `message/detail`。
- 修改 `frontend/src/components/common/AppLayout.vue`：显示名 fallback 使用昵称、用户名、邮箱、手机号。
- 创建 `frontend/src/views/login/loginAccount.test.ts` 和 `frontend/src/views/login/loginAccount.ts`：抽出并测试前端账号识别与显示文案辅助逻辑。

## 任务

### 任务 1：后端认证行为测试

**文件：**
- 创建：`tests/test_auth_service.py`

- [ ] **步骤 1：编写失败测试**

```python
def test_register_and_login_with_email():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = auth_service.register_user(db, UserRegisterRequest(account="Alice@Example.COM", password="secret123", nickname="Alice"))
        token = auth_service.login_user(db, UserLoginRequest(account="alice@example.com", password="secret123"))
        assert user.email == "alice@example.com"
        assert token.access_token
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_auth_service.py -q`
预期：FAIL，报错包含 `account` 字段不存在或 `UserInfoResponse` 没有 `email`。

- [ ] **步骤 3：实现最少后端代码**

在模型、schema、service 中加入 `account/email/phone`，用正则识别邮箱或中国大陆手机号。

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_auth_service.py -q`
预期：PASS。

### 任务 2：前端表单辅助逻辑测试

**文件：**
- 创建：`frontend/src/views/login/loginAccount.test.ts`
- 创建：`frontend/src/views/login/loginAccount.ts`

- [ ] **步骤 1：编写失败测试**

```typescript
it("normalizes email accounts", () => {
  expect(normalizeAccount(" Alice@Example.COM ")).toBe("alice@example.com");
});
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend; npx.cmd vitest --run --cache=false src/views/login/loginAccount.test.ts`
预期：FAIL，报错找不到 `normalizeAccount`。

- [ ] **步骤 3：实现最少前端辅助代码**

新增 `normalizeAccount`、`isEmailAccount`、`isPhoneAccount`、`getUserDisplayName`。

- [ ] **步骤 4：运行测试验证通过**

运行：`cd frontend; npx.cmd vitest --run --cache=false src/views/login/loginAccount.test.ts`
预期：PASS。

### 任务 3：前端表单接入

**文件：**
- 修改：`frontend/src/views/login/LoginView.vue`
- 修改：`frontend/src/types/auth.ts`
- 修改：`frontend/src/components/common/AppLayout.vue`

- [ ] **步骤 1：改表单字段**

登录和注册表单使用 `account`，注册增加 `confirmPassword` 本地字段，提交前验证两次密码一致。

- [ ] **步骤 2：注册后自动登录**

注册成功后复用登录成功处理：保存 token、拉取用户、跳转首页。

- [ ] **步骤 3：运行类型检查**

运行：`cd frontend; npm.cmd run build`
预期：PASS。

### 任务 4：最终验证

- [ ] **步骤 1：运行后端认证测试**

运行：`python -m pytest tests/test_auth_service.py -q`
预期：PASS。

- [ ] **步骤 2：运行前端辅助测试**

运行：`cd frontend; npx.cmd vitest --run --cache=false src/views/login/loginAccount.test.ts`
预期：PASS。

- [ ] **步骤 3：运行前端构建**

运行：`cd frontend; npm.cmd run build`
预期：PASS。
