from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    secret_key: str = "dev-secret-key-change-me"
    database_url: str = "sqlite:///./shop.db"
    google_client_id: str = ""
    google_client_secret: str = ""
    redirect_base_url: str = "http://localhost:8000"


settings = Settings()
