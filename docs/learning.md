# 학습하는 봇

봇은 두 가지로 만들 수 있습니다.

- **규칙 봇**: `bq.Bot`을 상속해 `on_step`에 규칙을 직접 적습니다(`examples/basic_macro.py`).
- **학습 봇**: 결정을 학습 코드에 맡깁니다. 이 문서의 `BurnQuarterEnv`와 `MacroBot`이 그 틀입니다.

둘은 섞을 수 있습니다. 크루 분배처럼 정답이 뻔한 일은 규칙으로 두고, 언제 공격할지·무엇을 생산할지만 학습시키는 식입니다. `MacroBot`도 그렇게 되어 있습니다.

## 학습 환경 `BurnQuarterEnv`

Gymnasium과 같은 모양의 환경입니다. 추가 패키지 없이 씁니다(관측은 실수 목록, 행동은 정수).

```python
import burnquarter as bq

env = bq.BurnQuarterEnv(team="alternate", opponent="rule", time_limit=20)
obs, info = env.reset()                  # 연습 서버를 띄우고 첫 결정까지 진행
done = False
while not done:
    action = my_policy(obs, info["action_mask"])
    obs, reward, terminated, truncated, info = env.step(action)
    done = terminated or truncated
print(info["result"])                    # win (winner 1, BASE_DESTROYED, 14:02)
env.close()
```

- `reset()`은 판마다 새 연습 서버를 띄웁니다. 진행 중인 판이 있으면 끝냅니다. 서버에 시드 옵션이 없어 `seed` 인자는 무시하며, 판마다 결과가 다릅니다.
- **결정 1번 = 게임 1초**(`MacroBot.step_ticks = 30`). 15분 경기면 결정이 약 900번이고, 한 판에 실제 시간 10초 안팎이 걸립니다.
- `step()`은 `(관측, 보상, terminated, truncated, info)`를 돌려줍니다. 승패나 무승부로 끝나면 `terminated`, 시간 제한(`time_limit`, 게임 분)에 걸리면 `truncated`입니다. 끝난 뒤에는 `reset()`을 다시 부릅니다.
- `info["action_mask"]`: 지금 의미 있는 행동은 1, 아니면 0. 마스크가 0인 행동을 골라도 아무 일도 하지 않으므로(NOOP과 같음) 마스크를 쓰지 않는 라이브러리에서도 돌아갑니다.
- `info["result"]`: 끝난 판의 `Result`(`outcome`이 `win`·`loss`·`draw`·`timeout`·`error`).
- 인자: `bot_class`(MacroBot 상속 클래스), `team`(1·2·`"alternate"`), `opponent`·`pilots`(`"rule"`·`"policy"`), `time_limit`, `shaping`(중간 보상 가중치, 0이면 승패만), `replay_dir`, `timeout`.
- `env.action_names`, `env.observation_names`, `env.n_actions`, `env.n_observations`로 크기와 이름을 읽습니다.

## `MacroBot`: 행동·관측·보상

지휘관 명령은 유닛 ID와 좌표를 받아서 그대로는 배우기 어렵습니다. `MacroBot`은 라이브러리의 편의 함수 위에 고른 행동 몇 개를 얹은 지휘관 봇입니다.

### 행동 (`MacroBot.ACTIONS`)

| 번호 | 이름 | 하는 일 |
|---|---|---|
| 0 | `NOOP` | 아무것도 안 함 |
| 1 | `TRAIN_CREW` | HQ에서 크루 |
| 2 | `BUILD_BARRACKS` | 격납고 |
| 3 | `BUILD_FORGE` | 병기연구소(하나만) |
| 4 | `BUILD_DERRICK` | 빈 유전에 시추탑 |
| 5 | `TRAIN_RAMMER` | 램머 |
| 6 | `TRAIN_NAILER` | 타카 |
| 7 | `RESEARCH` | 병기연구소에서 공격력·체력 중 낮은 쪽 연구 |
| 8 | `UPGRADE_TIER` | HQ 2티어 |
| 9 | `ATTACK` | 병력을 우리 파일럿들이 있는 라인으로 진격시킴 |
| 10 | `RETREAT` | 병력을 본진 앞 집결지로 |

`ATTACK`과 `RETREAT`은 둘 중 하나를 고른 뒤 `ARMY_ORDER_SECONDS`(게임 초) 동안 마스크가 0입니다. 1초마다 번갈아 골라 병력이 제자리걸음하는 일을 막습니다.

### 자동 처리 (`MacroBot.autopilot`)

결정과 상관없이 매번 합니다: 채집 구역 넓히기, 시추탑에 크루 셋, 크루가 넉넉하면 에테르 채취, 파일럿 아이템 상자 배달, 격납고 집결지, 에테르로 기어 슬롯 추가, 본진에 들어온 적 막기, 진격 중이면 라인 경유지를 따라 전진.

### 관측 (`MacroBot.OBSERVATIONS`, 34개)

봇이 받는 정보만으로 만든 숫자이며 대부분 0~1 근처로 나눠 둡니다.

| 이름 | 설명 |
|---|---|
| `time` | 경기 시간(÷ 30분) |
| `wood`, `oil`, `ether` | 쓸 수 있는 목재(÷ 1000)·기름(÷ 500)·에테르(÷ 100) |
| `free_workers` | 헤비로 바꿀 수 있는 크루(÷ 30) |
| `tier`, `tier_upgrading` | HQ 티어 − 1, 올리는 중이면 1 |
| `workers`, `idle_workers`, `oil_workers` | 크루(÷ 30), 노는 크루(÷ 10), 시추탑 크루(÷ 10) |
| `rammers`, `nailers`, `army_other` | 헤비 종류별 수(÷ 30) |
| `barracks`, `forges`, `derricks` | 격납고(÷ 4), 병기연구소, 시추탑(÷ 3) |
| `pending_buildings` | 짓는 중이거나 지으러 가는 건물(÷ 5) |
| `hq_queue`, `barracks_queue` | HQ 대기열(÷ 5), 격납고 대기열이 찬 정도 |
| `attack_level`, `hp_level`, `researching` | 연구 단계(÷ 최대), 연구 중이면 1 |
| `attacking`, `lane_progress` | 병력이 진격 중이면 1, 라인을 따라 나아간 정도 |
| `hq_health`, `fortresses_left` | HQ 체력, 남은 우리 요새(0~1) |
| `enemy_near_base` | 우리 HQ 근처의 적(÷ 20) |
| `enemy_army_seen`, `enemy_pilots_seen`, `enemy_buildings_seen` | 시야 안의 적 병력(÷ 30)·파일럿(÷ 2)·건물(÷ 10) |
| `team_level`, `enemy_team_level`, `enemy_tier` | 양 팀 레벨(÷ 20), 적 HQ 티어 − 1 |
| `allied_pilots` | 살아 있는 우리 파일럿(÷ 2) |

이 순서대로 들어 있고 `env.observation_names`에서도 읽을 수 있습니다. 0.2.0에서 옛 이름(`magic_stones`, `knights`, `archers`, `*_heroes`)을 바꿨으므로 0.1.0에서 학습한 가중치는 쓸 수 없습니다.

### 보상 (`MacroBot.reward`)

- 경기가 끝나면 이기면 +1, 지면 -1(무승부·시간 제한은 0).
- 결정마다 중간 보상(`shaping` 배): 우리 시야에서 죽은 적 유닛은 +, 우리 편 유닛은 -(`REWARD_UNIT`), 부서진 적 건물은 +, 우리 건물은 -(`REWARD_BUILDING`, 요새와 HQ는 `REWARD_FORTRESS`).
- 중간 보상에는 같은 편 AI 파일럿의 활약도 섞입니다. 승패만으로는 신호가 너무 드물어서 넣었지만, 이것만 잘 받는 봇이 이기는 봇은 아닐 수 있습니다.

## 예제: `examples/learn_macro.py`

순수 파이썬으로 쓴 가장 작은 학습 루프입니다. 선형 소프트맥스 정책을 REINFORCE로 학습합니다.

```bash
python examples/learn_macro.py --episodes 30
```

```text
   1판  loss (winner 2, BASE_DESTROYED, 13:16)  보상 -2.39  최근 10판 평균 -2.39  결정 797 (ATTACK 84, RETREAT 82, TRAIN_CREW 45)  [9.0초]
```

- 판마다 가중치를 `examples/learn_macro.json`에 저장하고, 다시 실행하면 이어서 학습합니다(`--fresh`는 처음부터).
- 괄호 안은 그 판에서 많이 고른 행동입니다. 학습이 진행되며 바뀌는지 보세요.
- 학습한 정책으로 경기만 하려면:

```bash
python play.py examples/learn_macro.py --games 5
```

이 예제는 루프를 보여 주려는 것이며 **수십 판으로는 규칙 봇을 이기지 못합니다.** 무작위에 가까운 정책도 같은 편 AI 파일럿 덕분에 가끔 이기므로, 몇 판의 승패로 판단하지 말고 많은 판의 평균을 보세요.

## 바꾸기

`MacroBot`을 상속해서 고칩니다.

```python
class MyMacro(bq.MacroBot):
    ACTIONS = bq.MacroBot.ACTIONS + ("BUILD_WORKSHOP",)

    def ok_build_workshop(self):          # 지금 의미가 있는지 (마스크)
        return self.can_build(bq.BuildingType.WORKSHOP) and self.already_pending(bq.BuildingType.WORKSHOP) == 0

    def do_build_workshop(self):          # 실제로 할 일
        self.build_near(bq.BuildingType.WORKSHOP)

env = bq.BurnQuarterEnv(MyMacro)
```

- **행동 추가**: `ACTIONS`에 이름을 더하고 `ok_<이름 소문자>`와 `do_<이름 소문자>`를 만듭니다.
- **관측 추가**: `OBSERVATIONS`에 이름을 더하고 `observe()`를 고쳐 같은 순서로 값을 돌려줍니다.
- **보상**: `reward()`를 고치거나 `REWARD_*` 값을 바꿉니다.
- **결정 간격**: `step_ticks`.
- **자동 처리**: `autopilot()`이나 `move_army()`를 고칩니다. 아예 병력 조종을 학습시킬 수도 있습니다.
- 이름이나 순서가 바뀌면 예전에 학습한 가중치는 맞지 않습니다. 예제는 저장할 때 이름을 함께 적고, 다르면 불러오기를 거절합니다.

## Stable-Baselines3로 학습하기

PyTorch 기반 강화학습 라이브러리 Stable-Baselines3를 쓰면 여러 판을 동시에 돌리며 PPO로 학습할 수 있습니다. 패키지를 한 번 설치합니다(인터넷 필요, 이후는 오프라인).

```bash
pip install gymnasium stable-baselines3 sb3-contrib
```

```bash
python examples/sb3_ppo.py --envs 4 --steps 50000     # 경기 4개를 동시에 돌리며 학습, examples/sb3_ppo.zip에 저장
python play.py examples/sb3_ppo.py --games 5          # 학습한 모델로 경기
```

```text
[   1202걸음] timeout (winner 0, TIME_LIMIT, 10:00)  최근 1판 0승
[   2310걸음] loss (winner 2, BASE_DESTROYED, 9:13)  최근 3판 0승
```

- 한 걸음은 결정 한 번(게임 1초)입니다. 경기가 끝날 때마다 결과와 최근 20판 승수를 찍습니다.
- `--envs`만큼 연습 서버가 동시에 뜹니다. CPU 코어 수만큼이 출발점입니다. 이 PC(8코어)에서 `--envs 2`로 3,000걸음에 35초 걸렸습니다.
- 행동 마스크를 쓰는 `MaskablePPO`라 지금 할 수 없는 행동은 고르지 않습니다.
- 다시 실행하면 저장된 모델에서 이어서 학습합니다(`--fresh`는 처음부터).
- 수만 걸음으로는 루프가 도는 것을 볼 수 있을 뿐이며, 규칙 봇을 이기려면 훨씬 많은 학습과 자기 행동·관측·보상 설계가 필요할 것입니다.

다른 라이브러리에서는 `burnquarter.gym_env.BurnQuarterGym`을 씁니다. `gymnasium.Env`이며 관측은 float32 배열, 행동은 `Discrete`, `action_masks()`가 지금 허용된 행동입니다. 인자는 `BurnQuarterEnv`와 같습니다.

```python
from burnquarter.gym_env import BurnQuarterGym

env = BurnQuarterGym(team="alternate", time_limit=20)
obs, info = env.reset()
obs, reward, terminated, truncated, info = env.step(env.action_space.sample(mask=env.action_masks().astype("int8")))
```

- **병렬**: 환경마다 서버가 따로 뜨고 빈 포트를 고르므로 `SubprocVecEnv`나 `multiprocessing`으로 여러 판을 동시에 돌릴 수 있습니다.
- **학습한 봇 내기**: 학습이 끝나면 `choose(observation, mask)`를 정책으로 채운 `MacroBot` 하위 클래스가 곧 봇입니다(예제의 `LearnedMacro`, `SB3Macro`). `play.py`로 돌리고, 앞으로 열릴 리그에도 같은 봇 클래스로 냅니다.

## 알아 둘 점

- **재현 불가**: 시드가 없어 같은 판을 다시 돌릴 수 없습니다. 디버깅은 `replay_dir`로 리플레이를 남겨서 하세요.
- **나머지 다섯 자리도 AI**: 같은 편 파일럿 둘도 규칙 봇(또는 학습 정책)이라 결과에 잡음이 큽니다.
- **lockstep과 실시간**: 연습에서는 생각하는 동안 게임이 멈추지만, 온라인 리그는 실시간이라 결정이 늦으면 그동안에도 게임이 흐릅니다. 큰 신경망을 쓴다면 `play.py --realtime`으로 확인하세요.
- **학습 정책 상대**: `opponent="policy"`·`pilots="policy"`는 릴리스에 `policies/`가 들어 있을 때만 됩니다. 0.2.0에는 없습니다(규칙이 크게 바뀌어 새로 학습하는 중). 들어가더라도 서버만 읽는 형식이라 이어서 학습시킬 수 없습니다.
