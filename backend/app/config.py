from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    redis_url: str
    jwt_secret: str
    anthropic_api_key: str = ""
    backend_port: int = 8091
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "wa-media"
    minio_use_ssl: bool = False
    digest_model: str = "claude-haiku-4-5-20251001"
    qa_model: str = "claude-sonnet-5"
    tz: str = "Asia/Kolkata"

    class Config:
        env_file = ".env"


settings = Settings()

STREAM_INBOUND = "wa:inbound"
STREAM_OUTBOUND = "wa:outbound"
STREAM_EVENTS = "wa:events"
CONSUMER_GROUP = "backend"
