# 연습 서버

`server/burnquarter-server`(Windows는 `.exe`)는 실제 경기 서버와 같은 프로그램입니다. `-practice`로 실행하면 로비 없이 이 컴퓨터에서 한 판을 열고, 외부 봇이 지휘관 자리에 접속하며 나머지 다섯 자리(같은 편 파일럿 둘, 상대 지휘관과 파일럿 둘)는 서버 AI가 맡습니다. 규칙·시야·메시지·승패는 온라인 경기와 같습니다.

`play.py`와 `burnquarter.run_game()`이 서버를 알아서 띄우므로 보통은 이 문서를 볼 필요가 없습니다. 다른 언어로 봇을 만들거나 서버를 직접 띄워 디버깅할 때 보세요.

## 실행

```text
burnquarter-server -practice 1 -listen 127.0.0.1:7777 -map maps/test.json
```

| 인자 | 뜻 |
|---|---|
| `-practice 1` | 외부 봇이 앉을 지휘관 편. `2`, 또는 두 봇끼리 `1,2`. |
| `-listen 주소` | TCP 주소. `127.0.0.1:0`이면 빈 포트를 고릅니다. 기본 `:7777`(모든 주소). |
| `-map 경로` | 맵 파일. 봇이 읽는 파일과 같아야 합니다. |
| `-max-duration 30m` | **게임 시간** 제한. 넘으면 `MATCH_END 0 TIME_LIMIT`. 기본 2시간. |
| `-practice-realtime` | 실제 시간(초당 30틱)으로 진행. 기본은 lockstep. |
| `-rl-policy policies/commander.json` | AI 지휘관을 학습 정책으로. 없으면 규칙 봇(0.2.0 릴리스에는 정책이 없음). |
| `-rl-pilot-policy policies/pilot.json` | AI 파일럿(양 팀)을 학습 정책으로. 없으면 규칙 봇. |
| `-match-replay replays/a.json` | 끝나면 리플레이 저장. `.json`은 `tools/replay-viewer.html`에서 [파일 열기]로 봅니다(`.gz`로 끝나면 gzip). |
| `-load-timeout 90s` | 봇이 접속해 `LOADED`를 보낼 때까지 기다리는 실제 시간. 그때까지 아무 봇도 오지 않으면 서버가 끝나고, 봇 둘 중 하나만 왔으면 남은 자리는 AI가 맡고 시작합니다. |

준비가 되면 표준 출력에 `PRACTICE_READY 127.0.0.1:포트`를 찍습니다. 경기가 끝나면 `MATCH_RESULT {json}`(편별 레벨, 자리별 파일럿 처치·죽음)을 찍고, 봇이 나가면 종료합니다. 로그는 표준 오류로 나옵니다.

## 접속

1. TCP로 접속하면 `MAP 4 <sha256>`이 옵니다.
2. `MAP_READY <sha256> COMMANDER`를 보냅니다. 입장권은 필요 없고 비어 있는 첫 지휘관 자리에 앉습니다. 자리가 없거나 해시가 다르면 연결이 끊깁니다.
3. 스냅샷(`WORLD_READY`, `WELCOME …`, 정의, 유닛)을 받은 뒤 `LOADED`를 보냅니다.
4. `MATCH_START`가 오면 경기가 시작됩니다.
5. 끝나면 `MATCH_END`가 옵니다. `LEAVE`를 보내고 연결을 닫으세요.

연결이 끊기면 AI가 그 자리를 이어서 맡고, 같은 방법으로 다시 접속하면 자리를 돌려받습니다. 봇이 모두 끊긴 채 2분이 지나면 경기를 끝냅니다. `PING`은 아무 일도 하지 않는 명령입니다.

## lockstep과 STEP

기본 모드에서 서버는 **봇이 허락한 만큼만** 틱을 진행합니다.

```text
STEP n        # n틱(1~1800) 더 진행해도 된다
```

- `MATCH_START` 직후 세계는 틱 0에서 멈춰 있습니다. 첫 `STEP`부터 진행합니다(`MATCH_START` 전의 `STEP`은 무시).
- `STEP n`은 그 연결의 남은 틱에 n을 더합니다. 서버는 접속한 모든 봇의 남은 틱이 0보다 클 동안 틱을 쉬지 않고 계산하고, 틱마다 남은 틱을 1씩 줄입니다. 그래서 봇 둘(`-practice 1,2`)이면 느린 쪽에 맞춥니다.
- 봇은 보통 `TICK_END t`(t = 마지막으로 허락한 틱)를 받으면 상태를 보고 명령을 보낸 뒤 `STEP n`을 보냅니다. `STEP`보다 먼저 보낸 명령은 다음 틱부터 적용됩니다. 사람의 클라이언트가 보낸 명령과 같은 시점입니다.
- 계산이 오래 걸려도 틱을 놓치지 않습니다. 대신 연습 결과가 실시간 경기와 다를 수 있습니다: 실시간에서는 봇이 생각하는 동안에도 게임이 흐릅니다. 라이브러리 기본 `step_ticks = 6`(0.2초)은 사람보다 촘촘하지 않은 간격입니다.
- 빠르기: 초반 5분은 약 2초, 한 판 전체는 수 초에서 수십 초(봇 계산 시간 제외)입니다.
- `-practice-realtime`에서는 `STEP`을 받아도 아무 일도 하지 않으므로 같은 봇 코드가 두 모드에서 돕니다.

## 다른 언어로 만들기

TCP라 어떤 언어로도 됩니다. 보내는 명령도 받는 메시지도 [바이너리 패킷](messages.md#패킷)입니다. `burnquarter/schema.txt`가 모든 칸의 표이고, `burnquarter/wire.py`가 그 표를 읽어 바꾸는 예입니다. 최소 순서:

```text
← MAP 4 3f2a…            → MAP_READY 3f2a… COMMANDER
← … WELCOME 1 1 COMMANDER → LOADED
← MATCH_START             → (명령들) STEP 6
← … TICK_END 6            → (명령들) STEP 6
← … TICK_END 12           → …
← MATCH_END 2 BASE_DESTROYED 702  → LEAVE
```

메시지는 [messages.md](messages.md), 명령은 [commands.md](commands.md)에 있습니다. 상태를 모으는 방법은 `burnquarter/state.py`를 참고하세요.

## 리플레이

`play.py --replay-dir replays`나 `-match-replay replays/a.json`으로 저장한 리플레이는 `tools/replay-viewer.html`을 브라우저로 열고 [파일 열기]로 고릅니다. 양 팀 전체 지도, 유닛 위치, 팀별 경제 그래프를 0.5초 간격으로 보여 줍니다(봇이 경기 중에 받는 정보보다 많습니다).
