# 19일차 배포 검증 기록

사용자의 전권 위임에 따라 Codex가 수행한 사실 기록이다. 비밀 값과 로그인 토큰은 포함하지 않는다.

- 운영 화면: https://idol-front-mrrekaf-alt.vercel.app
- API 문서: http://34.64.193.51:8001/docs
- 백엔드 자동 배포: https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52942415840
- 첫 자동 배포 증거: `cd-verification.json` (기록 PR 병합 전의 SHA와 이미지 크기)
- Vercel 운영 배포: `vercel-verification.json` (최초 운영 화면 검증 당시의 배포 ID와 commit)

## 자동 검사

- `uv run ruff check --fix`: 통과
- `uv run ruff format`: 40개 파일 변경 없음
- `uv run mypy app`: 35개 소스 파일 오류 없음
- `uv run pytest`: 81 passed, 76.88초
- `uv lock --check`: 통과
- Next.js `npm run build`: 성공, 타입 검사 통과
- `npm run lint`: 오류 0개, 기본 img 태그 최적화 권고 4개
- 로컬 HTTP 검증 15개, 운영 HTTP 검증 18개 통과

Streamlit 제거 후 Windows에서 `Asia/Seoul`을 찾지 못하는 것을 확인해 기존에 함께 설치되던
`tzdata==2026.6`을 직접 의존성으로 유지했다. 테스트는 스크립트 모델과 임시 저장소를 사용한다.

## 화면과 실행 확인

로컬과 Vercel에서 팬 로그인, 아이돌 선택과 프로필, 일정, 기존 대화, 고정 사인 SSE와 이미지,
기억 표시·삭제, 새로 고침 후 로그인 유지, 쿠키 삭제 후 대화 시 로그인 화면 전환,
팬·매니저 로그아웃을 확인했다. 운영에서는 새 팬 가입도 화면에서 수행했다.

매니저 일정 등록과 목록 갱신은 두 화면에서 확인했다. 팬의 일정 등록 요청은 403이었다.
운영 쿠키의 Secure·HttpOnly·SameSite 속성과 JavaScript 접근 차단을 확인했다.
브라우저 요청에는 서비스 키가 없고, 배포된 HTML과 JavaScript에서도 실제 키를 찾지 못했다.

VM의 챗봇 앱만 `stop app`으로 중지했다. 두 화면에서 서버 오류 안내와 입력 복원을 확인하고,
`start app`으로 복구한 뒤 정상 응답을 확인했다. `/health`는 200이고 `/version`의 SHA와 배포
시각은 재시작 전과 같았다. 쇼핑몰 컨테이너 세 개와 80 포트는 계속 실행 중이었다.
VM 전체 재부팅은 쇼핑몰에 영향을 주므로 수행하지 않았으며 두 챗봇 컨테이너의
`unless-stopped` 정책과 영구 저장 볼륨을 확인했다.

Codex의 HTTP·UI 검증 대화에는 고정 거절과 저장된 사인만 사용했다. 새 사진은 생성하지 않았다.
Codex가 없는 경우의 사진 실패 안내·정상 done·예약 해제는 배포 API 테스트 두 종류로 검증했다.

## 캡처

- `day19-local-fan.png`: 로컬 팬 대화와 고정 사인
- `day19-local-manager.png`: 로컬 매니저 일정 등록
- `day19-local-mobile.png`: 로컬 390px 화면
- `day19-local-server-error.png`: 서버 중지 시 오류 안내와 입력 복원
- `day19-vercel-fan.png`: 운영 팬 대화와 고정 사인
- `day19-vercel-manager.png`: 운영 매니저 일정 등록
- `day19-vercel-mobile.png`: 운영 390px 화면

이 기록의 배포 SHA는 해당 검증 시점의 값이다. 이후 기록 PR 병합의 최신 SHA는 GitHub Actions의
`Verify the public deployment version` 단계와 실제 `/version`으로 다시 비교한다.
