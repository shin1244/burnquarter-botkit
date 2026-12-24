# Commander commands

A bot sends exactly the commands a human commander's client sends. The server checks them **exactly** as it checks a human's; a bot gets no extra information or advantage. This document writes a command as a line of text, which the library turns into a [binary packet](messages.md#packets).

- **IDs**: units, buildings, trees and ether are named by the IDs the server sent. They share one ID space.
- **Coordinates**: world coordinates `x z` in meters (decimals allowed). One map cell is 1 m.
- **Unit lists**: at most 64 per command. The library splits longer lists.
- **Your units only**: units of other players (pilots on your team included), dead units, and units that cannot do the command are skipped silently.
- **Refusals**: a command whose conditions fail gets `ERR <reason>` back and changes nothing. In the library it shows up in `self.errors` on the next step. Reasons are Korean text from the server (translated below) and may change, so do not write code that depends on the wording.
- **Costs, times, sizes**: they change between versions, so they are not written here. Read the definitions that arrive when you connect (`TRAIN_DEF`, `BUILD_DEF`, `BODY` …, [messages.md](messages.md#definitions)).
- **Timing**: commands apply in the order received, before the next tick is computed.

| Command | Library | Summary |
|---|---|---|
| [`MOVE x z id...`](#move) | `move(units, x, z)` | Move |
| [`ATTACK_MOVE x z id...`](#attack_move) | `attack_move(units, x, z)` | Move, fighting what you meet |
| [`ATTACK targetID id...`](#attack) | `attack(units, target)` | Attack one target |
| [`STOP id...`](#stop) | `stop(units)` | Stop and guard |
| [`HOLD id...`](#hold) | `hold(units)` | Hold position |
| [`SIEGE 1\|0 id...`](#siege) | `siege(units, deploy)` | Heavies into or out of site mode |
| [`FOLLOW pilotUnitID id...`](#follow) | `follow(pilot, units)` | Army units escort a pilot |
| [`TUNNEL tunnelID id...`](#tunnel) | `tunnel(tunnel, units)` | Go through a tunnel |
| [`GATHER resourceID id...`](#gather) | `gather(resource, workers)` | Gather wood, oil, coal or ether |
| [`RETURN hqID id...`](#return) | `return_cargo(dropoff, workers)` | Drop cargo now |
| [`GATHER_IDLE`](#gather_idle) | `gather_idle()` | Every idle worker to the trees |
| [`LOG_ZONE 1\|0 x0 z0 x1 z1`](#log_zone) | `set_logging_zone(x0, z0, x1, z1, add)` | Paint the gathering zone |
| [`STORE_ZONE 1\|0 x0 z0 x1 z1`](#store_zone) | `set_storage_zone(x0, z0, x1, z1, add)` | Paint the storage zone |
| [`PUMP_CREWS buildingID count`](#pump_crews) | `pump_crews(building, count)` | Workers at a derrick or coal drill |
| [`BUILD buildingType x z [workerID]`](#build) | `build(type, x, z, worker)` | Build |
| [`CONSTRUCT buildingID workerID`](#construct) | `construct(building, worker)` | Resume construction |
| [`CANCEL_BUILD buildingID`](#cancel_build) | `cancel_build(building)` | Cancel construction |
| [`JOB_CANCEL jobID`](#job_cancel) | `cancel_job(job)` | Cancel a build job on the work board |
| [`TUNNEL_EXIT tunnelID x z`](#tunnel_exit) | `tunnel_exit(tunnel, x, z)` | Open a tunnel exit |
| [`TRAIN buildingID unitType`](#train) | `train(building, type)` | Train |
| [`CANCEL_TRAIN buildingID jobID`](#cancel_train) | `cancel_train(building, job)` | Cancel training |
| [`CREW_TARGET count`](#crew_target) | `set_crew_target(count)` | How many workers the HQ keeps |
| [`RALLY buildingID …`](#rally) | `rally(building, x, z)` / `rally(building, resource=…)` / `rally(building)` | A building's rally point |
| [`ARMY_RALLY …`](#army_rally) | `army_rally(x, z)` / `army_rally(pilot=…)` / `army_rally()` | The army's shared rally point |
| [`UPGRADE_TOWNHALL hqID`](#upgrade_townhall) | `upgrade_townhall(hq)` | Raise the HQ tier |
| [`UPGRADE_ARMY buildingID ATTACK\|HP`](#upgrade_army) | `upgrade_army(forge, kind)` | Attack or health research |
| [`RESEARCH_RAMMER_PLATE buildingID`](#research_rammer_plate) | `research_rammer_plate(forge)` | Rammer plating research |
| [`RESEARCH_ITEM_DISCOUNT buildingID`](#research_item_discount) | `research_item_discount(lab)` | Cheaper pilot items |
| [`GEAR_ADD lane revision type`](#gear_add) | `gear_add(lane, type)` | Buy a gear slot with ether |
| [`GEAR_SET lane revision slot type`](#gear_set) | `gear_set(lane, slot, type)` | Upgrade a gear slot to tier 2 |
| [`GEAR_MOVE lane revision from to`](#gear_move) | `gear_move(lane, from, to)` | Reorder gears |
| [`DELIVER_ITEM crateID workerID...`](#deliver_item) | `deliver_item(crate, workers)` | Deliver a pilot's item |
| [`SIGNAL kind x z [targetID]`](#signal) | `signal(kind, x, z, target)` | Ping your team |

Pilot-only commands (`SKILL`, `CAST`, `UPGRADE_SKILL`, `BUY_ITEM`, `SELL_ITEM`, `PICKUP_CRATE`, `TRIBUTE`, `NUGGET`, `RECALL`, `ESCORT_RELEASE`) are not for commanders. The connection commands and the practice server's `STEP` are in [practice-server.md](practice-server.md), type numbers in [messages.md](messages.md#type-numbers).

## Unit control

### MOVE

Walk to the point, ignoring enemies. Several units take formation spots around it that do not overlap. A blocked point snaps to the closest free cell. On arrival the units **guard** (`GUARD`) the spot: they chase enemies that come close, fight, and come back.

- A heavy in site mode does not move (send `SIEGE 0` first).
- A worker stops building or gathering (it keeps what it carries).

### ATTACK_MOVE

Walk to the point, fighting enemies met on the way. Buildings are hit only when there is no enemy unit to hit. Formation rules are as for `MOVE`.

### ATTACK

Chase and attack one target: an enemy unit, building or resource pile (`state.enemy_piles`), or a neutral jungle monster.

- **Only targets your team sees right now.**
- A heavy in site mode only hits targets in range and does not chase.
- When the target dies or leaves sight, the units stop and go back to guarding.

### STOP

Drop all orders and guard the spot.

### HOLD

Stand still and attack only enemies that come into range.

### SIEGE

Switch heavies to **site mode** (1) or back to mobile mode (0). It works for Rammers, Nailers, ASH and Pour Cannons.

- In site mode a heavy cannot move but is stronger: Rammers and Nailers hit harder and farther, ASH repairs more, and the Pour Cannon fires long-range area shells.
- Switching takes time; meanwhile the unit cannot move or attack. A unit already in that mode or switching is left alone.
- The Pour Cannon cannot shell targets too close, and a shell you order with `ATTACK` also hurts your own heavies in the blast.
- The current mode comes in `SIEGE_STATE` (`unit.siege_mode`), attack and range per mode in `STATS`.

### FOLLOW

Army units **escort** one of your pilots: they walk with the pilot and fight what the pilot fights.

- The target is a living pilot unit from `bot.pilots`. Workers and heavies in site mode do not join.
- Another order releases only the units it names. The escort survives the pilot's death and follows again after the respawn.
- Escort sizes come in `ESCORT` (`state.escorts`). To attach new units automatically use [`ARMY_RALLY`](#army_rally).
- Refusal: 호위할 수 있는 아군 파일럿이 아님 (not a pilot you can escort).

### TUNNEL

Your units walk to the tunnel and, on touching its wall, come out beside its partner. Both must be your team's and finished. Units stand without orders afterwards.

- Refusal: 연결된 땅굴이 없음 (no linked tunnel).

## Resources

Wood and oil count in your stock (`STOCK`) once they lie as piles in the **storage zone**. Ether has to reach your HQ.

### GATHER

- **Trees**: only trees touching your [gathering zone](#log_zone). One worker per tree; if it is taken, the server sends the worker to another zone tree nearby. A used-up tree vanishes and never grows back.
- **Oil derrick** (oil) and **coal drill** (wood): the ID of your team's finished building. Workers enter a derrick one at a time. A worker inside is off the map (`HIDE`, then `UNIT` when it comes out), so `self.workers` misses it for a moment. Usually you only set the headcount with [`PUMP_CREWS`](#pump_crews).
- **Ether**: the ID of a vent or a dropped canister (`state.ether`). The worker fills one canister, carries it to your closest HQ, and goes back while gas is left. You may send workers ahead to a vent whose next eruption is announced (`next_tick`). A carrier that dies drops its canister, and either team can pick it up.
- The work board and army production never take a worker you sent with `GATHER`. It rejoins the board a few seconds after that work ends.
- Refusal: 채집 구역 밖의 나무 (tree outside the gathering zone). Unknown resources and enemy buildings are ignored silently.

### RETURN

Workers carrying cargo go and drop it now. Name your team's finished HQ; the workers walk to the closest storage with room. If they were gathering, they go back to it afterwards.

### GATHER_IDLE

Sends every worker standing around to a free tree in the gathering zone. Idle workers go there **on their own** after a few seconds, so you need this only to skip the wait.

- Refusals: 쉬는 크루 없음 (nobody is idle), 벌목할 나무 없음 (no free tree in the zone).

### LOG_ZONE

Adds (1) or clears (0) a rectangle of cells, both corners included, in your team's **gathering zone**. Workers fell only trees touching it.

- **A match starts with no gathering zone.** Nobody works until you paint one. `distribute_workers()` paints around the trees closest to your HQ, enough for your workers.
- A cell belongs to one zone at most. Painting another zone replaces it.
- Changed rows come in `LOG_ZONE_ROW` (`state.logging_zone`).

### STORE_ZONE

Adds or clears your team's **storage zone**, with the rules of `LOG_ZONE`; tree and terrain cells cannot be painted. You start with a small zone around the HQ. Paint one beside a derrick or a far forest and the workers walk less.

- Each 2×2 block starting on even cell numbers holds one pile of one resource (`PILE`, `state.piles`). Nothing can be built on a pile.
- Without room, workers spill beside the HQ and you get `STORE_FULL`. Workers carry spilled piles back once there is room.
- Enemies can attack piles to shrink them (`PILE_HIT`).

### PUMP_CREWS

How many workers a derrick or coal drill keeps (0 to `state.pump_staff_max`). The work board sends idle (else felling) workers when some are missing and releases extra ones. A new building starts with a default headcount.

- The wanted and the current number come in `PUMP_STAFF` (`bot.pump_staff(building)`). Workers inside a derrick count.

## Construction

You pay when you give the command. The cost is reserved on your storage piles; workers haul it to the site, then construction starts.

### BUILD

Puts a building on your team's **work board** (`JOB`, `state.jobs`). Without a worker ID the server sends a close worker. Buildable types are the ones with a `BUILD_DEF`.

1. **When the command arrives** the server checks resources, HQ tier, prerequisite buildings, and that the spot is inside the map and not on a road or a pile. Then you pay.
2. The coordinates snap to the grid (`map.snap_building`). A derrick aimed inside an oil field (`map.oil_fields`) stands on its center.
3. When the worker **arrives** the server checks again. A blocked site gives `ERR 자리가 막힘` and the whole cost back.
4. When the building stands you get `BUILDING` and `CONSTRUCTION`, and work goes on while the worker stays next to it. If the builder dies, another worker resumes.

- Refusals: 자원 부족 (not enough resources), HQ N티어 필요 (HQ tier N needed), 선행 건물 필요 (prerequisite needed), 맵 밖 (outside the map), 갈 수 없는 자리 (unreachable), 자리가 막힘 (site blocked), 도로에는 … (not on roads), 자원 더미 위에는 … (not on piles), 시추탑은 유전 위에만 … (derricks only on oil fields).
- The library's `build_near` and `find_placement` avoid piles and the storage zone and keep one free cell around a building. A production building blocked on every side cannot let units out.

### CONSTRUCT

That worker resumes an unfinished building of your team at no extra cost. One worker builds a building at a time.

- Refusals: 이미 짓는 중 (already being built), 이어 지을 건물이 아님 (nothing to resume).

### CANCEL_BUILD

Cancel an unfinished construction **you started** and get part of the cost back.

### JOB_CANCEL

Cancel a build job on the work board (`state.jobs`). Before the building stands the **whole cost** comes back; afterwards it is the same as `CANCEL_BUILD`. A haul job cannot be cancelled on its own.

### TUNNEL_EXIT

Opens the exit of your team's finished tunnel, free and finished at once. One exit per tunnel, and the spot must be **in your team's sight now**. When one of the pair falls, both fall.

## Production

### TRAIN

Puts a unit in the production queue (at most 5 per building) and pays now. The HQ makes workers; the hangar Rammers, Nailers and ASH; the workshop Pour Cannons.

- **Heavies are made from workers.** When the job's turn comes the server sends workers into the building, and production starts once they and the cost loads have arrived. `TRAIN_DEF` says how many workers it takes (two for a Pour Cannon).
- **The more workers you have, the more each new one costs and the longer it takes.** Current values come in `TRAIN_TIME`, and `bot.unit_cost(U.CREW)` includes them.
- ASH needs a finished forge (`REQUIRES`). An HQ raising its tier cannot make workers.
- Refusals: 크루 없음 (no worker), 자원 부족 (not enough resources), 선행 건물 필요 (prerequisite needed), 대기열이 가득 참 (queue full), HQ 업그레이드 중에는 생산할 수 없음 (the HQ is upgrading). A waiting job that runs out of workers is cancelled with part of its cost back.

### CANCEL_TRAIN

Cancel a job you queued and get part of its cost back. The job ID is `building.queue[i].id`. Workers who had gone in come out again.

### CREW_TARGET

Set how many workers you want. While you have fewer (counting queued ones) the HQ makes them one at a time by itself, and waits without an `ERR` when wood is short. 0 turns it off. The current value is `state.crew_target`.

### RALLY

A production building's rally point: `MOVE x z` a spot, `GATHER treeID` a tree new workers fell (HQ only), `CLEAR` none.

### ARMY_RALLY

The rally point shared by hangars and workshops without their own.

- `MOVE x z`: new army units walk there (`state.army_rally`).
- `FOLLOW pilotPlayerID`: new army units escort that pilot (`state.army_rally_pilot`). The library also takes a pilot unit, as in `army_rally(pilot=self.pilots[0])`. It is cleared when the pilot dismisses the escort.
- `CLEAR`: none.

## Research

Research is paid straight from stock, without hauling. If the building falls, the research is lost without a refund; finished research stays. One building does one research at a time.

### UPGRADE_TOWNHALL

Raises the team's HQ tier. Tier 2 opens the workshop, research lab, coal drill, tunnel and tier-2 gears, and strengthens the HQ and fortresses. The HQ's queue must be empty. Costs are in `TEAM_TIER`; tier 2 is the last for now.

### UPGRADE_ARMY

One more level of attack or health at the forge, for your gears and heavies. Costs and levels are in `ARMY_UPGRADE`.

### RESEARCH_RAMMER_PLATE

More health and armor for Rammers, at the forge, once per team (`RAMMER_PLATE`).

### RESEARCH_ITEM_DISCOUNT

Cheaper items for your pilots, at the research lab, once per team (`ITEM_RESEARCH`).

## Gears

Gears are the soldiers that march down each lane at a fixed interval by themselves. A commander changes the lineup, which applies **from the next wave**. All three commands take the lane number (from 0, in `map.lanes` order) and the **revision** of the latest `GEAR_LANE`; a stale revision is refused. The library fills it in.

### GEAR_ADD

Buys one more slot with **ether**. The price is in `GEAR_ADD_COST`, the types you may add in `GEAR_OPTION`, the most slots in `GEAR_RULES`. `bot.can_add_gear(lane)` says whether you can buy one now. Each extra slot slightly lowers the experience that lane's gears give the enemy.

### GEAR_SET

With HQ tier 2, turns a slot into a tier-2 gear **once**: melee (100) → furnace (103) or warden (104), ranged (101) → arc (105). It cannot be undone. Costs are in `GEAR_UPGRADE`.

### GEAR_MOVE

Moves the gear in slot `from` to slot `to` and shifts the ones between. Free.

## Support

### DELIVER_ITEM

An item a pilot buys appears as a **crate** (`ITEM_CRATE`) near your base, and the pilot equips it when a worker brings it. The first able worker in the list goes. `deliver_item_crates()` sends a close worker for each waiting crate. Undelivered crates leave your pilots weak.

### SIGNAL

A ping only your team sees: `ATTACK` (attack here), `DANGER` or `GOING` (on my way). It changes nothing in the game. Too many in a short time are dropped without an answer. AI pilots do not read pings.
