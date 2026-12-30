# 3단계 CI 실행 결과

## 검증한 범위

PR [#1](https://github.com/mrrekaf-alt/idol-chatbot/pull/1)에 테스트와 워크플로를 추가했다. 아래 기록은 사용자가 확인한 초기 실행과 Codex가 도구로 확인한 실제 결과다.

| 조건 | 커밋 | 결과 | 실행 근거 |
|---|---|---|---|
| 초기 정상 코드 | `9315193` | 사용자 확인: CI 전체 통과, 19 passed | PR 최초 CI |
| 없는 아이돌 응답을 404 → 400으로 변경 | `3ec4f91` | Run tests 실패, 1 failed / 18 passed, exit 1 | [실패 실행](https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52712697466), [로그](github-ci-failure.txt) |
| 404로 복구 | `a9f4c89` | 네 검사 성공, pytest 19 passed | [복구 실행](https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52713808937), [로그](github-ci-success.txt) |

실패한 테스트는 `test_unknown_idol_rejection_never_calls_model[/idols/4/messages]`다. 로그에서 `assert 400 == 404`를 확인했다. 정상 코드에서는 404를 기대한다는 테스트를 유지하고 애플리케이션 코드만 복구했다.

## 로컬 검사와 데이터 격리

- 린트: `All checks passed!`
- 포맷: `40 files left unchanged`
- 타입: `Success: no issues found in 33 source files`
- 오류 주입: [로컬 실패 로그](local-ci-failure.txt), `1 failed, 18 passed`
- 복구: [로컬 성공 로그](local-ci-success.txt), `19 passed`
- 테스트 전후 실제 `idol.db`는 49,152바이트이며 수정 시각도 2026-12-30 07:26:37 UTC로 동일했다. 실제 `photos/`에는 파일이 없었고 테스트 후에도 동일했다.
- `.env`, `idol.db`, `photos/`는 Git 추적 대상에 없다. GitHub 워크플로에도 모델 키나 Codex 실행 명령을 넣지 않았다.

## main 보호 규칙과 병합 차단

작업 중 이 저장소의 ruleset 목록이 비어 있고 classic branch protection도 없는 것을 확인했다. 사용자 위임에 따라 다음 규칙을 생성했다.

- 이름: `main 보호`, ID `30876383`, Enforcement `active`
- 대상: `~DEFAULT_BRANCH` (`main`)
- Pull request 필수, 승인 수 0
- 필수 검사: `Python quality and tests`, 발행 앱 `github-actions` (ID `15368`)
- 우회 대상: 없음, 현재 사용자 우회 권한 `never`

실패한 커밋 `3ec4f91`에서 인증된 GitHub API가 `mergeable_state: blocked`를 반환했다. [원본 응답과 검사 결과](ci-failure-evidence.json)를 저장했다. 실패 상태에서 병합을 실제 요청하거나 보호 규칙을 우회하지 않았다.

## 화면 자료

![실제 GitHub Actions 실패 화면](ci-failed.png)

![실제 GitHub Actions 성공 화면](ci-passed.png)

![병합 차단 API 응답의 캡처](merge-blocked-api.png)

자동 브라우저는 GitHub에 로그인되어 있지 않아 PR의 병합 버튼 영역과 로그 상세 화면을 보여 주지 않았다. CI 두 화면은 GitHub Actions의 실제 공개 화면이다. 마지막 이미지는 인증된 GitHub API 응답을 내보낸 JSON 파일을 로컬 브라우저에서 연 캡처다. GitHub PR 화면을 만들어 낸 이미지가 아니며, 이 구분을 제출 시 유지한다.

## 최종 확인

- 기록 커밋 `02d8381`의 [PR CI](https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52714267495)도 성공했다. Python 코드 변경 없이 문서와 화면 자료만 추가한 커밋에서도 CI가 실행됐다.
- PR #1을 `ca61659c47c4e5c6db6ba034d53ef9c58b0d1704`로 병합했다.
- 병합으로 발생한 [main push CI](https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52714442075)가 성공했고 테스트는 19 passed다. [실행 로그 발췌](github-main-ci-success.txt)를 보관했다.
- `git switch main`, `git pull --ff-only origin main`으로 로컬도 병합 커밋까지 동기화했다.
- 필수 1~3단계 완료 시점의 `app/` 코드는 최초 정상 커밋 `f7bffc3`와 동일했다. 임시 오류 주입을 남기지 않았다. 이후 심화 1의 개인정보 검증 추가는 [심화 기록](advanced-verification.md)에 별도로 설명한다.
- 병합 후의 이 사실 기록과 README 체크 완료는 별도 문서 PR로 반영한다.
