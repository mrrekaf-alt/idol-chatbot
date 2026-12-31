import secrets
import sqlite3

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from app.core.deps import SettingsDep, get_database
from app.services.auth_service import find_member_by_token
from app.services.idol_service import get_idol_profile

bearer_scheme = HTTPBearer(auto_error=False)
service_key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_service_api_key(
    settings: SettingsDep,
    api_key: str | None = Depends(service_key_scheme),
) -> None:
    expected = settings.service_api_key.get_secret_value().encode("utf-8")
    if api_key is None or not secrets.compare_digest(api_key.encode("utf-8"), expected):
        raise HTTPException(status_code=401, detail="올바른 서비스 API 키가 필요합니다.")


def get_existing_idol(
    idol_number: int,
    connection: sqlite3.Connection = Depends(get_database),
) -> dict:
    profile = get_idol_profile(connection, idol_number)
    if profile is None:
        raise HTTPException(status_code=404, detail="아이돌을 찾을 수 없습니다.")
    return profile


def get_current_member(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    connection: sqlite3.Connection = Depends(get_database),
) -> dict:
    if credentials is None:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    member = find_member_by_token(connection, credentials.credentials)
    if member is None:
        raise HTTPException(status_code=401, detail="토큰이 틀리거나 만료되었습니다.")
    return member


def require_manager(
    member: dict = Depends(get_current_member),
) -> None:
    if member["role"] != "manager":
        raise HTTPException(status_code=403, detail="매니저 권한이 필요합니다.")
