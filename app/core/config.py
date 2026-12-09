from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "PayLink API"
    APP_ENV: str = "development"

    # Production / Docker target: Microsoft SQL Server 2025
    # Example: mssql+pyodbc://sa:<PASSWORD>@sqlserver:1433/paylink_db?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
    DB_ENGINE: str = "mssql"
    DATABASE_URL: str = "sqlite:///./paylink.db"


settings = Settings()
