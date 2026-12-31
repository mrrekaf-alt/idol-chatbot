# 19일차 2단계 코드와 테스트 검증

사용자가 승인한 배포 설계와 구현 계획에 따라 Codex가 구현하고 확인한 기록입니다.
`DEPLOY.md` 05절의 1단계 설계는 사용자가 요청한 문안 전체를 그대로 저장했습니다.

## 구현 파일과 이유

| 파일 | 바꾼 이유 |
|---|---|
| `app/core/config.py` | 필수 비밀 설정 검증, 런타임 저장 경로와 배포 메타데이터 설정 |
| `app/api/deps.py`, `app/api/fan.py`, `app/api/manager.py` | 일반·SSE 대화와 매니저 API의 서비스 키 검사 |
| `app/services/auth_service.py`, `app/db/user_store.py` | 기존 매니저 비밀번호 동기화와 변경 시 해당 회원의 토큰 폐기 |
| `app/db/database.py`, `app/main.py` | 새 저장 디렉터리 준비와 시작 시 검증·초기화 |
| `app/api/system.py` | 공개 상태·버전 API |
| `Dockerfile`, `.dockerignore` | 잠금 파일 기준 설치, 일반 사용자 실행, 빌드 파일 허용 목록 |
| `compose.yaml`, `nginx.conf` | 두 서비스, 영구 볼륨, nginx 포트 공개와 SSE 전달 |
| `docs/api-spec.md`, `requests.http` | 새 인증 조건과 환경 변수 참조, 키 없는 요청 사례 |
| `tests/conftest.py`, `tests/test_deployment_api.py` | 테스트 전용 설정·키와 배포 동작 검증 |
| `pyproject.toml` | 환경 변수로 채우는 Settings 생성자를 인식하도록 공식 Pydantic mypy 플러그인 활성화 |

새 Python 패키지와 패키지 버전 변경은 없습니다.

## 검사 결과

| 실행한 명령 | 결과 |
|---|---|
| `uv run ruff check --fix` | All checks passed |
| `uv run ruff format` | 1개 테스트 파일 정리, 44개 파일 그대로 |
| `uv run mypy app` | 35개 소스 파일 오류 없음 |
| `uv run pytest` | 81 passed: 기존 59개와 새 배포 테스트 22개 |

전체 pytest 출력: [deployment-tests.txt](deployment-tests.txt)

추가 테스트는 서비스 키 누락·빈 값·잘못된 값의 401과 모델 호출·저장 없음,
매니저 권한의 403과 정상 일정 등록, 필수 설정 누락 시 시작 거절,
기존 매니저 비밀번호 교체와 매니저 토큰만 폐기되는 동작을 확인합니다.
두 번의 앱 시작 사이에 회원·대화·메모·일정·사진·로그인·버전 정보가 유지되는지도 확인합니다.
Codex가 없을 때의 사진 요청은 일반·SSE 모두 정상 종료하고 사진 예약이 해제됩니다.
별도 Python 프로세스에서 `RUNTIME_DIR` 아래에 실제 SQLite 파일이 만들어지는 것도 확인했습니다.

모델은 테스트용 대역, DB와 사진은 임시 경로를 사용했습니다.
테스트 전후 실제 `idol.db`와 기존 `README.md`의 SHA-256이 같음을 확인했습니다.

## Docker와 요청 파일의 정적 확인

- Compose YAML을 파싱해 서비스가 `app`, `nginx` 두 개인지 확인했습니다.
- 호스트 포트는 nginx의 `8001:80`만 선언돼 있습니다.
- 프로젝트 이름은 `idol-chatbot`으로 고정했고, 런타임 볼륨을 `/var/lib/idol-chatbot`에 연결합니다.
- 두 서비스의 재시작 정책과 앱 상태 검사 후 nginx를 시작하는 설정을 확인했습니다.
- Dockerfile의 프로젝트 COPY 대상 여섯 경로가 모두 존재하고 빌드 허용 목록에 포함됩니다.
- 환경 파일, SQLite 파일과 보조 파일, 생성 사진을 제외하는 규칙을 확인했습니다.
- REST Client의 환경 변수 참조와 의도적으로 서비스 키를 생략한 세 요청을 확인했습니다.

현재 PC에 Docker CLI가 없어 실제 이미지 빌드, nginx 설정 검사와 컨테이너 실행은 하지 못했습니다.
앱 재시작 테스트는 임시 SQLite를 재사용하는 TestClient 검증이며,
실제 컨테이너 재생성·볼륨 권한·VM 재부팅 검증은 3단계 이후에 진행합니다.
`.env`의 필수 설정 준비와 실제 로컬 서버의 REST Client 확인도 다음 절차입니다.

## 참고한 공식 자료

- [FastAPI API별 의존성](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-in-path-operation-decorators/)
- [Docker 볼륨](https://docs.docker.com/engine/storage/volumes/)
- [uv Docker 통합](https://docs.astral.sh/uv/guides/integration/docker/)
- [uv 0.13.13 릴리스](https://github.com/astral-sh/uv/releases/tag/0.13.13)
- [Python 공식 이미지: 3.12.16-slim-bookworm](https://hub.docker.com/_/python)
- [nginx 공식 이미지: 1.30.9-alpine](https://hub.docker.com/_/nginx)
- [REST Client dotenv 변수](https://github.com/Huachao/vscode-restclient#dotenv-variables)
- [Pydantic mypy 플러그인](https://docs.pydantic.dev/latest/integrations/mypy/)

Context7의 FastAPI 문서는 현재 문서이며 0.168.3과 정확히 일치하는지는 표시되지 않았습니다.
앱 동작은 `uv.lock`에 설치된 버전으로 테스트했습니다.
