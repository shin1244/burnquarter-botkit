# Messages a bot receives

The server sends a bot **exactly** the messages it sends a human commander's client. There are no summary messages for bots. The library turns packets into lines (`burnquarter/wire.py`) and folds them into the current state (`bot.state`, `burnquarter/state.py`). If you parse them yourself, this document is the reference.

## Rules

- This document writes messages as lines of text, which is what the library turns the packets into. The bytes the server really sends are under [Packets](#packets).
- One message per line. The first word is the keyword; values are separated by spaces. Coordinates are decimals, most other values integers.
- **Ignore unknown keywords and unknown trailing values.** A new version never reorders existing values; it appends new values or adds new keywords.
- **Sight**: enemy units and buildings arrive only while they are in your team's sight (commander, pilots on your team, gears, buildings). Only trees and walls block sight, not buildings. Enemy construction, damage and destruction in fog are not sent.
- **State messages always carry the current value** (not a change). A new line for the same thing (usually an ID) replaces the old one. They come only when the value changes; `POS`, for example, only in ticks the unit moved.
- **Event messages** (`UNIT`, `HIDE`, `REMOVE`, `DEATH`, `BUILDING`, `MATCH_END` …) come exactly once.
- **Ticks**: the game runs 30 ticks a second. A tick's changes come between `TICK n` … `TICK_END n`. After `TICK_END n` the state for that tick is complete.

## Packets

Everything goes both ways as binary packets, `length (u32) + payload`, one after another. With the library you do not need to know this (`burnquarter/wire.py` converts them).

- **A packet from the server** is the messages of one tick, one after another. A message starts with its number. Below `0x20` its fields follow directly; from `0x20` on, the length of all its fields (`uv`) comes first. **Skip a number you do not know by that length.**
- **A packet from a bot** is one command: its number, then its fields.
- The numbers and fields are in [`burnquarter/schema.txt`](../../burnquarter/schema.txt), one line per message, with the field types explained at the top. It is the same table the server uses. For example, `10 MOVE x:f z:f units:[id:u]` is number 10, two `f32`, a count (`uv`) and that many unit IDs (`uv`).
- Only `POS` (number 3) has no fields in the table: count `uv`, then per unit [ID step `zz`, x `i16`, z `i16`]. The step is from the previous unit's ID (0 at first); coordinates are in cm (÷100).

Everything is little-endian. `uv` is a variable-length integer, 7 bits at a time from the low end (LEB128); `zz` is a zigzag `uv` (0, -1, 1, -2 … → 0, 1, 2, 3 …).

## Connection order

```text
server → MAP 4 <map sha256>
bot    → MAP_READY <map sha256> COMMANDER        (the practice server needs no ticket)
server → TREE …                                   (trees that differ from the map file)
server → WORLD_READY
server → WELCOME <my player ID> <team 1|2> COMMANDER
server → definitions, team state, stock, gears, buildings, visible units (snapshot)
bot    → LOADED
server → MATCH_START                              (once every participant sent LOADED)
server → TICK 1 … TICK_END 1 …                   (practice server lockstep: as far as the bot's STEP)
server → MATCH_END <winning team> <reason> <match seconds>
```

If the map hash differs, the server closes the connection. Do not edit `maps/test.json`. On reconnecting everything starts again from `MAP` and a snapshot gives the whole current state (the library does not reconnect).

## Match

| Message | Meaning |
|---|---|
| `MATCH_START` | The match starts. No ticks pass before it. |
| `MATCH_END winner reason seconds` | Winning team (0 is a draw); reason `BASE_DESTROYED` (enemy HQ destroyed), `BOTH_BASES` (both at once) or `TIME_LIMIT`; match length in seconds. Commands after it are ignored. |
| `TICK n` / `TICK_END n` | Start and end of tick n. |
| `ERR reason` | Why the server refused your command (Korean text). [commands.md](commands.md) translates the reasons. |
| `AWAY playerID 1\|0` | Whether the AI is playing that teammate's seat right now. |
| `SIGNAL senderID kind x z targetID` | A ping from a human teammate (`ATTACK`, `DANGER`, `GOING`, `CRATE`; target 0 when none). You can ignore it; a bot sends one with `signal()`. |

## Your commander

| Message | Library | Meaning |
|---|---|---|
| `WELCOME id team COMMANDER` | `state.player_id`, `state.team` | Your player ID and team. Your units have this ID as owner in `UNIT`. |
| `STOCK resource amount` | `bot.wood` / `bot.oil` / `bot.ether` | Stock. Resource 0 wood, 2 oil, 4 ether. |
| `CREW_TARGET count` | `state.crew_target` | How many workers the HQ keeps by itself (0 is off). |
| `TRAIN_TIME unitType secondsNow workers woodNow` | `state.train_times` | For units that get dearer and slower with your worker count (workers): time and wood if started now. Comes whenever it changes. |
| `ARMY_RALLY CLEAR` / `MOVE x z` / `FOLLOW pilotPlayerID` | `state.army_rally`, `state.army_rally_pilot` | Your shared army rally (used by army buildings without their own). With `FOLLOW` new army units escort that pilot. |
| `ESCORT pilotPlayerID count` | `state.escorts` | How many army units escort each of your pilots. |

## Units

| Message | Meaning |
|---|---|
| `UNIT type id owner x z team` | A unit came into sight (newborn ones too). Owner 0 is gears, siege rams and jungle monsters; team 0 is neutral jungle monsters. The unit's state lines follow. |
| `POS id x z` | Position. Only in ticks it moved. |
| `STATE id activity carrying focusID strikeCount carryType` | Activity: `IDLE` (standing or walking), `GUARD` (guarding after a move), `HOLD`, `GATHER` (gathering; focus = tree, pump building or ether), `ATTACK` (focus = target), `BUILD` (focus = building), `DASH`, `STUN`, `CHANNEL` (a pilot concentrating), `INSIDE` (in a building). Carry type 0 wood, 2 oil, 4 ether (0 when empty). The strike count goes up on every real swing. |
| `HP id hp max` | Health of a unit or building. |
| `STATS id damage range attackInterval speed sight armor` | Current combat values (research, buffs and site mode included). Range is measured between body edges. |
| `SHIELD id amount` | Shield. |
| `MANA id current max` | Mana (pilots, ASH). |
| `CONTROL id bits` | Crowd control: 1 stun, 2 root (cannot move), 4 silence, 8 disarm. |
| `SIEGE_STATE id MOBILE\|DEPLOYING\|DEPLOYED\|PACKING startTick endTick` | A heavy's mode: mobile, switching, site mode, packing up. The ticks are set only while switching. |
| `HEALING id targetID` | The ally an ASH is repairing (0 when resting). |
| `HIDE id` | Left sight. Also sent for your worker inside a derrick (`UNIT` when it comes out). The library removes it from `state.units`. |
| `DEATH id cause` | A unit in sight died (cause `BLADE`, `SHOT`, `FIRE`, `BLAST` …). This step's are in `state.deaths`. |
| `REMOVE id` | A unit or building you knew is gone (died, destroyed, cancelled). |

Pilot-only state (`EXP`, `PILOT_SKILLS`, `PILOT_ITEMS`, `COOLDOWN`, `SKILL_ACTIVE`, `WOLF`, `GOLEM`, `MARSHAL`, `RECALL`, `RESPAWN`, `TEAM_RESPAWN`) and effects (`SKILL`, `GEAR_HEAL`, `GEAR_ARC`, `RAM_IMPACT`) may come too. The library keeps the last line of each in `state.other[keyword]`.

## Buildings

| Message | Meaning |
|---|---|
| `BUILDING type id team x z yaw` | A building came into sight. Your team's buildings are always in sight. Buildings built in a match have yaw 0. |
| `BUILDING_HIDE id` | An enemy building left sight. The library moves it to `state.remembered_buildings` (it may be destroyed in fog). |
| `BUILDING_VISION id 1\|0` | Whether an enemy building's outer wall is in sight now. |
| `CONSTRUCTION id progress payer` | Construction progress 0 to 100; **100 is finished**. Buildings finished from the start (HQ, fortresses) never send it. |
| `QUEUE id progress jobID:type:owner:inside …` | Your team's production queue. inside is 1 once the worker who becomes the unit has walked into the building, 0 while it is on its way or the job waits for its turn (library: `job.inside`). Jobs are made in the order they were given; only the first calls its workers and loads, and progress is its percent. |
| `RALLY id CLEAR` / `MOVE x z` / `GATHER x z resourceID` | Rally point of your team's production building. |
| `PUMP_STAFF buildingID wanted working max` | Workers at your team's derrick or coal drill (`state.pump_staff`). `PUMP_CREWS` sets the wanted count. |
| `TUNNEL_LINK id partnerID` | Your team's tunnel's partner (0: no exit). |
| `STATE id ATTACK 0 targetID shotCount 0` | An attacking building fires. |

## Definitions

They come once, when you connect.

Costs, times and sizes may change between versions. Read these lines instead of writing numbers into your code.

| Message | Library | Meaning |
|---|---|---|
| `TRAIN_DEF unitType buildingType wood oil seconds workers perWorkerSeconds perWorkerWood` | `state.train_defs` | Units that can be trained. workers is how many workers become the unit (0: resources only). Production time runs once the workers and the cost loads are in the building. perWorkerSeconds and perWorkerWood are added for each worker you have; the sums come in `TRAIN_TIME` |
| `BUILD_DEF buildingType wood oil seconds` | `state.build_defs` | Buildings workers can build |
| `REQUIRES UNIT unitType buildings…` | `state.unit_requires` | Finished buildings needed to train it |
| `REQUIRES BUILDING buildingType buildings…` | `state.building_requires` | Finished buildings needed to build it |
| `REQUIRES_TIER BUILDING buildingType hqTier` | `state.building_tiers` | Team HQ tier needed to build it |
| `BODY UNIT type radius` / `BODY BUILDING type x z` | `state.unit_radius`, `state.building_size` | Body size (buildings: side lengths along X and Z) |
| `SIGHT UNIT\|BUILDING type sight` | `state.unit_sight`, `state.building_sight` | Base sight |
| `ABILITY …`, `PILOT_ABILITY …`, `MANA_COST …`, `ITEM_CATALOG count` + per item `id "key" "name" "description" cost tier previousItemID effectCount` + per effect `kind value` | `state.other` | Skill and item definitions (for pilots). Spaces inside the quotes are written `\u0020` |

## Team technology (public for both teams)

| Message | Meaning |
|---|---|
| `TEAM_TIER team tier hqID targetTier secondsLeft totalSeconds nextWood nextOil nextSeconds` | HQ tier. Target and times are 0 when nothing is in progress. The last three are the next tier's cost (0 at the top tier). |
| `ARMY_UPGRADE team attackLevel hpLevel percentPerLevel maxLevel` + for each kind `forgeID target secondsLeft totalSeconds nextWood nextOil nextSeconds` (attack, then health) | Forge research. In the library `state.army_upgrades[team]["ATTACK"]` etc. |
| `ITEM_RESEARCH team unlocked labID secondsLeft totalSeconds wood oil seconds discountPercent` | Pilot item discount research. In the library `state.item_research[team]` |
| `RAMMER_PLATE team unlocked forgeID secondsLeft totalSeconds wood oil seconds health armor` | Rammer plating research at the forge (more max health and armor). In the library `state.rammer_plate[team]` |
| `GEAR_UPGRADE_STEP type hp damage` | What one research level adds to gears |
| `TEAM_LEVEL team level`, `TEAM_EXP …` | Team level (shared by the pilots) |

## Gears (to your team's commander only)

| Message | Meaning |
|---|---|
| `GEAR_LANE lane revision count types…` | The lane's composition. Commands use this revision. |
| `GEAR_WAVE nextWaveTick` | Tick of the next wave (compare with TICK). |
| `GEAR_RULES maxSlots waveSeconds` | Most slots per lane and the time between waves |
| `GEAR_XP_RULE baseSlots percentLessPerSlot` | How much less experience that lane's gears give per slot above the base |
| `GEAR_ADD_COST resource amount` | Price of an extra slot (ether). |
| `GEAR_OPTION type resource …` | Types an extra slot can hold |
| `GEAR_UPGRADE type fromType tier radius percent resource amount …` | Tier-2 upgrade definitions and costs |

## Trees and the map

The map's terrain, trees, bases, lanes, oil fields and fortress spots are public, so they are read from the map file (`maps/test.json`; library: `bot.map`).

- `rows`: one character per 1 m cell. `rows[0]` is the row with the smallest Z, and each row's first character is the cell with the smallest X. Cell (cx, cz) covers x ∈ [originX + cx, originX + cx + 1).
- Characters: `#` not ground, `W` wall, `.` grass (buildable), `R` road (walkable but not buildable), `T` tree.
- **Trees**: a `T` cell covers `treeSize`×`treeSize` cells towards +X and +Z. **Tree ID = cz × map width + cx + 1** (of that `T` cell); the starting amount is `treeAmount`; its position is the center of the cells it covers. Only changed trees come as `TREE id amountLeft`; 0 means it was used up and its cells are open ground. It never grows back.
- **Zones**: workers gather only trees in your team's gathering zone. A cell holds one zone. The gathering zone comes to your team as `LOG_ZONE_ROW z x count …` (every run of zone cells in that row; no runs means none of that zone in the row), and the snapshot sends only rows with a zone (`state.logging_zone`).
- **Storage zone and piles**: the storage zone comes as `STORE_ZONE_ROW z x count …` (`state.storage_zone`). Wood and oil workers dropped come as `PILE id team type cx cz side amount loose`: your own piles always (`state.piles`), enemy piles only while in sight (`state.enemy_piles`; amount 0 when they leave sight); the pile covers side×side cells from (cx, cz) towards +X and +Z. Amount 0 means the pile is gone; loose 1 is a pile outside a storage zone (spilled beside an HQ because storage was full, or left where a zone was erased). A spill because storage was full also sends `STORE_FULL type buildingID` (at most every few seconds per type, `state.store_full`). For wood and oil `STOCK` equals the piles' total minus what haul loads have reserved (ether has no piles). A `PILE` amount includes its reserved part. No building can stand on a pile.
- **Raiding piles**: piles can be hit with `ATTACK`; auto-attack goes enemy units → buildings → piles. Hits destroy resources and lower `STOCK`. When your pile is hit you get `PILE_HIT pileID x z` (at most every few seconds per pile, `state.pile_hits`). Attack buildings shoot enemies hitting your piles in their range first.
- **Work board**: your team's construction, haul and pickup jobs come as `JOB jobID kind target x z crewID buildingID danger amount` (`state.jobs`, your team only). A build (kind 1) has the building type as target, the building centre as x z, the placed building's ID (0 before it stands), and the materials still to arrive as amount (`Job.extra`; construction starts at 0). A haul (kind 4, `Job.HAUL`) is one load of a build or production cost: the resource type as target, the pile as x z (the carrying worker once picked up), the production building it goes to as building ID (0: a build site), and the load as amount. A pickup (kind 5, `Job.PICKUP`) carries a loose pile back to storage, in the same form (building ID 0). Worker ID 0 means no worker has it yet. Danger 1 means its worker was just hit by an enemy (`Job.danger`); workers keep working when hit. When it ends or is cancelled, `JOB jobID 0` comes.
- **Roads**: `R` cells do not change walking speed, and nothing can be built on them.
- `bases`: HQ positions of team 1 and team 2. `lanes`: gear lane waypoints (from team 1's side to team 2's). `oilFields`: derrick spots (`center`). `towers`: fortress spots.

## Ether

| Message | Meaning |
|---|---|
| `ETHER id kind x z amount nextTick` | An ether vent (kind 0) or a dropped canister (kind 1). amount is the gas there now; nextTick announces an eruption coming there (0 for none). Everyone gets it, whatever they see (`state.ether`). |
| `ETHER_REMOVE id` | A dropped canister was picked up. Vents never go away. |

At a fixed interval gas erupts at one vent and stays until someone takes it all. A worker sent with `GATHER` fills a canister and `STOCK 4` rises when it reaches your HQ. The library's `gather_ether()` sends workers to the gas closest to your HQ.

## Item crates

| Message | Meaning |
|---|---|
| `ITEM_CRATE id pilotPlayerID itemID carrierID x z` | An item crate a pilot on your team bought. Carrier 0 means it is waiting. |
| `ITEM_CRATE_REMOVE id` | The crate was delivered or is gone. |

## Other

`TRIBUTE …` (central magic stone) and `NUGGET …` / `NUGGET_REMOVE` (jungle nuggets) are objectives pilots deal with. The library keeps the last line in `state.other`.

## Type numbers

Names as in [constants.py](../../burnquarter/constants.py).

| Unit | Number | | Building | Number |
|---|---|---|---|---|
| Worker (crew) | 0 | | Town hall (HQ) | 0 |
| Rammer (melee) | 1 | | Fortress | 1 |
| Nailer (ranged) | 2 | | (unused) | 2 |
| ASH (repair) | 3 | | (unused) | 3 |
| (unused) | 4 | | Hangar | 4 |
| Pour Cannon | 5 | | Forge | 5 |
| (unused) | 6 | | Tower | 6 |
| Gear melee, ranged, healer | 100, 101, 102 | | Oil derrick | 7 |
| Tier-2 gear furnace, warden, arc | 103, 104, 105 | | Workshop | 8 |
| Pilot wolf, golem, marshal, ranger | 200, 201, 202, 203 | | Research lab | 9 |
| Siege ram | 300 | | Coal drill | 10 |
| Jungle boar, treant | 400, 401 | | Tunnel | 11 |
