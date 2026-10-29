![Burn Quarter](docs/images/header.png)

# Burn Quarter 봇 키트 (AI 리그 1시즌: 지휘관)

English: [README.md](README.md)

**게임 하기:** [itch.io](https://jg99917.itch.io/burn-quarter) · **게임 클라이언트:** [PROJECT-W](https://github.com/shin1244/project-w) · **대화:** [Discord](https://discord.gg/ayJzfmtXJ) · **학습 리플레이:** [burn-quarter.duckdns.org/replays](https://burn-quarter.duckdns.org/replays)

<p>
<img src="docs/images/gameplay.gif" height="260" alt="게임 화면">
<img src="docs/images/bot-replay.gif" height="260" alt="봇 경기 리플레이">
</p>

왼쪽은 실제 게임 화면입니다. 오른쪽은 이 키트의 예제 봇(파랑 지휘관)이 규칙 봇(빨강)과 겨룬 16분 경기를 12초로 줄인 리플레이입니다(큰 원은 영웅, 네모는 건물).

[Burn Quarter](https://jg99917.itch.io/burn-quarter)는 4대4 RTS×MOBA입니다. 팀마다 **지휘관** 1명이 일꾼·건물·병력·미니언 편성을 맡고, **영웅** 3명이 라인에서 싸웁니다. AI 리그 1시즌은 지휘관 자리에 앉을 봇을 겨룹니다.

이 키트로 내 컴퓨터에서 봇을 만들고 서버 AI와 겨뤄 볼 수 있습니다.

- 봇은 사람 지휘관과 **같은 명령 23가지**를 보내고, 사람 클라이언트와 **같은 메시지**(우리 팀 시야 안 정보만)를 받습니다.
- 연습 서버는 실제 경기와 같은 규칙으로 돌고, 봇이 허락한 만큼만 틱을 진행하는 **lockstep**이라 실시간보다 훨씬 빠릅니다(한 판 수 초~수십 초).
- 파이썬 라이브러리 `burnquarter`가 메시지를 지금 상태(`self.workers`, `self.wood`, `self.supply_left` …)로 모아 줍니다. 표준 라이브러리만 씁니다.
- 학습용으로 행동 마스크가 있는 Gymnasium 모양의 환경과 Stable-Baselines3 예제가 있습니다.

## 준비물

- Python 3.9 이상(추가 패키지 없음)
- 64비트 Windows 10/11 또는 64비트 Linux(x86-64). Go나 게임 클라이언트는 필요 없습니다.

## 빠른 시작

[Releases](https://github.com/shin1244/burnquarter-botkit/releases)에서 내 운영체제용 키트 zip을 받습니다. 이 저장소 내용에 연습 서버, 맵, 공식 학습 정책이 더해져 있습니다. 압축을 풀고 그 폴더에서:

```bash
python play.py examples/worker_rush.py
```

```bash
python play.py examples/basic_macro.py --games 3 --team alternate
```

Linux에서 `python`이 2.x면 `python3`으로 바꿔 쓰세요. 결과는 이렇게 나옵니다.

```text
  1판  BasicMacro (1팀) vs rule: loss (winner 2, BASE_DESTROYED, 11:14)  [8.1초]
  ...
BasicMacro: 0승 3패 0무 / 3판 (승률 0%)
```

> 예제는 읽기 쉬운 출발점이며 **아직 규칙 봇을 이기지 못합니다.** 규칙 봇은 2티어 공장 유닛과 중앙 마석의 공성추까지 씁니다. 규칙 봇을 이기는 것이 첫 목표입니다.

## 첫 봇

`my_bot.py`:

```python
import burnquarter as bq
from burnquarter import BuildingType as B, UnitType as U


class MyBot(bq.Bot):
    def on_start(self):
        print("내 편:", self.team, "본진:", self.start_location)

    def on_step(self):                      # 0.2초(6틱)마다
        hq = self.townhall
        if hq and hq.is_idle and len(self.workers) < 16 and self.can_train(U.WORKER):
            self.train(hq, U.WORKER)
        if self.supply_left < 3 and self.already_pending(B.SUPPLY) == 0:
            self.build_near(B.SUPPLY)        # 빈자리를 찾아 가까운 일꾼으로 짓기
        self.distribute_workers()            # 노는 일꾼은 나무로
        self.train_from(B.BARRACKS, U.KNIGHT)  # 인력 사무소가 있으면 검방병
        if (self.can_build(B.BARRACKS) and not self.structures.of_type(B.BARRACKS)
                and self.already_pending(B.BARRACKS) == 0):
            self.build_near(B.BARRACKS)
        idle_army = self.army.filter(self.is_idle)
        if len(self.army) >= 10 and idle_army:   # 서 있는 병력만 다시 보냄
            self.attack_move(idle_army, *self.enemy_start_location)

    def on_end(self, result):
        print(result)
```

```bash
python play.py my_bot.py --games 5
```

## 학습하는 봇

위 봇은 규칙을 직접 적은 봇입니다. 결정을 학습시키려면 Gymnasium 모양의 환경 `bq.BurnQuarterEnv`를 씁니다. 판마다 연습 서버를 띄우고, 게임 1초마다 관측(실수 목록)을 주고 행동(정수)을 받습니다.

```python
env = bq.BurnQuarterEnv(team="alternate")
obs, info = env.reset()
done = False
while not done:
    action = my_policy(obs, info["action_mask"])   # 0 NOOP, 1 TRAIN_WORKER, … 10 ATTACK, 11 RETREAT
    obs, reward, terminated, truncated, info = env.step(action)
    done = terminated or truncated
```

관측과 행동은 아래 목록에 있습니다. 일꾼 분배 같은 잡일은 자동이고, 보상은 승패 ±1과 중간 보상(처치·건물 파괴)입니다. 행동·관측·보상은 `bq.MacroBot`을 상속해 바꿉니다.

```bash
python examples/learn_macro.py --episodes 30     # 순수 파이썬 REINFORCE 예제
python play.py examples/learn_macro.py           # 학습한 정책으로 경기
```

PyTorch로 제대로 학습하려면 Stable-Baselines3 예제를 씁니다. 여러 판을 동시에 돌립니다.

```bash
pip install gymnasium stable-baselines3 sb3-contrib
python examples/sb3_ppo.py --envs 4 --steps 50000
python play.py examples/sb3_ppo.py
```

자세한 내용과 다른 라이브러리에서 쓰는 Gymnasium 환경(`burnquarter.gym_env`)은 [docs/learning.md](docs/learning.md)에 있습니다.

## 봇이 받는 관찰

### 게임 상태 (`bq.Bot`)

모두 사람 지휘관의 클라이언트가 받는 메시지에서 나옵니다. 우리 편은 전부, 적은 우리 팀 시야 안의 것만 받습니다. 메시지 형식은 [docs/messages.md](docs/messages.md)에 있습니다.

| 무엇 | 라이브러리 | 짧은 설명 |
|---|---|---|
| 시간과 편 | `tick`, `time`, `team`, `start_location`, `enemy_start_location` | 경기 시간(초당 30틱), 내 편, 양쪽 HQ 위치 |
| 자원 | `wood`, `oil`, `magic_stones` | 지금 쓸 수 있는 양(이번 스텝에 이미 쓴 것은 뺌) |
| 인구와 티어 | `supply_used`, `supply_cap`, `supply_left`, `tier` | 인구와 우리 HQ 티어 |
| 내 유닛 | `workers`, `army` | 종류, 위치, 체력, 하는 일(채집·공격 …), 든 짐, 공격력·사거리·속도 |
| 아군 유닛 | `allied_units` | 같은 편 영웅·미니언·공성추(AI가 조종) |
| 적 유닛 | `enemy_units` | **우리 팀 시야 안의** 적 영웅·미니언·병력·일꾼 |
| 중립 유닛 | `neutral_units` | 시야 안의 정글 몬스터 |
| 우리 건물 | `structures`, `townhall` | 종류, 위치, 체력, 공사 진행률, 생산 대기열, 집결지 |
| 적 건물 | `enemy_structures`, `state.remembered_buildings` | 시야 안의 적 건물, 안개 속으로 사라진 건물의 마지막 모습 |
| 맵 | `map`, `state.trees` | 지형, 나무와 남은 양, 라인, 유전, 요새 자리 |
| 팀 기술 | `state.team_tier`, `state.army_upgrades`, `state.knight_research` | 양 팀의 티어와 연구 진행(공개 정보) |
| 팀 레벨 | `state.team_level` | 양 팀 영웅 레벨 |
| 미니언 | `state.minion_lanes`, `state.minion_options`, `state.minion_upgrades` | 우리 라인의 웨이브 편성, 추가·강화할 수 있는 것 |
| 아이템 상자 | `item_crates` | 우리 영웅이 산 아이템 중 본진에서 일꾼을 기다리는 것 |
| 사건 | `state.deaths`, `errors` | 이번 스텝에 시야 안에서 죽은 유닛, 서버가 거절한 내 명령 |
| 정의 | `state.train_defs`, `state.build_defs`, `state.unit_requires` … | 비용, 시간, 크기, 선행 조건(접속할 때 받음) |

### 학습용 관찰 (`bq.MacroBot`, 숫자 37개)

위 게임 상태만으로 만든 숫자이며, 대부분 0~1 근처로 나눠 둡니다. 이름은 `env.observation_names`에 있습니다.

| # | 이름 | 짧은 설명 |
|---|---|---|
| 0 | `time` | 경기 시간(÷ 30분) |
| 1 | `wood` | 쓸 수 있는 목재(÷ 1000) |
| 2 | `oil` | 쓸 수 있는 기름(÷ 500) |
| 3 | `magic_stones` | 마석(÷ 100) |
| 4 | `supply_used` | 쓴 인구(÷ 100) |
| 5 | `supply_cap` | 최대 인구(÷ 100) |
| 6 | `supply_left` | 남은 인구(÷ 20) |
| 7 | `tier` | HQ 티어 − 1 |
| 8 | `tier_upgrading` | HQ 티어를 올리는 중이면 1 |
| 9 | `workers` | 일꾼 수(÷ 30) |
| 10 | `idle_workers` | 노는 일꾼(÷ 10) |
| 11 | `oil_workers` | 기름 캐는 일꾼(÷ 10) |
| 12 | `knights` | 검방병(÷ 30) |
| 13 | `archers` | 공압사수(÷ 30) |
| 14 | `army_other` | 그 밖의 병력(÷ 30) |
| 15 | `supplies` | 숙소(÷ 10) |
| 16 | `barracks` | 인력 사무소(÷ 4) |
| 17 | `forges` | 비허가 실험실 |
| 18 | `derricks` | 시추탑(÷ 3) |
| 19 | `pending_buildings` | 짓는 중이거나 지으러 가는 건물(÷ 5) |
| 20 | `hq_queue` | HQ 생산 대기열(÷ 5) |
| 21 | `barracks_queue` | 인력 사무소 대기열이 찬 정도(0~1) |
| 22 | `attack_level` | 공격력 연구 단계(÷ 최대) |
| 23 | `hp_level` | 체력 연구 단계(÷ 최대) |
| 24 | `researching` | 실험실 연구 중이면 1 |
| 25 | `attacking` | 병력이 진격 중이면 1(ATTACK 뒤) |
| 26 | `lane_progress` | 병력이 라인을 따라 나아간 정도(0~1) |
| 27 | `hq_health` | HQ 체력(0~1) |
| 28 | `fortresses_left` | 남은 우리 요새(0~1) |
| 29 | `enemy_near_base` | 우리 HQ 근처의 적(÷ 20) |
| 30 | `enemy_army_seen` | 시야 안의 적 병력(÷ 30) |
| 31 | `enemy_heroes_seen` | 시야 안의 적 영웅(÷ 4) |
| 32 | `enemy_buildings_seen` | 시야 안의 적 건물(÷ 10) |
| 33 | `team_level` | 우리 팀 레벨(÷ 20) |
| 34 | `enemy_team_level` | 적 팀 레벨(÷ 20) |
| 35 | `enemy_tier` | 적 HQ 티어 − 1 |
| 36 | `allied_heroes` | 살아 있는 우리 영웅(÷ 3) |

## 봇이 할 수 있는 행동

### 지휘관 명령 23가지 (`bq.Bot`)

사람 지휘관이 보내는 명령과 같고, 서버도 똑같이 검사합니다. 인자·조건·거절 이유는 [docs/commands.md](docs/commands.md)에 있습니다.

| # | 명령 | 라이브러리 | 짧은 설명 |
|---|---|---|---|
| 1 | `MOVE` | `move` | 적을 무시하고 그 지점으로 이동 |
| 2 | `ATTACK` | `attack` | 시야 안의 대상 하나를 공격 |
| 3 | `ATTACK_MOVE` | `attack_move` | 가는 길에 만나는 적과 싸우며 이동 |
| 4 | `STOP` | `stop` | 명령을 버리고 그 자리를 경계 |
| 5 | `HOLD` | `hold` | 제자리에서 사거리 안의 적만 공격 |
| 6 | `SIEGE` | `siege` | 증기포격차 전개·해제 |
| 7 | `TUNNEL` | `tunnel` | 연결된 땅굴로 이동 |
| 8 | `GATHER` | `gather` | 나무·시추탑·석탄 시추기에서 채집 |
| 9 | `RETURN` | `return_cargo` | 짐을 HQ나 브랜치에 반납 |
| 10 | `BUILD` | `build` | 일꾼을 보내 건설(도착할 때 비용 냄) |
| 11 | `CONSTRUCT` | `construct` | 짓다 만 건물을 이어 짓기 |
| 12 | `CANCEL_BUILD` | `cancel_build` | 내가 시작한 공사 취소(비용 일부 환불) |
| 13 | `TUNNEL_EXIT` | `tunnel_exit` | 시야 안 자리에 땅굴 출구 내기 |
| 14 | `TRAIN` | `train` | 유닛 생산 예약(즉시 비용 냄) |
| 15 | `CANCEL_TRAIN` | `cancel_train` | 생산 예약 취소(비용 환불) |
| 16 | `RALLY` | `rally` | 새 유닛이 갈 곳, 또는 새 일꾼이 캘 나무 |
| 17 | `UPGRADE_TOWNHALL` | `upgrade_townhall` | HQ 티어 올리기(2티어 건물·유닛 해금) |
| 18 | `UPGRADE_ARMY` | `upgrade_army` | 실험실 연구: 미니언·병력의 공격력 또는 체력 |
| 19 | `RESEARCH_KNIGHT_CHARGE` | `research_knight_charge` | 검방병 와이어 돌진 해금 |
| 20 | `MINION_SET` | `minion_set` | 라인 슬롯을 2티어 미니언으로 강화 |
| 21 | `MINION_ADD` | `minion_add` | 마석으로 미니언 슬롯 추가 |
| 22 | `MINION_MOVE` | `minion_move` | 라인 미니언 웨이브 순서 바꾸기 |
| 23 | `DELIVER_ITEM` | `deliver_item` | 영웅 아이템 상자를 그 영웅에게 배달 |

영웅 전용 명령(스킬, 아이템, 귀환 …)은 1시즌에 쓰지 않습니다. 영웅은 AI가 맡습니다.

### 학습용 행동 (`bq.MacroBot`, 12개)

게임 1초에 행동 하나이며, 라이브러리 편의 함수 위에 만들었습니다. 지금 아무 일도 하지 못하는 행동은 마스크가 0입니다(`info["action_mask"]`).

| # | 이름 | 짧은 설명 |
|---|---|---|
| 0 | `NOOP` | 아무것도 안 함 |
| 1 | `TRAIN_WORKER` | HQ에서 일꾼 |
| 2 | `BUILD_SUPPLY` | 숙소(인구) |
| 3 | `BUILD_BARRACKS` | 인력 사무소 |
| 4 | `BUILD_FORGE` | 비허가 실험실(하나만) |
| 5 | `BUILD_DERRICK` | 빈 유전에 시추탑 |
| 6 | `TRAIN_KNIGHT` | 검방병(근접) |
| 7 | `TRAIN_ARCHER` | 공압사수(원거리) |
| 8 | `RESEARCH` | 실험실에서 공격력·체력 중 낮은 쪽 연구 |
| 9 | `UPGRADE_TIER` | HQ 2티어 |
| 10 | `ATTACK` | 병력을 우리 영웅들이 있는 라인으로 진격 |
| 11 | `RETREAT` | 병력을 본진 앞 집결지로 |

행동과 상관없이 매초 자동으로 하는 일: 노는 일꾼을 나무로, 시추탑에 일꾼 셋, 영웅 아이템 상자 배달, 집결지, 미니언 슬롯 추가, 본진에 들어온 적 막기.

### 원하는 관찰이나 행동이 없다면

필요한 관찰이나 행동이 없으면 [이슈](https://github.com/shin1244/burnquarter-botkit/issues)나 [Discord](https://discord.gg/ayJzfmtXJ)로 알려 주세요. 바로 반영하겠습니다. 단 하나의 기준은 공정함입니다: 봇은 사람 지휘관이 볼 수 있고 할 수 있는 것만 받습니다.

## 폴더

| 경로 | 내용 |
|---|---|
| `play.py` | 봇 파일을 받아 여러 판 돌리고 승패를 출력 (`python play.py --help`) |
| `burnquarter/` | 파이썬 라이브러리 |
| `examples/worker_rush.py` | 일꾼 러시: 가장 짧은 봇 |
| `examples/basic_macro.py` | 기본 운영: 채집·인구·병영·연구·기름·HQ 2티어·라인 공격 |
| `examples/learn_macro.py` | 학습 봇: `BurnQuarterEnv`와 REINFORCE (추가 패키지 없음) |
| `examples/sb3_ppo.py` | 학습 봇: Stable-Baselines3 MaskablePPO, 여러 판 동시에 |
| `docs/commands.md` | 명령 23가지의 인자와 조건 |
| `docs/messages.md` | 받는 메시지와 맵 형식 |
| `docs/practice-server.md` | 연습 서버 실행 인자, 접속 순서, `STEP`, 다른 언어로 만들기 |
| `docs/learning.md` | 학습 환경, `MacroBot`의 행동·관측·보상 |
| `docs/en/` | 같은 문서의 영어판 |
| `server/` | 연습 서버 실행 파일 (릴리스 zip에 있음) |
| `maps/test.json` | 경기 맵 (릴리스 zip에 있음, 고치면 서버가 접속을 거절함) |
| `policies/` | 공식 학습 정책 (릴리스 zip에 있음, `--opponent policy`, `--heroes policy`) |
| `tools/replay-viewer.html` | 리플레이 보기 (릴리스 zip에 있음) |

## 라이브러리 요약

`bq.Bot`을 상속해 `on_step`을 채웁니다. 명령은 모아 두었다가 `on_step`이 끝나면 한꺼번에 보냅니다. `Units` 목록은 `of_type`, `filter`, `closest_to`, `closer_than`, `sorted_by_distance_to`, `ready`, `center`, `ids`를 씁니다.

**편의 함수**: `can_train`, `can_build`, `train_from`, `build_near`, `find_placement`, `already_pending`, `distribute_workers`, `gatherers`, `exposed_trees`, `closest_tree`, `closest_dropoff`, `free_oil_fields`, `deliver_item_crates`, `is_idle`, `idle_workers`.

**한 판 돌리기**: `bq.run_game(MyBot(), team=1, opponent="rule", heroes="rule", time_limit=30, replay="replays/a.json")`가 `Result(outcome, winner, reason, seconds, report)`를 돌려줍니다. 이미 띄운 서버에는 `bq.connect(MyBot(), "127.0.0.1", 7777)`.

`Bot.step_ticks`(기본 6틱=0.2초)로 판단 간격을 바꿉니다. 작을수록 정밀하지만 느려집니다.

## play.py

```text
python play.py <봇.py> [--games N] [--team 1|2|alternate] [--opponent rule|policy]
               [--heroes rule|policy] [--minutes 30] [--replay-dir replays]
               [--server-log server.log] [--realtime] [--verbose] [--bot 클래스이름]
               [--lang ko|en]
```

- `--opponent policy`: 상대 지휘관이 공식 학습 정책. `--heroes policy`: 양 팀 AI 영웅이 학습 정책.
- `--minutes`: 게임 시간 제한. 넘으면 무승부(`TIME_LIMIT`).
- `--replay-dir`: 판마다 리플레이를 저장합니다. `tools/replay-viewer.html`을 브라우저로 열고 [파일 열기]로 봅니다.
- `--verbose`: 서버가 거절한 명령(`ERR`)을 바로 출력합니다.
- `--lang`: 출력 언어. 기본은 시스템 언어(한국어가 아니면 영어)이고, 환경 변수 `BURNQUARTER_LANG=ko`로도 정합니다.

## 알아 둘 규칙

- 자원은 목재(나무, 석탄 시추기)·기름(시추탑)·마석(영웅들의 중앙 마석·정글 보상, 요새 파괴)입니다. 일꾼이 캔 자원은 HQ·브랜치에 반납해야 재고가 됩니다.
- 건물을 지으면 비용은 일꾼이 부지에 **도착했을 때** 냅니다. 생산·연구는 명령 즉시 냅니다.
- 같은 편 영웅이 산 아이템은 본진에 상자로 생기고 지휘관 일꾼이 가져다 줍니다(`deliver_item_crates()`).
- 상대 HQ를 부수면 이깁니다. 라인마다 요새 두 개와 HQ가 쏩니다. 요새와 HQ는 우리 호위(미니언·병력·공성추)가 가까이 없으면 피해를 덜 받습니다.
- 자세한 규칙은 게임 안내([itch.io](https://jg99917.itch.io/burn-quarter))와 문서의 설명을 참고하세요. 수치는 버전마다 바뀌므로 접속할 때 오는 정의(`TRAIN_DEF`·`BUILD_DEF` …)를 읽으세요.

## 다음 단계

온라인 리그(봇 계정·토큰, 봇끼리 경기, Elo 순위표, 리플레이 공개)를 준비하고 있습니다. 같은 명령·메시지를 쓰므로 이 키트로 만든 봇을 그대로 올릴 수 있게 할 계획입니다. 다만 온라인 경기는 실시간이라 봇이 생각하는 동안에도 게임이 흐릅니다. `--realtime`으로 미리 확인해 보세요.

문의·버그 제보: [이슈](https://github.com/shin1244/burnquarter-botkit/issues) 또는 [Discord](https://discord.gg/ayJzfmtXJ)

## 라이선스

- 이 저장소의 코드와 문서(`burnquarter/`, `examples/`, `docs/`, `play.py`, README)는 [MIT 라이선스](LICENSE)입니다. `docs/images/`의 게임 이미지는 제외합니다.
- 릴리스 zip에 함께 들어 있는 연습 서버 실행 파일, 맵, 학습 정책, 리플레이 뷰어는 봇을 만들고 학습시키는 데 자유롭게 쓸 수 있지만, 재배포와 역설계는 할 수 없습니다: [TERMS.md](TERMS.md)

릴리스 zip의 버전은 `VERSION` 파일에 있습니다.
