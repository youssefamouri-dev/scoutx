from pathlib import Path

from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).with_name(".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    supabase_url: HttpUrl
    supabase_publishable_key: str = Field(pattern=r"^sb_publishable_.+$")
    supabase_secret_key: SecretStr = Field(min_length=1)
