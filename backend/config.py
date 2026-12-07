from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ERPilot Agent"
    app_version: str = "4.12.0"
    debug: bool = True

    database_url: str | None = None
    db_server: str | None = None
    db_name: str | None = None
    db_user: str | None = None
    db_password: str | None = None
    db_driver: str | None = None

    autonomous_po_limit: float = 250_000.0
    emergency_cost_premium_percent: float = 10.0
    demand_forecast_lookback_days: int = 30
    fallback_demand_horizon_days: int = 14
    demand_spike_threshold: int = 20
    low_stock_threshold: int = 10
    price_anomaly_threshold_percent: float = 50.0
    erpilot_api_key: str | None = None
    erpilot_auth_username: str = "admin@example.com"
    erpilot_auth_password_hash: str | None = None
    erpilot_session_secret: str | None = None
    erpilot_session_hours: int = 8
    erpilot_auth_cookie_name: str = "erpilot_session"
    erpilot_auth_cookie_secure: bool = False
    email_address: str | None = None
    email_password: str | None = None
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    include_legacy_demo_data: bool = False
    mail_poll_enabled: bool = True
    mail_poll_seconds: int = 30
    allow_unverified_supplier_review: bool = True
    rule_poll_enabled: bool = True
    rule_poll_minutes: int = 10
    allowed_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
