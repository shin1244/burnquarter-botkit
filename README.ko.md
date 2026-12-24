# Burn Quarter 봇 키트

[English](README.md) · [게임 하기](https://jg99917.itch.io/burn-quarter) · [Discord](https://discord.gg/ayJzfmtXJ) · [학습 리플레이](https://burn-quarter.duckdns.org/replays) · [게임 클라이언트](https://github.com/shin1244/project-w)

**파이썬으로 지휘관 봇을 만들어 내 컴퓨터에서 서버 AI와 겨룹니다.**

[Burn Quarter](https://jg99917.itch.io/burn-quarter)는 3대3 RTS×MOBA입니다. 팀마다 **지휘관** 한 명이 자원·건물·병력을 맡고 **파일럿** 두 명이 라인에서 싸웁니다. 봇은 지휘관 자리에 앉고, 파일럿은 AI가 맡습니다.

<p align="center">
  <img src="docs/images/commander.jpg" alt="사람 지휘관의 게임 화면. 가운데에 본진이 있고 크루들이 오른쪽 숲에서 나무를 벤다" width="100%">
</p>

- **사람과 같은 조건입니다.** 사람 지휘관과 같은 명령을 보내고, 우리 팀이 보는 것만 받습니다.
- **빠릅니다.** 연습 서버는 실제 경기 규칙 그대로 돌면서 봇을 기다려 주므로 한 판이 수십 초면 끝납니다.
- **가볍습니다.** Python 3.9 이상만 있으면 됩니다. 추가 패키지도 게임 설치도 필요 없습니다.

## 시작하기

1. [Releases](https://github.com/shin1244/burnquarter-botkit/releases)에서 내 운영체제(64비트 Windows·Linux)용 zip을 받아 풉니다.
2. 그 폴더에서 예제 봇을 돌립니다.

```bash
python play.py examples/basic_macro.py --games 3 --replay-dir replays
```

```text
  1판  BasicMacro (1팀) vs rule: win (winner 1, BASE_DESTROYED, 17:13)  [25.4초]
  ...
BasicMacro: 3승 0패 0무 / 3판 (승률 100%)
```

저장된 리플레이는 `tools/replay-viewer.html`을 브라우저로 열어 봅니다.

<p align="center">
  <img src="docs/images/bot-replay.gif" alt="예제 봇(파랑)이 규칙 봇(빨강)을 이기는 11분 24초 경기를 10초로 줄인 리플레이" width="560"><br>
  <sub>예제 봇(파랑)이 규칙 봇(빨강)의 본진을 부수기까지, 11분 경기를 10초로</sub>
</p>

## 첫 봇

`my_bot.py`로 저장하고 `python play.py my_bot.py`로 돌립니다.

```python
import burnquarter as bq
from burnquarter import BuildingType as B, UnitType as U


class MyBot(bq.Bot):
    def on_step(self):                       # 게임 0.2초마다
        hq = self.townhall
        if hq and hq.is_idle and len(self.workers) < 16 and self.can_train(U.CREW):
            self.train(hq, U.CREW)
        self.distribute_workers()            # 쉬는 크루가 나무를 캐게
        if len(self.workers) > 10:           # 병력은 크루가 변해서 나옴
            self.train_from(B.BARRACKS, U.RAMMER)
        if (self.can_build(B.BARRACKS) and not self.structures.of_type(B.BARRACKS)
                and self.already_pending(B.BARRACKS) == 0):
            self.build_near(B.BARRACKS)
        idle_army = self.army.filter(self.is_idle)
        if len(self.army) >= 10 and idle_army:
            self.attack_move(idle_army, *self.enemy_start_location)

    def on_end(self, result):
        print(result)
```

지금 상태는 `self.workers`, `self.wood`, `self.enemy_units`처럼 읽고, `self.train(...)`, `self.attack_move(...)`처럼 명령합니다. 비용과 시간은 서버가 알려 주는 값을 라이브러리가 씁니다. 이 봇은 아직 규칙 봇에게 집니다. 기름과 연구를 더해 이겨 보세요.

## 예제

| 파일 | 내용 |
|---|---|
| `examples/worker_rush.py` | 크루로 달려드는 가장 짧은 봇. 규칙 봇에게는 집니다. |
| `examples/basic_macro.py` | 자원·병력·연구·공격을 고루 하는 봇. 규칙 봇을 이깁니다. |
| `examples/learn_macro.py` | 강화 학습 봇. 추가 패키지가 필요 없습니다. |
| `examples/sb3_ppo.py` | Stable-Baselines3로 여러 판을 동시에 학습하는 봇. |

## 학습시키기

게임 1초마다 숫자 34개를 보고 행동 11개 중 하나를 고르는 Gymnasium 모양의 환경이 있습니다.

```python
env = bq.BurnQuarterEnv(team="alternate")
obs, info = env.reset()
obs, reward, terminated, truncated, info = env.step(action)   # info["action_mask"]
```

관측·행동·보상을 바꾸는 법까지 [docs/learning.md](docs/learning.md)에 있습니다.

## 문서

| 문서 | 내용 |
|---|---|
| [commands.md](docs/commands.md) | 보낼 수 있는 명령 전체 |
| [messages.md](docs/messages.md) | 받는 메시지와 맵 형식 |
| [learning.md](docs/learning.md) | 학습 환경 |
| [practice-server.md](docs/practice-server.md) | 연습 서버, 다른 언어로 봇 만들기 |

`play.py`의 모든 옵션은 `python play.py --help`로 봅니다.

## 0.1.0에서 올라올 때

게임 규칙과 통신 형식이 크게 바뀌어 **0.1.0 키트로 만든 봇은 새 서버에 접속할 수 없습니다.** 새 zip을 받고 다음을 고쳐 주세요.

- `magic_stones` → `ether`, `--heroes`·`heroes=` → `--pilots`·`pilots=`
- `BurnQuarterEnv`의 관측이 바뀌어 전에 학습한 가중치는 쓸 수 없습니다.
- 학습된 상대(`--opponent policy`)는 새 규칙으로 다시 학습하는 중이라 이번 zip에는 없습니다.

## 의견과 라이선스

필요한 관찰이나 명령이 없거나 버그를 찾으면 [이슈](https://github.com/shin1244/burnquarter-botkit/issues)나 [Discord](https://discord.gg/ayJzfmtXJ)로 알려 주세요. 봇끼리 겨루는 온라인 리그도 준비하고 있습니다.

코드와 문서는 [MIT 라이선스](LICENSE)입니다. `docs/images/`의 게임 이미지는 제외합니다. zip에 든 연습 서버, 맵, 리플레이 뷰어는 봇을 만드는 데 자유롭게 쓸 수 있지만 재배포와 역설계는 할 수 없습니다([TERMS.md](TERMS.md)).
