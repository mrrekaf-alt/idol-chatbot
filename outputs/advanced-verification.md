# 심화 1·2 실행 결과

## 심화 1 개인정보 차단

- 구현: `app/core/privacy.py`의 형식 검사와 `app/api/schemas.py`의 공통 `MessageRequest` 검증.
- JSON·SSE 두 API에서 개인정보 10종 × 2 API, 날짜·가격·짧은 예약번호·일반 대화 6종 × 2 API로 총 32개 테스트를 추가했다.
- 개인정보 입력은 422 JSON, 모델 호출 0회, 대화·메모·사진 예약 0건을 확인했다. 정상 입력은 200과 모델 호출·대화 저장을 확인했다.
- 기존 19개를 포함한 로컬 전체 결과는 51 passed였다. 린트·포맷·타입 검사도 통과했다.
- 개인정보 차단 조건을 잠시 제거하자 `test_private_messages_are_rejected_without_side_effects[mobile_hyphen-json]`이 기대 422 / 실제 200으로 실패했다. 조건을 복구하고 전체 51개가 다시 통과했다.
- [오류 주입 로그](privacy-mutation.txt), [정상 로그](privacy-tests.txt).
- [PR #3](https://github.com/mrrekaf-alt/idol-chatbot/pull/3)의 [CI](https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52716622874)는 51 passed로 성공했고 `7a526fa`로 병합했다. [CI 로그 발췌](github-privacy-ci.txt).
- [병합 후 main CI](https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52716863618)도 성공했다.

## 심화 2 사진 한도 경계값

main에서 `test/photo-quota` 브랜치를 만들어 JSON·SSE API 각각에서 다음 네 조건을 실제 서비스·그래프·사진 도구·SQLite로 확인했다. 사진 생성기만 임시 PNG를 쓰는 대체 함수다.

| 조건 | 준비 | 확인한 결과 |
|---|---|---|
| 세 번째 사진 | A의 오늘 사용량 2건을 서로 다른 아이돌로 준비 | 생성기 1회, URL·파일·기록 일치, 오늘 사용량 3건 |
| 네 번째 사진 | A의 오늘 사용량 3건을 전체 아이돌 합산으로 준비 | 생성기 0회, URL null, 한도와 내일 안내, 사용량 3건 유지 |
| 다른 팬 | 오늘 A가 3건 사용한 상태에서 B가 요청 | A는 3건, B는 새 사진과 사용량 1건 |
| 다음 날 | A의 2025-12-31 사용량 3건, 고정 현재 시각은 2026-01-01 KST | 어제 3건 유지, 오늘 사진과 사용량 1건 |

- [8개 경계값 테스트 로그](photo-quota-tests.txt).
- `reserve_photo()`의 `count >= 3`을 `count > 3`으로 바꾸자 JSON·SSE의 `fourth_photo` 두 테스트가 생성기 기대 0회 / 실제 1회로 실패했다. [오류 주입 로그](photo-quota-mutation.txt).
- 사진 한도 조건은 원래 `count >= 3`으로 복구했다. 한도 구현의 영구적인 변경은 없다.
- 처음 작성한 테스트에서 정상 한도 안내인 “오늘 사진 세 장은 다 보냈어”를 단어 하나로 성공 문구라고 판단하는 문제가 있었다. API 명세의 정상 한도 안내를 유지하고, URL·생성기 0회·파일 0개·DB 사용량 유지와 실제 Mock 성공 문구의 차이로 검증하도록 바로잡았다.

## 데이터와 정책 범위

테스트는 기존 `tmp_path` fixture, 고정 시각, 호출 횟수를 세는 모델을 재사용한다. 실제 이미지·Codex·외부 모델은 실행하지 않으며 실제 `idol.db`와 `photos/`도 테스트 대상으로 사용하지 않는다. 개인정보 형식 탐지는 실제 신원이나 번호의 유효성 확인이 아니며, 모든 난독화 입력을 식별하는 기능은 아니다.

## 최종 로컬 검사

- 린트 `All checks passed!`, 포맷 `43 files left unchanged`, 타입 `Success: no issues found in 34 source files`.
- 개인정보 조건과 사진 한도 조건을 모두 복구한 뒤 전체 테스트는 [59 passed](advanced-tests.txt)였다.
- 실제 `idol.db`는 49,152바이트, 수정 시각 2026-12-30 07:26:37 UTC로 유지됐다.
- 사진 한도 구현 파일 `app/db/photo_store.py`는 기존 main과 동일하다. 영구적인 앱 변경은 개인정보 형식 검사와 공통 스키마의 입력 검증이다.

## PR과 main 검증

- [심화 2 PR #4](https://github.com/mrrekaf-alt/idol-chatbot/pull/4)의 [CI](https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52717883844)는 네 검사와 테스트 59개가 모두 통과했다. [로그 발췌](github-advanced-ci.txt).
- PR #4를 `c10bcf5cc3929fd355207aeca78ded21b1dccbe6`로 main에 병합했다.
- 병합으로 발생한 [main push CI](https://github.com/mrrekaf-alt/idol-chatbot/actions/runs/52718221259)도 성공했다.
- API 포트에 진행 중인 연결이 없는 것을 확인하고, 이 프로젝트 경로의 기존 uvicorn 프로세스만 새 코드로 재시작했다. `/openapi.json`은 HTTP 200으로 응답했다. 이후에도 실제 DB의 크기·수정 시각은 동일했다.
- 완료 기록과 마지막 README 체크를 별도 문서 PR로 반영한다. 로컬 작업은 최종 main으로 동기화한다.
