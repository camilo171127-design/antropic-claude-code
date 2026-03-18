from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    siigo_username: str
    siigo_access_key: str
    anthropic_api_key: str
    siigo_api_base_url: str = "https://api.siigo.com"
    host: str = "0.0.0.0"
    port: int = 8000

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
