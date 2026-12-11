from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "sqlite:///./crm.db"
    secret_key: str = "development-only-secret"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    secure_cookies: bool = False
    cors_origins: str = "http://localhost:5173"

    class Config:
        env_file = ".env"


settings = Settings()
