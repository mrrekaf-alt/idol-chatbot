import os
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"
PROFILES_DIR = DATA_DIR / "profiles"
RUNTIME_DIR = Path(os.environ.get("RUNTIME_DIR", str(PROJECT_DIR)))
DATABASE_PATH = RUNTIME_DIR / "idol.db"
PHOTOS_DIR = RUNTIME_DIR / "photos"


def find_env_file() -> Path | None:
    folders = [PROJECT_DIR, *PROJECT_DIR.parents]
    for folder in folders:
        if (folder / "업데이트.py").exists() and (folder / ".env").exists():
            return folder / ".env"
    for folder in folders:
        if (folder / ".env").exists():
            return folder / ".env"
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=find_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )

    service_api_key: SecretStr
    manager_password: SecretStr
    upstage_api_key: SecretStr | None = None
    answer_model: str = "solar-mini-4-5"
    model_call_limit: int = 6
    git_sha: str = "unknown"
    deployed_at: str = "unknown"

    @field_validator("service_api_key", "manager_password")
    @classmethod
    def secret_must_not_be_blank(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("필수 비밀 설정이 비어 있습니다.")
        return value
