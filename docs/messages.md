# 받는 메시지

서버는 사람 지휘관의 클라이언트에 보내는 줄을 봇에게도 **그대로** 보냅니다. 봇을 위한 요약 메시지는 없습니다. 라이브러리(`burnquarter/state.py`)가 줄을 읽어 지금 상태(`bot.state`)로 모읍니다. 직접 파싱한다면 이 문서가 기준입니다.

## 규칙

- 한 줄에 메시지 하나. 첫 낱말이 키워드이고 값은 공백으로 나눕니다. 좌표는 소수, 나머지는 대부분 정수입니다.
- **모르는 키워드와 뒤에 붙은 모르는 값은 무시하세요.** 서버는 기존 값의 순서를 바꾸지 않고 새 값을 뒤에 붙이거나 새 키워드를 추가합니다.
- **시야**: 적 유닛·건물은 지금 우리 팀(지휘관·같은 편 영웅·미니언·건물)의 시야에 들어온 것만 옵니다. 시야는 나무·벽만 막고 건물은 막지 않습니다. 안개 속에서 일어난 적의 공사·피해·파괴는 오지 않습니다.
- **상태 메시지는 늘 지금 값**입니다(증가량이 아님). 같은 칸(대개 ID)의 새 줄이 옛 줄을 대신합니다. 값이 바뀔 때만 옵니다. 예를 들어 `POS`는 움직인 틱에만 옵니다.
- **사건 메시지**(`UNIT`, `HIDE`, `REMOVE`, `DEATH`, `BUILDING`, `MATCH_END` …)는 정확히 한 번 옵니다.
- **틱**: 게임은 초당 30틱입니다. 한 틱의 변화는 `TICK n` … `TICK_END n` 사이에 옵니다. `TICK_END n`을 받으면 그 틱의 상태가 다 모인 것입니다.

## 접속 순서

```text
서버 → MAP 2 <맵 sha256>
봇   → MAP_READY <맵 sha256> COMMANDER        (연습 서버는 입장권 없이 받음)
서버 → TREE …                                   (맵 파일과 달라진 나무)
서버 → WORLD_READY
서버 → WELCOME <내 플레이어ID> <편 1|2> COMMANDER
서버 → 정의·팀 상태·재고·인구·미니언·건물·보이는 유닛 (스냅샷)
봇   → LOADED
서버 → MATCH_START                              (모든 참가자가 LOADED를 보내면)
서버 → TICK 1 … TICK_END 1 …                   (연습 서버 lockstep: 봇의 STEP만큼)
서버 → MATCH_END <이긴 편> <이유> <경기 초>
```

맵 해시가 다르면 서버가 연결을 끊습니다. `maps/test.json`을 고치지 마세요. 재접속하면 `MAP`부터 다시 오고 스냅샷으로 지금 상태를 통째로 받습니다(라이브러리는 재접속을 하지 않습니다).

## 경기

| 메시지 | 뜻 |
|---|---|
| `MATCH_START` | 경기 시작. 그 전에는 틱이 흐르지 않습니다. |
| `MATCH_END 이긴편 이유 초` | 이긴 편(0은 무승부), 이유 `BASE_DESTROYED`(상대 HQ 파괴)·`BOTH_BASES`(동시 파괴)·`TIME_LIMIT`(시간 제한), 경기 시간(초). 이후 명령은 무시됩니다. |
| `TICK n` / `TICK_END n` | 틱 n의 시작과 끝. |
| `ERR 이유` | 내 명령을 거절한 이유(한국어). [commands.md](commands.md) |
| `AWAY 플레이어ID 1\|0` | 같은 편 자리를 지금 AI가 대신하는지. |

## 내 지휘관

| 메시지 | 라이브러리 | 뜻 |
|---|---|---|
| `WELCOME id 편 COMMANDER` | `state.player_id`, `state.team` | 내 플레이어 ID와 편. 내 유닛은 `UNIT`의 주인이 이 ID입니다. |
| `STOCK 자원 양` | `bot.wood` / `bot.oil` / `bot.magic_stones` | 재고. 자원 0 목재, 2 기름, 3 마석. |
| `SUPPLY 사용 최대` | `bot.supply_used`, `bot.supply_cap` | 인구. 생산 예약도 사용에 들어갑니다. 완성된 HQ·숙소만 최대를 늘립니다. |

## 유닛

| 메시지 | 뜻 |
|---|---|
| `UNIT 타입 id 주인 x z 편` | 유닛이 시야에 들어옴(새로 태어난 것 포함). 주인 0은 미니언·공성추·정글몹, 편 0은 중립 정글몹. 이 줄 뒤에 그 유닛의 상태 줄이 옵니다. |
| `POS id x z` | 위치. 움직인 틱에만 옵니다. |
| `STATE id 활동 운반량 초점ID 타격번호 운반자원` | 활동: `IDLE`(서 있거나 걷는 중), `GUARD`(이동 후 경계), `HOLD`, `GATHER`(캐는 중, 초점=나무·시추탑), `ATTACK`(초점=대상), `BUILD`(초점=건물), `DASH`(돌진), `STUN`, `CHANNEL`. 운반자원 0 목재·2 기름(빈손이면 0). 타격번호는 실제로 휘두를 때마다 늘어납니다. |
| `HP id 체력 최대` | 유닛·건물 체력. |
| `STATS id 공격력 사거리 공격간격 이동속도 시야` | 지금 전투 수치(연구·버프 반영). 사거리는 몸 가장자리 사이 거리. |
| `SHIELD id 양` | 보호막. |
| `MANA id 현재 최대` | 마나(영웅·돌팔이 의사). |
| `CONTROL id 비트` | 군중 제어: 1 기절, 2 속박(이동 불가), 4 침묵, 8 무장해제. |
| `SIEGE_STATE id MOBILE\|DEPLOYING\|DEPLOYED\|PACKING 시작틱 종료틱` | 증기포격차 모드. 전환 중일 때만 틱 값이 있습니다. |
| `HEALING id 대상ID` | 회복 유닛이 고치는 아군(0은 쉬는 중). |
| `KNIGHT_CHARGE id 해금 다음가능틱 시작틱 종료틱 대상ID 앵커X 앵커Z` | 검방병 와이어 돌진 상태. |
| `HIDE id` | 시야에서 사라짐. 라이브러리는 `state.units`에서 뺍니다. |
| `DEATH id 원인` | 보이던 유닛이 죽음(원인 `BLADE`·`SHOT`·`FIRE`·`BLAST` 등). 이번 스텝 것은 `state.deaths`. |
| `REMOVE id` | 아는 유닛·건물이 없어짐(사망·파괴·취소). |

영웅 전용 상태(`EXP`, `HERO_SKILLS`, `HERO_ITEMS`, `COOLDOWN`, `SKILL_ACTIVE`, `WOLF`, `GOLEM`, `MARSHAL`, `RECALL`, `RESPAWN`, `TEAM_RESPAWN`)와 연출(`SKILL`, `MINION_HEAL`, `MINION_ARC`, `RAM_IMPACT`)도 올 수 있습니다. 라이브러리는 마지막 줄만 `state.other[키워드]`에 둡니다.

## 건물

| 메시지 | 뜻 |
|---|---|
| `BUILDING 타입 id 편 x z 회전` | 건물이 보이기 시작함. 우리 편 건물은 늘 보입니다. 지은 건물의 회전은 0입니다. |
| `BUILDING_HIDE id` | 적 건물이 시야에서 사라짐. 라이브러리는 `state.remembered_buildings`로 옮깁니다(안개 속에서 부서졌을 수 있음). |
| `BUILDING_VISION id 1\|0` | 적 건물 외벽이 지금 보이는지. |
| `CONSTRUCTION id 진행률 비용낸플레이어` | 공사 진행률 0~100, **100이면 완성**. 처음부터 완성된 건물(HQ·요새)은 오지 않습니다. |
| `QUEUE id 진행률 예약ID:타입:주인 …` | 우리 편 생산 대기열. 맨 앞이 생산 중이고 진행률은 그것의 %. |
| `RALLY id CLEAR` / `MOVE x z` / `GATHER x z 자원ID` | 우리 편 생산 건물의 집결지. |
| `TUNNEL_LINK id 짝ID` | 우리 편 땅굴의 짝(0은 출구 없음). |
| `STATE id ATTACK 0 대상ID 발사번호 0` | 공격 건물이 쏨. |

## 정의 (접속할 때 한 번)

비용·시간·크기는 버전마다 바뀔 수 있으니 숫자를 코드에 박지 말고 이 줄을 읽으세요.

| 메시지 | 라이브러리 | 뜻 |
|---|---|---|
| `TRAIN_DEF 유닛타입 생산건물타입 목재 기름 인구 생산초` | `state.train_defs` | 생산할 수 있는 유닛 |
| `BUILD_DEF 건물타입 목재 기름 건설초 늘려주는인구` | `state.build_defs` | 일꾼이 지을 수 있는 건물 |
| `REQUIRES UNIT 유닛타입 선행건물…` | `state.unit_requires` | 생산에 필요한 완성 건물 |
| `REQUIRES BUILDING 건물타입 선행건물…` | `state.building_requires` | 건설에 필요한 완성 건물 |
| `REQUIRES_TIER BUILDING 건물타입 HQ티어` | `state.building_tiers` | 건설에 필요한 팀 HQ 티어 |
| `BODY UNIT 타입 반지름` / `BODY BUILDING 타입 가로 세로` | `state.unit_radius`, `state.building_size` | 몸 크기(건물은 X·Z 변 길이) |
| `SIGHT UNIT\|BUILDING 타입 시야` | `state.unit_sight`, `state.building_sight` | 기본 시야 |
| `ABILITY …`, `HERO_ABILITY …`, `MANA_COST …`, `ITEM_CATALOG {json}` | `state.other` | 스킬·아이템 정의(영웅용) |

## 팀 기술 (양 팀 모두 공개)

| 메시지 | 뜻 |
|---|---|
| `TEAM_TIER 편 티어 HQID 목표티어 남은초 전체초 다음목재 다음기름 다음초` | HQ 기술 단계. 진행 중이 아니면 목표·시간 0. 마지막 셋은 다음 단계 비용(최고 단계면 0). |
| `ARMY_UPGRADE 편 공격단계 체력단계 단계당% 최대단계` + 종류마다 `실험실ID 목표 남은초 전체초 다음목재 다음기름 다음초` (공격, 체력 순) | 비허가 실험실 연구. 라이브러리 `state.army_upgrades[편]["ATTACK"]` 등. |
| `KNIGHT_RESEARCH 편 해금 연구소ID 남은초 전체초 목재 기름 연구초 발동거리 속도배율 쿨다운초` | 와이어 돌진 연구 |
| `MINION_UPGRADE_STEP 타입 체력 공격력` | 연구 한 단계당 미니언 상승값 |
| `TEAM_LEVEL 편 레벨`, `TEAM_EXP …` | 팀 레벨(영웅이 함께 씀) |

## 미니언 (우리 편 지휘관에게만)

| 메시지 | 뜻 |
|---|---|
| `MINION_LANE 라인 리비전 개수 타입…` | 라인 편성. 명령에 이 리비전을 씁니다. |
| `MINION_WAVE 다음웨이브틱` | 다음 웨이브가 나오는 틱(TICK과 비교). |
| `MINION_RULES 최대칸 웨이브간격초` | |
| `MINION_XP_RULE 기본칸 칸당감소%` | |
| `MINION_ADD_COST 자원 양` | 슬롯 추가 비용(마석). |
| `MINION_OPTION 타입 자원 …` | 슬롯으로 추가할 수 있는 종류 |
| `MINION_UPGRADE 타입 원래타입 티어 반경 퍼센트 자원 양 …` | 2티어 강화 정의와 비용 |

## 나무와 맵

맵의 지형·나무·본진·라인·유전·요새 자리는 공개 정보라 맵 파일(`maps/test.json`)에서 읽습니다(라이브러리 `bot.map`).

- `rows`: 한 글자가 1m 칸 하나. `rows[0]`이 Z가 가장 작은 줄이고 각 줄의 첫 글자가 X가 가장 작은 칸입니다. 칸 (cx, cz)는 x ∈ [originX + cx, originX + cx + 1) 입니다.
- 글자: `#` 땅 아님, `W` 벽, `.` 풀밭(건설 가능), `R` 도로(지나갈 수 있지만 건설 불가), `T` 나무.
- **나무**: `T` 칸에서 +X·+Z로 `treeSize`×`treeSize` 칸을 차지합니다. **나무 ID = cz × 맵너비 + cx + 1**(그 `T` 칸 기준), 처음 양은 `treeAmount`, 위치는 차지한 칸들의 가운데입니다. 바뀐 나무만 `TREE id 남은양`으로 오고, 0이면 사라진 것입니다(그 칸은 풀밭이 되어 지나가고 지을 수 있음).
- `bases`: 1편, 2편 HQ 위치. `lanes`: 미니언 라인 경유지(1편 쪽에서 2편 쪽 순서). `oilFields`: 시추탑 자리(`center`). `towers`: 요새 자리.

## 아이템 상자

| 메시지 | 뜻 |
|---|---|
| `ITEM_CRATE id 영웅플레이어ID 아이템ID 운반자ID x z` | 같은 편 영웅이 산 아이템 상자. 운반자 0이면 기다리는 중. |
| `ITEM_CRATE_REMOVE id` | 상자가 전달되었거나 사라짐. |

## 그 밖

`TRIBUTE …`(중앙 마석), `NUGGET …`/`NUGGET_REMOVE`(정글 금덩어리)는 영웅이 다루는 목표입니다. 라이브러리는 `state.other`에 마지막 줄만 둡니다.

## 타입 번호

| 유닛 | 번호 | | 건물 | 번호 |
|---|---|---|---|---|
| 일꾼 | 0 | | HQ | 0 |
| 검방병(근접) | 1 | | 요새 | 1 |
| 공압사수(원거리) | 2 | | 브랜치(반납) | 2 |
| 돌팔이 의사 | 3 | | 숙소(인구) | 3 |
| 화염기계 | 4 | | 인력 사무소 | 4 |
| 증기포격차 | 5 | | 비허가 실험실 | 5 |
| 급유 기계 | 6 | | 감시탑 | 6 |
| 미니언 근접·원거리·생명 | 100·101·102 | | 시추탑 | 7 |
| 미니언 2티어 화로·호위·전격 | 103·104·105 | | 공장 | 8 |
| 영웅 늑대·골렘·사령관 | 200·201·202 | | 기술연구소 | 9 |
| 공성추 | 300 | | 석탄 시추기 | 10 |
| 정글 멧돼지·고목 수호자 | 400·401 | | 땅굴 | 11 |
