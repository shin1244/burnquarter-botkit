# 지휘관 명령

봇은 사람 지휘관의 클라이언트가 보내는 명령을 그대로 보냅니다. 서버는 사람의 명령과 **똑같이** 검사하며, 봇이라서 더 받는 정보나 혜택은 없습니다. 이 문서는 명령을 한 줄 글자로 적습니다. 라이브러리가 이 줄을 [바이너리 패킷](messages.md#패킷)으로 바꿔 보냅니다.

- **ID**: 유닛·건물·나무·에테르는 서버가 보낸 ID로 가리킵니다. 모두 한 번호 체계를 씁니다.
- **좌표**: 월드 좌표 `x z`(미터, 소수 가능). 맵 한 칸은 1m입니다.
- **유닛 목록**: 명령 하나에 최대 64개입니다. 라이브러리는 더 많으면 나눠 보냅니다.
- **내 유닛만**: 다른 플레이어(같은 편 파일럿 포함)의 유닛, 죽은 유닛, 그 명령을 할 수 없는 유닛은 조용히 건너뜁니다.
- **거절**: 조건이 안 맞으면 `ERR 이유`가 오고 자원·상태는 바뀌지 않습니다. 라이브러리에서는 다음 스텝의 `self.errors`에 들어옵니다. 문구는 바뀔 수 있으니 문구에 기대는 코드는 피하세요.
- **비용·시간·크기**: 버전마다 바뀌므로 문서에 적지 않습니다. 접속할 때 오는 정의(`TRAIN_DEF`, `BUILD_DEF`, `BODY` …)를 보세요([messages.md](messages.md#정의)).
- **적용 시점**: 받은 순서대로, 다음 틱을 계산하기 전에 적용됩니다.

| 명령 | 라이브러리 | 요약 |
|---|---|---|
| [`MOVE x z id...`](#move) | `move(units, x, z)` | 이동 |
| [`ATTACK_MOVE x z id...`](#attack_move) | `attack_move(units, x, z)` | 가는 길의 적과 싸우며 이동 |
| [`ATTACK 대상ID id...`](#attack) | `attack(units, target)` | 대상 하나 공격 |
| [`STOP id...`](#stop) | `stop(units)` | 멈추고 경계 |
| [`HOLD id...`](#hold) | `hold(units)` | 위치 사수 |
| [`SIEGE 1\|0 id...`](#siege) | `siege(units, deploy)` | 헤비 현장 모드 켜기·끄기 |
| [`FOLLOW 파일럿유닛ID id...`](#follow) | `follow(pilot, units)` | 병력을 파일럿의 호위대로 |
| [`TUNNEL 땅굴ID id...`](#tunnel) | `tunnel(tunnel, units)` | 땅굴로 이동 |
| [`GATHER 자원ID id...`](#gather) | `gather(resource, workers)` | 나무·기름·석탄·에테르 채취 |
| [`RETURN HQID id...`](#return) | `return_cargo(dropoff, workers)` | 든 짐 내려놓기 |
| [`GATHER_IDLE`](#gather_idle) | `gather_idle()` | 쉬는 크루를 모두 나무로 |
| [`LOG_ZONE 1\|0 x0 z0 x1 z1`](#log_zone) | `set_logging_zone(x0, z0, x1, z1, add)` | 채집 구역 칠하기 |
| [`STORE_ZONE 1\|0 x0 z0 x1 z1`](#store_zone) | `set_storage_zone(x0, z0, x1, z1, add)` | 저장 구역 칠하기 |
| [`PUMP_CREWS 건물ID 인원`](#pump_crews) | `pump_crews(building, count)` | 시추탑·석탄 시추기 인원 |
| [`BUILD 건물타입 x z [크루ID]`](#build) | `build(type, x, z, worker)` | 건설 |
| [`CONSTRUCT 건물ID 크루ID`](#construct) | `construct(building, worker)` | 이어 짓기 |
| [`CANCEL_BUILD 건물ID`](#cancel_build) | `cancel_build(building)` | 공사 취소 |
| [`JOB_CANCEL 작업ID`](#job_cancel) | `cancel_job(job)` | 작업판의 건설 취소 |
| [`TUNNEL_EXIT 땅굴ID x z`](#tunnel_exit) | `tunnel_exit(tunnel, x, z)` | 땅굴 출구 내기 |
| [`TRAIN 건물ID 유닛타입`](#train) | `train(building, type)` | 생산 |
| [`CANCEL_TRAIN 건물ID 예약ID`](#cancel_train) | `cancel_train(building, job)` | 생산 취소 |
| [`CREW_TARGET 수`](#crew_target) | `set_crew_target(count)` | 크루 목표 수(HQ가 알아서 생산) |
| [`RALLY 건물ID …`](#rally) | `rally(building, x, z)` / `rally(building, resource=…)` / `rally(building)` | 건물 집결지 |
| [`ARMY_RALLY …`](#army_rally) | `army_rally(x, z)` / `army_rally(pilot=…)` / `army_rally()` | 병력 공용 집결지 |
| [`UPGRADE_TOWNHALL HQID`](#upgrade_townhall) | `upgrade_townhall(hq)` | HQ 티어 올리기 |
| [`UPGRADE_ARMY 건물ID ATTACK\|HP`](#upgrade_army) | `upgrade_army(forge, kind)` | 공격력·체력 연구 |
| [`RESEARCH_RAMMER_PLATE 건물ID`](#research_rammer_plate) | `research_rammer_plate(forge)` | 램머 강화 연구 |
| [`RESEARCH_ITEM_DISCOUNT 건물ID`](#research_item_discount) | `research_item_discount(lab)` | 파일럿 아이템 할인 연구 |
| [`GEAR_ADD 라인 리비전 타입`](#gear_add) | `gear_add(lane, type)` | 에테르로 기어 슬롯 추가 |
| [`GEAR_SET 라인 리비전 슬롯 타입`](#gear_set) | `gear_set(lane, slot, type)` | 기어 슬롯을 2티어로 |
| [`GEAR_MOVE 라인 리비전 from to`](#gear_move) | `gear_move(lane, from, to)` | 기어 순서 바꾸기 |
| [`DELIVER_ITEM 상자ID 크루ID...`](#deliver_item) | `deliver_item(crate, workers)` | 파일럿 아이템 배달 |
| [`SIGNAL 종류 x z [대상ID]`](#signal) | `signal(kind, x, z, target)` | 우리 팀에게 핑 |

파일럿 전용 명령(`SKILL`, `CAST`, `UPGRADE_SKILL`, `BUY_ITEM`, `SELL_ITEM`, `PICKUP_CRATE`, `TRIBUTE`, `NUGGET`, `RECALL`, `ESCORT_RELEASE`)은 지휘관이 쓸 수 없습니다. 접속 명령과 연습 서버의 `STEP`은 [practice-server.md](practice-server.md)에, 타입 번호는 [messages.md](messages.md#타입-번호)에 있습니다.

## 유닛 조종

### MOVE

적을 무시하고 그 지점까지 걷습니다. 여러 유닛은 지점 둘레에 겹치지 않는 대형으로 섭니다. 막힌 지점이면 가장 가까운 빈 칸으로 맞춥니다. 도착하면 그 자리를 **경계**(`GUARD`)합니다: 가까이 온 적을 쫓아가 싸우고 돌아옵니다.

- 현장 모드인 헤비는 움직이지 않습니다(먼저 `SIEGE 0`).
- 크루가 짓거나 캐던 일은 멈춥니다(든 짐은 그대로).

### ATTACK_MOVE

그 지점까지 가면서 만나는 적과 싸웁니다. 칠 적 유닛이 없을 때만 건물을 칩니다. 대형 규칙은 `MOVE`와 같습니다.

### ATTACK

한 대상을 쫓아가 공격합니다. 대상은 적 유닛·건물·자원 더미(`state.enemy_piles`) 또는 중립 정글몹입니다.

- **지금 우리 팀 시야에 보이는 대상만** 됩니다.
- 현장 모드인 헤비는 사거리 안 대상만 치고 쫓아가지 않습니다.
- 대상이 죽거나 시야에서 사라지면 멈추고 경계로 돌아갑니다.

### STOP

명령을 버리고 그 자리를 경계합니다.

### HOLD

그 자리에서 움직이지 않고 사거리 안에 들어온 적만 공격합니다.

### SIEGE

헤비를 **현장 모드**로 바꾸거나(1) 이동 모드로 되돌립니다(0). 램머·타카·ASH·타설포 모두 됩니다.

- 현장 모드에서는 움직일 수 없는 대신 강해집니다: 램머·타카는 더 길고 센 공격, ASH는 더 강한 수리, 타설포는 긴 사거리의 범위 포격입니다.
- 전환에는 시간이 걸리고 그동안 이동·공격하지 못합니다. 이미 그 모드이거나 전환 중이면 무시합니다.
- 타설포의 포격은 너무 가까운 대상을 못 쏘고, 직접 `ATTACK`으로 쏘면 폭발에 우리 헤비도 다칩니다.
- 지금 모드는 `SIEGE_STATE`(`unit.siege_mode`), 모드별 공격력·사거리는 `STATS`로 옵니다.

### FOLLOW

내 병력을 우리 파일럿의 **호위대**로 붙입니다. 병력은 그 파일럿을 따라다니며 파일럿이 치는 적을 함께 칩니다.

- 대상은 `bot.pilots`의 살아 있는 파일럿 유닛입니다. 크루와 현장 모드인 헤비는 붙지 않습니다.
- 다른 명령을 내리면 그 병력만 풀립니다. 파일럿이 죽어도 관계는 남아, 부활하면 다시 따라갑니다.
- 지금 호위 수는 `ESCORT`(`state.escorts`)로 옵니다. 새 병력을 자동으로 붙이려면 [`ARMY_RALLY`](#army_rally)를 씁니다.
- 거절: 호위할 수 있는 아군 파일럿이 아님.

### TUNNEL

내 유닛이 그 땅굴까지 걸어가 벽에 닿는 순간 짝 땅굴 옆으로 나옵니다. 땅굴과 짝이 모두 우리 편이고 완성돼 있어야 합니다. 나온 뒤에는 명령 없이 섭니다.

- 거절: 연결된 땅굴이 없음.

## 자원

목재와 기름은 **저장 구역**의 더미로 내려놓아야 재고(`STOCK`)가 됩니다. 에테르는 HQ까지 가져가야 합니다.

### GATHER

- **나무**: [채집 구역](#log_zone)에 걸친 나무만 됩니다. 나무 하나에 크루 한 명이고, 차 있으면 서버가 가까운 다른 구역 나무로 보냅니다. 다 캔 나무는 사라지고 다시 자라지 않습니다.
- **시추탑**(기름)·**석탄 시추기**(목재): 우리 편 완성된 건물 ID. 시추탑은 크루가 한 명씩 안에 들어가 캡니다. 안에 있는 크루는 지도에서 빠지므로(`HIDE`, 나오면 `UNIT`) `self.workers`에도 잠시 없습니다. 보통은 [`PUMP_CREWS`](#pump_crews)로 인원만 정하면 됩니다.
- **에테르**: 분출구나 떨어진 가스통의 ID(`state.ether`). 가스통 하나를 채워 가장 가까운 우리 HQ로 가져가고, 가스가 남아 있으면 다시 갑니다. 다음 분출이 예고된 곳(`next_tick`)에는 미리 보내 둘 수 있습니다. 나르던 크루가 죽으면 가스통이 그 자리에 떨어지고, 어느 편이든 주울 수 있습니다.
- 직접 `GATHER`로 보낸 크루는 작업판과 병력 생산이 데려가지 않습니다. 그 일이 끝나고 몇 초 쉬면 다시 작업판 소속입니다.
- 거절: 채집 구역 밖의 나무. 없는 자원이나 적 건물은 조용히 무시합니다.

### RETURN

짐을 든 크루가 지금 짐을 내려놓으러 갑니다. 건물은 우리 편 완성된 HQ를 적고, 크루는 자리가 남은 가장 가까운 저장 구역으로 갑니다. 채집 중이었다면 반납한 뒤 이어 갑니다.

### GATHER_IDLE

할 일 없이 서 있는 크루를 모두 채집 구역의 빈 나무로 보냅니다. 쉬는 크루는 이 명령 없이도 몇 초 뒤 **스스로** 구역 나무로 가므로, 바로 보내고 싶을 때만 씁니다.

- 거절: 쉬는 크루 없음, 벌목할 나무 없음(구역에 빈 나무가 없음).

### LOG_ZONE

우리 팀 **채집 구역**에 칸 사각형을 더하거나(1) 뺍니다(0). 두 모서리 칸을 포함합니다. 크루는 이 구역에 걸친 나무만 벱니다.

- **경기는 채집 구역 없이 시작합니다.** 먼저 칠해야 크루가 일합니다. `distribute_workers()`가 크루 수에 맞춰 HQ에서 가까운 나무부터 칠해 줍니다.
- 한 칸은 구역 하나에만 속합니다. 다른 구역을 칠하면 그 칸의 이전 구역은 지워집니다.
- 바뀐 줄은 `LOG_ZONE_ROW`(`state.logging_zone`)로 옵니다.

### STORE_ZONE

우리 팀 **저장 구역**을 더하거나 뺍니다. 규칙은 `LOG_ZONE`과 같고, 나무·지형 칸은 칠해지지 않습니다. HQ 둘레의 작은 구역 하나로 시작합니다. 시추탑이나 먼 숲 옆에 칠하면 크루가 덜 걷습니다.

- 짝수 칸 번호에서 시작하는 2×2칸 묶음마다 한 종류의 더미 하나가 놓입니다(`PILE`, `state.piles`). 더미가 있는 칸에는 건물을 지을 수 없습니다.
- 자리가 없으면 크루가 HQ 옆에 흘리고 `STORE_FULL`이 옵니다. 흘린 더미는 자리가 나면 크루가 되돌려 놓습니다.
- 더미는 적이 공격해 줄일 수 있습니다(`PILE_HIT`).

### PUMP_CREWS

시추탑·석탄 시추기에서 일할 크루 수(0부터 `state.pump_staff_max`까지)를 정합니다. 모자라면 작업판이 쉬는(없으면 벌목 중인) 크루를 보내고, 넘치면 내보냅니다. 새 건물은 기본 인원으로 시작합니다.

- 목표와 지금 인원은 `PUMP_STAFF`(`bot.pump_staff(building)`)로 옵니다. 시추탑 안에 들어간 크루도 셉니다.

## 건설

비용은 명령할 때 냅니다. 낸 만큼 저장 구역의 더미가 예약되고, 크루가 그 짐을 부지로 나른 뒤 공사가 시작됩니다.

### BUILD

지을 건물을 우리 팀 **작업판**(`JOB`, `state.jobs`)에 올립니다. 크루ID를 빼면 서버가 가까운 크루를 보냅니다. 지을 수 있는 타입은 `BUILD_DEF`가 온 것입니다.

1. **명령을 받을 때** 자원, HQ 티어, 선행 건물, 맵 안인지, 도로나 더미 위가 아닌지 검사하고 비용을 냅니다.
2. 좌표는 격자에 맞춰집니다(`map.snap_building`). 시추탑은 유전(`map.oil_fields`) 안을 가리키면 그 중심에 섭니다.
3. 크루가 **도착하면** 다시 검사합니다. 막혀 있으면 `ERR 자리가 막힘`이고 비용을 모두 돌려받습니다.
4. 건물이 서면 `BUILDING`과 `CONSTRUCTION`이 오고, 크루가 붙어 있는 동안 진행합니다. 짓던 크루가 죽으면 다른 크루가 이어 짓습니다.

- 거절: 자원 부족, HQ 티어 필요, 선행 건물 필요, 맵 밖, 갈 수 없는 자리, 자리가 막힘, 도로에는 건물을 지을 수 없습니다, 자원 더미 위에는 건물을 지을 수 없습니다, 시추탑은 유전 위에만 지을 수 있습니다.
- 라이브러리의 `build_near`·`find_placement`는 저장 구역과 더미를 피하고 둘레 한 칸을 비웁니다. 생산 건물의 모든 면을 막으면 유닛이 나오지 못합니다.

### CONSTRUCT

우리 편 미완성 건물을 그 크루가 추가 비용 없이 이어 짓습니다. 한 건물에는 한 명만 짓습니다.

- 거절: 이미 짓는 중, 이어 지을 건물이 아님.

### CANCEL_BUILD

**내가 시작한** 미완성 공사를 취소하고 낸 비용의 일부를 돌려받습니다.

### JOB_CANCEL

작업판의 건설 작업(`state.jobs`)을 취소합니다. 건물이 서기 전이면 **비용을 모두** 돌려받고, 이미 섰으면 `CANCEL_BUILD`와 같습니다. 운반 작업만 따로 취소할 수는 없습니다.

### TUNNEL_EXIT

우리 편 완성된 땅굴에 출구를 냅니다. 비용 없이 바로 완성됩니다. 땅굴마다 하나뿐이고, 자리는 **지금 우리 팀 시야 안**이어야 합니다. 짝 중 하나가 무너지면 둘 다 무너집니다.

## 생산

### TRAIN

생산 대기열(건물마다 최대 5칸)에 유닛을 넣고 바로 비용을 냅니다. HQ는 크루, 격납고는 램머·타카·ASH, 공장은 타설포를 만듭니다.

- **헤비는 크루가 변해서 나옵니다.** 차례가 되면 서버가 크루를 건물로 보내고, 크루와 비용 짐이 모두 도착하면 생산이 시작됩니다. 필요한 크루 수는 `TRAIN_DEF`에 있습니다(타설포는 두 명).
- **크루는 많을수록 비싸고 느려집니다.** 지금 값은 `TRAIN_TIME`으로 오고 `bot.unit_cost(U.CREW)`가 반영합니다.
- ASH는 완성된 병기연구소가 필요합니다(`REQUIRES`). HQ가 티어를 올리는 동안에는 크루를 만들 수 없습니다.
- 거절: 크루 없음, 자원 부족, 선행 건물 필요, 대기열이 가득 참, HQ 업그레이드 중에는 생산할 수 없음. 기다리던 예약에 보낼 크루가 사라지면 예약이 취소되고 비용 일부가 돌아옵니다.

### CANCEL_TRAIN

내가 넣은 생산 예약을 취소하고 비용의 일부를 돌려받습니다. 예약 ID는 `building.queue[i].id`입니다. 들어갔던 크루는 다시 나옵니다.

### CREW_TARGET

크루 목표 수를 정합니다. 크루(생산 중 포함)가 목표보다 적으면 HQ가 한 명씩 알아서 만듭니다. 목재가 모자라면 `ERR` 없이 기다립니다. 0이면 끕니다. 지금 값은 `state.crew_target`입니다.

### RALLY

생산 건물의 집결지를 정합니다: `MOVE x z`는 그 지점, `GATHER 나무ID`는 새 크루가 캘 나무(HQ만), `CLEAR`는 지우기입니다.

### ARMY_RALLY

자기 집결지가 없는 격납고·공장이 함께 쓰는 병력 집결지입니다.

- `MOVE x z`: 새 병력이 그 지점으로 갑니다(`state.army_rally`).
- `FOLLOW 파일럿플레이어ID`: 새 병력이 그 파일럿의 호위대가 됩니다(`state.army_rally_pilot`). 라이브러리는 `army_rally(pilot=self.pilots[0])`처럼 파일럿 유닛도 받습니다. 파일럿이 해산하면 지워집니다.
- `CLEAR`: 지웁니다.

## 연구

연구 비용은 운반 없이 바로 빠집니다. 연구하던 건물이 무너지면 환불 없이 취소되고, 끝낸 연구는 남습니다. 건물 하나는 한 번에 연구 하나만 합니다.

### UPGRADE_TOWNHALL

팀의 HQ 티어를 올립니다. 2티어가 열면 공장·기술연구소·석탄 시추기·땅굴과 2티어 기어를 쓸 수 있고 HQ·요새가 강해집니다. HQ 생산 대기열이 비어 있어야 합니다. 비용은 `TEAM_TIER`에 있고, 지금은 2티어가 마지막입니다.

### UPGRADE_ARMY

병기연구소에서 공격력 또는 체력을 한 단계 올립니다. 우리 기어와 헤비에 적용됩니다. 비용·단계는 `ARMY_UPGRADE`에 있습니다.

### RESEARCH_RAMMER_PLATE

병기연구소에서 램머의 최대 체력과 방어력을 올립니다. 팀에서 한 번만 합니다(`RAMMER_PLATE`).

### RESEARCH_ITEM_DISCOUNT

기술연구소에서 우리 파일럿의 아이템 값을 깎습니다. 팀에서 한 번만 합니다(`ITEM_RESEARCH`).

## 기어

기어는 라인마다 일정 간격으로 저절로 나오는 병사입니다. 지휘관은 웨이브의 편성을 바꾸고, 바뀐 편성은 **다음 웨이브부터** 적용됩니다. 세 명령 모두 라인 번호(0부터, `map.lanes` 순서)와 가장 최근 `GEAR_LANE`의 **리비전**을 받습니다. 리비전이 다르면 거절됩니다. 라이브러리는 리비전을 알아서 채웁니다.

### GEAR_ADD

**에테르**로 슬롯을 하나 늘립니다. 값은 `GEAR_ADD_COST`, 넣을 수 있는 종류는 `GEAR_OPTION`, 최대 칸은 `GEAR_RULES`입니다. `bot.can_add_gear(lane)`가 지금 살 수 있는지 알려 줍니다. 슬롯이 늘수록 그 라인 기어가 적에게 주는 경험치는 조금씩 줄어듭니다.

### GEAR_SET

HQ 2티어에서 슬롯 하나를 2티어 기어로 **한 번** 바꿉니다: 근접(100) → 화로(103)·호위(104), 원거리(101) → 전격(105). 되돌릴 수 없습니다. 비용은 `GEAR_UPGRADE`에 있습니다.

### GEAR_MOVE

`from` 칸의 기어를 `to` 칸으로 옮기고 사이를 한 칸씩 밉니다. 무료입니다.

## 지원

### DELIVER_ITEM

파일럿이 산 아이템은 본진 근처에 **상자**(`ITEM_CRATE`)로 생깁니다. 크루가 가져다 주면 파일럿이 장비합니다. 목록에서 처음으로 가능한 크루 한 명이 갑니다. `deliver_item_crates()`가 기다리는 상자마다 가까운 크루를 보냅니다. 나르지 않으면 우리 파일럿이 약해집니다.

### SIGNAL

우리 팀에게만 보이는 핑입니다. 종류는 `ATTACK`(여기 공격)·`DANGER`(위험)·`GOING`(가는 중)이고 게임 상태는 바꾸지 않습니다. 짧은 시간에 너무 많이 보내면 답 없이 버려집니다. AI 파일럿은 핑을 읽지 않습니다.
