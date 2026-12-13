from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "PayLink API"
    APP_ENV: str = "development"

    # Database
    DATABASE_URL: str = "sqlite:///./paylink.db"

    # Biller Integration
    ELECTROCO_BASE_URL: str = "http://electroco:8000"
    AQUACO_BASE_URL: str = "http://aquaco:8000"
    TOPUPNET_BASE_URL: str = "http://topupnet:8000"

    # Biller HTTP Configuration
    BILLER_HTTP_TIMEOUT_SECONDS: float = 10.0

    # TopUpNet Webhook
    TOPUPNET_CALLBACK_URL: str = (
        "http://api:8000/api/v1/webhooks/topupnet"
    )


settings = Settings()
