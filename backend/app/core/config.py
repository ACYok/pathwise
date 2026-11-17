from urllib.parse import quote_plus

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Application
    app_env: str = "development"
    app_secret_key: str = "change-me"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # JWT
    jwt_secret_key: str = "jwt-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # MySQL
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "learning_profile"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379

    # Celery
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"

    # Milvus
    milvus_uri: str = "http://localhost:19530"
    milvus_token: str = ""
    milvus_dim: int = 1024

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""
    neo4j_connection_timeout_seconds: float = 1.5
    neo4j_failure_cache_seconds: float = 5.0

    # DeepSeek
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"

    # External resource quality evaluator (OpenAI-compatible API)
    resource_eval_api_key: str = ""
    resource_eval_base_url: str = "https://spark-api-open.xf-yun.com/agent/v1/"
    resource_eval_model: str = "spark-x"
    resource_eval_timeout_seconds: float = 30.0
    resource_eval_thinking_type: str = "disabled"

    # Intelligent tutor multimodal services
    tutor_vision_api_key: str = ""
    tutor_vision_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    tutor_vision_model: str = "qwen3.7-plus"
    tutor_vision_timeout_seconds: float = 30.0
    tutor_image_api_key: str = ""
    tutor_image_base_url: str = "https://dashscope.aliyuncs.com"
    tutor_image_model: str = "qwen-image-2.0-pro"
    tutor_image_timeout_seconds: float = 60.0

    # Embedding (SiliconFlow BGE-M3 API)
    embedding_api_key: str = ""
    embedding_api_base_url: str = "https://api.siliconflow.cn/v1"
    embedding_model: str = "BAAI/bge-m3"

    # HuggingFace
    hf_endpoint: str = ""

    # MinerU
    mineru_api_token: str = ""
    mineru_base_url: str = "https://api.mineru.com"

    # OpenMAIC
    # The backend uses the internal URL inside Docker, while generated resource
    # metadata should store the public browser URL.
    openmaic_base_url: str = "http://localhost:3000"
    openmaic_public_base_url: str = "http://localhost:3000"

    # Multi-course community
    admin_usernames: str = ""  # 逗号分隔的管理员用户名，启动时自动标记
    admin_account_username: str = "admin"  # 固定管理员用户名，启动时确保存在
    admin_account_email: str = "admin@admin.com"  # 固定管理员登录邮箱
    admin_account_password: str = "admin123456"  # 固定管理员密码，启动时重置；生产环境必须用环境变量覆盖
    demo_username: str = "demo"  # 示例社区课程演示账号（scripts/seed_demo_course.py 使用）
    demo_account_password: str = ""  # 演示账号密码，种子脚本要求非空

    @property
    def admin_username_list(self) -> list[str]:
        usernames = [username.strip() for username in self.admin_usernames.split(",")]
        return [username for username in usernames if username]

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{quote_plus(self.mysql_user)}:{quote_plus(self.mysql_password)}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",")]
        return [origin for origin in origins if origin]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
