from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Siigo credentials — optional when using multi-client DB
    siigo_username: str | None = None
    siigo_access_key: str | None = None

    anthropic_api_key: str
    siigo_api_base_url: str = "https://api.siigo.com"

    # Fernet key for encrypting stored credentials
    encryption_key: str

    # Downloads directory for DIAN documents
    downloads_dir: str = "/tmp/dian_downloads"

    host: str = "0.0.0.0"
    port: int = 8000

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
