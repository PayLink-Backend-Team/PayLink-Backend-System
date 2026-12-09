from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "PayLink API"
    APP_ENV: str = "development"

    # Primary target: Microsoft SQL Server 2025 via mssql+pyodbc (set DATABASE_URL in environment).
    # SQLite fallback is retained only for lightweight local unit tests and CI.
    DATABASE_URL: str = "sqlite:///./paylink.db"


settings = Settings()
