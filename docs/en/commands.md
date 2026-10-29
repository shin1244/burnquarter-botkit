# The 23 commander commands

A bot sends exactly the commands a human commander's client sends. One command per line, words separated by spaces, ending in a newline (`\n`). The server checks them **exactly** as it checks a human's. A bot gets no extra information or advantage.

- **IDs**: units, buildings and trees are named by the IDs the server sent (`UNIT`, `BUILDING`, tree IDs). Units, buildings and resources share one ID space.
- **Coordinates**: world coordinates `x z` in meters (decimals allowed). One map cell is 1 m. `NaN` and `Inf` are refused.
- **Unit lists**: at most 64 per line. The library splits longer lists.
- **Your units only**: units of other players (heroes on your team included), dead units, and units that cannot do the command are skipped silently.
- **Refusals**: a malformed command or one whose conditions fail gets `ERR <reason>` back. A refused command changes no resources or state. In the library it shows up in `self.errors` on the next step. Reasons are Korean text from the server (translated below) and may change, so do not write code that depends on the wording.
- **Costs, times, sizes**: numbers change between versions, so they are not written here. Read `TRAIN_DEF`, `BUILD_DEF`, `BODY`, `TEAM_TIER`, `ARMY_UPGRADE`, `KNIGHT_RESEARCH` and `MINION_*`, which arrive when you connect ([messages.md](messages.md)).
- **Timing**: commands apply in the order received, before the next tick is computed. On the lockstep practice server, commands sent before `STEP` apply from the next tick.

| # | Command | Library | Summary |
|---|---|---|---|
| 1 | `MOVE x z id...` | `move(units, x, z)` | Move |
| 2 | `ATTACK targetID id...` | `attack(units, target)` | Attack a target |
| 3 | `ATTACK_MOVE x z id...` | `attack_move(units, x, z)` | Attack-move |
| 4 | `STOP id...` | `stop(units)` | Stop (guard) |
| 5 | `HOLD id...` | `hold(units)` | Hold position |
| 6 | `SIEGE 1\|0 id...` | `siege(units, deploy)` | Deploy / pack up steam artillery |
| 7 | `TUNNEL tunnelID id...` | `tunnel(tunnel, units)` | Go through a tunnel |
| 8 | `GATHER resourceID id...` | `gather(resource, workers)` | Gather |
| 9 | `RETURN dropoffID id...` | `return_cargo(dropoff, workers)` | Return cargo |
| 10 | `BUILD buildingType x z workerID` | `build(type, x, z, worker)` | Build |
| 11 | `CONSTRUCT buildingID workerID` | `construct(building, worker)` | Resume construction |
| 12 | `CANCEL_BUILD buildingID` | `cancel_build(building)` | Cancel construction |
| 13 | `TUNNEL_EXIT tunnelID x z` | `tunnel_exit(tunnel, x, z)` | Open a tunnel exit |
| 14 | `TRAIN buildingID unitType` | `train(building, type)` | Train |
| 15 | `CANCEL_TRAIN buildingID jobID` | `cancel_train(building, job)` | Cancel training |
| 16 | `RALLY buildingID MOVE x z` / `GATHER resourceID` / `CLEAR` | `rally(building, x, z)` / `rally(building, resource=...)` / `rally(building)` | Rally point |
| 17 | `UPGRADE_TOWNHALL hqID` | `upgrade_townhall(hq)` | Raise the HQ tier |
| 18 | `UPGRADE_ARMY forgeID ATTACK\|HP` | `upgrade_army(forge, kind)` | Attack / health research |
| 19 | `RESEARCH_KNIGHT_CHARGE labID` | `research_knight_charge(lab)` | Wire charge research |
| 20 | `MINION_SET lane revision slot type` | `minion_set(lane, slot, type)` | Tier-2 minion upgrade |
| 21 | `MINION_ADD lane revision type` | `minion_add(lane, type)` | Add a minion slot |
| 22 | `MINION_MOVE lane revision from to` | `minion_move(lane, from, to)` | Reorder minions |
| 23 | `DELIVER_ITEM crateID workerID...` | `deliver_item(crate, workers)` | Deliver a hero's item |

Hero-only commands (`SKILL`, `CAST`, `UPGRADE_SKILL`, `BUY_ITEM`, `SELL_ITEM`, `PICKUP_CRATE`, `TRIBUTE`, `NUGGET`, `RECALL`) are not used in season 1. The connection commands (`MAP_READY`, `LOADED`, `LEAVE`, `PING`) and the practice server's `STEP` are in [practice-server.md](practice-server.md).

Type numbers are in [constants.py](../../burnquarter/constants.py) and [the type numbers in messages.md](messages.md#type-numbers).

---

## Unit control

### 1. MOVE x z id...

Walk to the point, ignoring enemies. Several units share formation spots around the point that do not overlap, keeping their current arrangement (units in front take front spots). A blocked point snaps to the closest free cell. On arrival the units **guard** (`GUARD`) the spot: they chase enemies that come close, fight, and come back.

- Who: your units that can move. Deployed steam artillery does not move (send `SIEGE 0` first).
- A worker stops building or gathering (it keeps what it carries).

### 2. ATTACK targetID id...

Chase and attack one target: an enemy unit or building, or a neutral jungle monster.

- **Only targets your team sees right now.** A target in fog is refused even if you know its ID.
- Units that cannot attack (no attack damage) are skipped.
- Deployed steam artillery only takes targets in range and does not chase.
- When the target dies or leaves sight, the units stop and go back to guarding.

### 3. ATTACK_MOVE x z id...

Walk to the point, fighting enemies met on the way. Buildings are hit only when no enemy unit is in range. Formation rules are as for MOVE. With wire charge researched, melee units charge on their own.

### 4. STOP id...

Drop all orders and guard the spot (attacking units). Cargo, construction sites and attack cooldowns stay. A wire charge in progress ends at once.

### 5. HOLD id...

Stand still and attack only enemies that come into range. Allies do not push the unit either.

### 6. SIEGE 1|0 id...

Deploy (1) or pack up (0) steam artillery (type 5).

- Deploying and packing take time; meanwhile the unit cannot move or attack. A unit already in that mode or switching is left alone (the switch does not restart).
- Deployed, it cannot move, its range is longer and it deals splash damage around the target. It cannot hit targets too close (inside its minimum range).
- The current mode comes in `SIEGE_STATE`, attack and range per mode in `STATS`.

### 7. TUNNEL tunnelID id...

Your units walk to the tunnel and, on touching its wall, appear in a free spot beside its partner tunnel.

- The tunnel and its partner must both be your team's and finished. Otherwise `ERR 연결된 땅굴이 없음` (no linked tunnel).
- Deployed steam artillery cannot use it. Units stand without orders after coming out.

## Resources

### 8. GATHER resourceID id...

Workers gather. What they gather counts in your stock (`STOCK`) only after they carry it to the closest finished dropoff (HQ or branch).

- **Trees**: a tree ID ([trees in messages.md](messages.md#trees-and-the-map)). One worker fits one tree at a time (walking there counts). If it is taken, the server sends the worker to a nearby tree. A tree that runs out disappears (`TREE id 0`) and the worker moves to a nearby one.
- **Oil**: the ID of your team's **finished** oil derrick (type 7). Workers gather from spots next to the derrick's wall.
- **Coal drill** (type 10): the ID of your team's finished coal drill. It gives wood without end.
- Unknown resources and enemy or unfinished buildings are ignored silently.
- State: while gathering, `STATE id GATHER amount resourceID ...`; while walking to and fro, `IDLE`. The library's `gatherers(resource)` remembers the last GATHER it sent, so it counts walking workers too.

### 9. RETURN dropoffID id...

Workers carrying cargo return it to the given finished HQ or branch of your team. If they were gathering, they go back to it afterwards. Empty-handed workers and unfinished or enemy buildings are refused (ignored).

## Construction

### 10. BUILD buildingType x z workerID

The worker builds a building there. Buildable types are the ones with a `BUILD_DEF` (2 to 11).

1. **When the command arrives** the server checks: your worker, resources (wood, oil), HQ tier (`REQUIRES_TIER`), prerequisite buildings (`REQUIRES BUILDING`), inside the map, not on a road. If any fails you get `ERR` and the worker keeps its old orders.
2. The server snaps the coordinates to the grid: the building's lower-left corner sits on a grid line, so an even side centers on a grid line and an odd side on a cell center (library: `map.snap_building`). Sizes come in `BODY BUILDING`.
3. An **oil derrick** (7) aimed inside an oil field (`map.oil_fields`) stands on that field's center. One derrick per field.
4. When the worker **arrives** next to the site the server checks again. Trees, terrain or buildings give `ERR 자리가 막힘` (site blocked); units standing there make it wait a moment. **The cost is paid now** (if you spent it while the worker walked, `ERR 자원 부족`, not enough resources). The library subtracts that cost from `self.wood` and `self.oil` while the worker walks.
5. When the site stands you get `BUILDING` and `CONSTRUCTION id 0`, and work goes on while the worker stays next to it. If the worker gets another order or dies, construction pauses (resume it with `CONSTRUCT`).
- Refusals (Korean text from the server): 지을 수 없는 건물 (not a buildable building), 지을 수 없는 유닛 (that unit cannot build), 자원 부족 (not enough resources), HQ N티어 필요 (HQ tier N needed), 선행 건물 필요 (prerequisite building needed), 맵 밖 (outside the map), 도로에는 건물을 지을 수 없습니다 (no buildings on roads), 시추탑은 유전 위에만… (derricks only on oil fields), 갈 수 없는 자리 (unreachable), 자리가 막힘 (site blocked).
- Take care not to block paths or production exits with buildings. A production building blocked on every side cannot let units out and waits. The library's `find_placement` leaves one free cell around a building by default.

### 11. CONSTRUCT buildingID workerID

Resume an unfinished building of your team at no extra cost. One worker builds a building at a time (`ERR 이미 짓는 중`, already being built). Finished or enemy buildings get `ERR 이어 지을 건물이 아님` (nothing to resume).

### 12. CANCEL_BUILD buildingID

Cancel an unfinished construction **you started** (you paid for) and get part of the cost back. The builder stops. Otherwise `ERR 본인이 시작한 미완성 공사만 취소할 수 있음` (you can only cancel your own unfinished constructions).

### 13. TUNNEL_EXIT tunnelID x z

Open the exit of a **finished** tunnel (11) of your team. The exit is a tunnel of the same size, finished at once at no cost.

- Only a tunnel without an exit yet (one exit per tunnel, no exit from an exit).
- The spot snaps to the grid as in BUILD and is checked the moment the command arrives: inside the map, not on a road, no terrain, buildings or units, and **in your team's sight now**.
- When one of the pair falls, the other falls too. Links come in `TUNNEL_LINK`.

## Production

### 14. TRAIN buildingID unitType

Put a unit in the production queue and **pay its cost and supply now**.

- Building: a finished production building of your team. The HQ (0) trains workers; the barracks (4) knights, archers and medics; the workshop (8) flame automatons, steam artillery and refuelers. The producing building type is the second value of `TRAIN_DEF`.
- Prerequisites (`REQUIRES UNIT`): medics need a finished forge, refuelers a finished research lab on your team.
- A queue holds at most 5 jobs per building. Not enough supply (`SUPPLY`) is refused; a queued job takes its supply at once.
- An HQ upgrading its tier cannot train.
- Finished units come out in a free spot around the building and walk to its rally point. Queues come in `QUEUE`.
- Refusals: 사용할 수 없는 생산 건물 (unusable production building), HQ 업그레이드 중에는 생산할 수 없음 (no training while the HQ upgrades), 생산할 수 없는 유닛 (cannot train that unit), 선행 건물 필요 (prerequisite needed), 대기열이 가득 참 (queue full), 인구 부족 (not enough supply), 자원 부족 (not enough resources).

### 15. CANCEL_TRAIN buildingID jobID

Cancel a job you queued and get its cost back. The job ID is the first value of `jobID:type:owner` in `QUEUE` (library: `building.queue[i].id`). Cancelling the first job resets its progress to 0.

### 16. RALLY buildingID MOVE x z | GATHER resourceID | CLEAR

Set a production building's rally point. You can set it while it is still being built.

- `MOVE x z`: new units walk there (outside the map is refused).
- `GATHER resourceID`: buildings that train workers (the HQ) only. New workers chop that tree.
- `CLEAR`: remove the rally point.
- The current value comes in `RALLY`.

## Research

### 17. UPGRADE_TOWNHALL hqID

Raise your team's HQ tier. Cost (wood, oil) and time are the last three values of `TEAM_TIER`. Tier 2 opens: workshop, research lab, coal drill, tunnel, tier-2 minion upgrades, stronger HQ and fortresses.

- Your team's finished HQ, and **its production queue must be empty**; while upgrading, that HQ cannot train workers.
- Both wood and oil must be there; nothing is taken if one is short.
- In the demo tier 2 is the last. If the HQ falls, an upgrade in progress is cancelled without refund; finished tiers stay.
- Refusals: 사용할 수 없는 HQ (unusable HQ), HQ 업그레이드가 이미 진행 중 (an upgrade is already running), HQ가 이미 N티어임 (the HQ is already tier N), 생산 대기열을 비운 뒤 HQ 업그레이드 가능 (empty the queue first), HQ 업그레이드 나무/기름 부족 (not enough wood / oil).

### 18. UPGRADE_ARMY forgeID ATTACK|HP

Research one level of attack or health at a finished forge (5). It applies to your team's lane minions and trained mercenaries (not workers). Cost, time and the maximum level are in `ARMY_UPGRADE`.

- One research at a time per forge, and one of each kind at a time per team.
- If the forge falls during research, it is cancelled without refund. Finished levels stay.

### 19. RESEARCH_KNIGHT_CHARGE labID

With HQ tier 2 and a finished research lab (9), research the knights' wire charge. Once per team. Its state comes in `KNIGHT_RESEARCH`, each knight's charge in `KNIGHT_CHARGE`.

## Minions

Each lane has a wave composition (a list of minion types), and minions come out in that composition at a fixed interval. The composition belongs to the team. All three commands take a `lane` (from 0, in `map.lanes` order) and a **revision** (the value in the latest `MINION_LANE`). With a stale revision you get `ERR 미니언 편성이 변경되었습니다…` (the composition changed) and the current composition (`MINION_LANE`), and nothing changes. The library fills in the revision for you. A changed composition applies **from the next wave**.

### 20. MINION_SET lane revision slot type

At HQ tier 2, turn one slot into a tier-2 minion, **once** (it cannot be undone). Melee (100) slot → furnace (103) or warden (104); ranged (101) slot → arc (105). Cost and the tier needed are in `MINION_UPGRADE`. Other types, slots already upgraded and the healer slot are refused.

### 21. MINION_ADD lane revision type

Add a slot with **magic stones** (`STOCK 3`). The price is `MINION_ADD_COST`, the types you can add `MINION_OPTION`, the most slots per lane `MINION_RULES`. Magic stones come from the central magic stone, big jungle nuggets and destroying enemy fortresses (when heroes get them, they go to the commander). The more slots, the less experience each minion kill in that lane gives (`MINION_XP_RULE`).

### 22. MINION_MOVE lane revision from to

Move the minion in slot `from` to slot `to`, shifting the ones between by one. Free. Example: `[100, 101, 102]` with 0→2 gives `[101, 102, 100]`.

## Support

### 23. DELIVER_ITEM crateID workerID...

An item a hero buys appears as a **crate** (`ITEM_CRATE`) near the base. When a commander's worker carries it to that hero, the hero equips it (the hero can also come and pick it up). The first able worker in the list goes.

- Only your team's crates nobody carries yet (carrier 0 in `ITEM_CRATE`). Others are ignored silently.
- If a worker carrying a crate dies, the enemy team gets extra experience and gold.
- The library's `deliver_item_crates()` sends the closest worker to each waiting crate. AI heroes buy items, so if nobody carries the crates your heroes stay weaker.
