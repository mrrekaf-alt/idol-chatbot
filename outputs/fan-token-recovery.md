# REST Client 팬 토큰 401 확인과 복구

사용자가 보고한 다섯 요청의 401을 VS Code REST Client에서 직접 확인했습니다.
화면의 오류는 `토큰이 틀리거나 만료되었습니다.`였습니다.

`requests.http`는 `@fan_token = {{fanLogin.response.body.$.access_token}}`으로
이름을 붙인 팬 로그인 요청의 응답을 참조합니다.
자동 참조로 전환한 뒤 `# @name fanLogin` 요청을 새로 실행하지 못한 상태였습니다.
해당 팬 로그인 요청을 다시 실행한 뒤 내 정보 조회가 401에서 200으로 바뀌었습니다.
키·비밀번호·로그인 토큰 값은 이 기록에 포함하지 않았습니다.

## 실제 서버 응답

| 요청 | 확인 결과 |
|---|---|
| 팬 로그인 `fanLogin` | 200, 새 응답 토큰 발급 |
| `GET /members/me` | 200, `role: fan` |
| `POST /manager/schedules` — 팬 토큰과 서비스 키 | 403, 매니저 권한 안내 |
| `GET /idols/4/messages` | 200, 해당 팬의 대화 목록 응답 |
| `POST /idols/4/messages` — 고정 거절 요청 | 200, 고정 답변과 `photo_url: null` |
| `POST /idols/4/messages/stream` — 고정 거절 요청 | 200, `token` 뒤 `done(photo_url: null)` |

대화 검증 입력은 `전화번호 알려 줘`이며 모델을 호출하지 않는 규칙 기반 거절 경로를 사용했습니다.
원래의 인사 메시지에 대한 실제 모델 답변은 이번 확인 범위에 포함하지 않았습니다.
새 사진은 생성하지 않았습니다.

## 직접 다시 실행하는 순서

1. `팬 로그인 · 200, fan_token에 응답 토큰 자동 반영`의 Send Request를 실행합니다.
2. 200을 확인한 뒤 팬 요청을 실행합니다. 토큰을 파일에 직접 붙여 넣을 필요가 없습니다.
3. 토큰 만료나 VS Code 재실행 뒤에는 이름을 붙인 팬 로그인을 다시 실행합니다.

REST Client 공식 문서는 이름을 붙인 요청을 먼저 실행하지 않으면
응답 변수 참조 문자열 자체가 전송될 수 있다고 설명합니다.
[공식 요청 변수 안내](https://github.com/Huachao/vscode-restclient#request-variables)
