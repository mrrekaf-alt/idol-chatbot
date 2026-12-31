from fastapi import APIRouter

from app.core.deps import SettingsDep

router = APIRouter(tags=["상태"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/version")
def version(settings: SettingsDep) -> dict[str, str]:
    return {"git_sha": settings.git_sha, "deployed_at": settings.deployed_at}
