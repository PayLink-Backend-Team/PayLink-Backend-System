from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "PayLink API"
    APP_ENV: str = "development"
    DATABASE_URL: str = "sqlite:///./paylink.db"


settings = Settings()
