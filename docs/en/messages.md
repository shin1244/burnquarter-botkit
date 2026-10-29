# Messages a bot receives

The server sends a bot **exactly** the lines it sends a human commander's client. There are no summary messages for bots. The library (`burnquarter/state.py`) reads the lines and folds them into the current state (`bot.state`). If you parse them yourself, this document is the reference.

## Rules

- One message per line. The first word is the keyword; values are separated by spaces. Coordinates are decimals, most other values integers.
- **Ignore unknown keywords and unknown trailing values.** The server never reorders existing values; it appends new values or adds new keywords.
- **Sight**: enemy units and buildings arrive only while they are in your team's sight (commander, heroes on your team, minions, buildings). Only trees and walls block sight, not buildings. Enemy construction, damage and destruction in fog are not sent.
- **State messages always carry the current value** (not a change). A new line for the same thing (usually an ID) replaces the old one. They come only when the value changes; `POS`, for example, only in ticks the unit moved.
- **Event messages** (`UNIT`, `HIDE`, `REMOVE`, `DEATH`, `BUILDING`, `MATCH_END` …) come exactly once.
- **Ticks**: the game runs 30 ticks a second. A tick's changes come between `TICK n` … `TICK_END n`. After `TICK_END n` the state for that tick is complete.

## Connection order

```text
server → MAP 2 <map sha256>
bot    → MAP_READY <map sha256> COMMANDER        (the practice server needs no ticket)
server → TREE …                                   (trees that differ from the map file)
server → WORLD_READY
server → WELCOME <my player ID> <team 1|2> COMMANDER
server → definitions, team state, stock, supply, minions, buildings, visible units (snapshot)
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

## Your commander

| Message | Library | Meaning |
|---|---|---|
| `WELCOME id team COMMANDER` | `state.player_id`, `state.team` | Your player ID and team. Your units have this ID as owner in `UNIT`. |
| `STOCK resource amount` | `bot.wood` / `bot.oil` / `bot.magic_stones` | Stock. Resource 0 wood, 2 oil, 3 magic stones. |
| `SUPPLY used cap` | `bot.supply_used`, `bot.supply_cap` | Supply. Queued jobs count as used. Only finished HQs and supply buildings raise the cap. |

## Units

| Message | Meaning |
|---|---|
| `UNIT type id owner x z team` | A unit came into sight (newborn ones too). Owner 0 is minions, siege rams and jungle monsters; team 0 is neutral jungle monsters. The unit's state lines follow. |
| `POS id x z` | Position. Only in ticks it moved. |
| `STATE id activity carrying focusID strikeCount carryType` | Activity: `IDLE` (standing or walking), `GUARD` (guarding after a move), `HOLD`, `GATHER` (gathering; focus = tree or derrick), `ATTACK` (focus = target), `BUILD` (focus = building), `DASH`, `STUN`, `CHANNEL`. Carry type 0 wood, 2 oil (0 when empty). The strike count goes up on every real swing. |
| `HP id hp max` | Health of a unit or building. |
| `STATS id damage range attackInterval speed sight` | Current combat values (research and buffs included). Range is measured between body edges. |
| `SHIELD id amount` | Shield. |
| `MANA id current max` | Mana (heroes, medics). |
| `CONTROL id bits` | Crowd control: 1 stun, 2 root (cannot move), 4 silence, 8 disarm. |
| `SIEGE_STATE id MOBILE\|DEPLOYING\|DEPLOYED\|PACKING startTick endTick` | Steam artillery mode. The ticks are set only while switching. |
| `HEALING id targetID` | The ally a healer is mending (0 when resting). |
| `KNIGHT_CHARGE id unlocked nextTick startTick endTick targetID anchorX anchorZ` | A knight's wire charge. |
| `HIDE id` | Left sight. The library removes it from `state.units`. |
| `DEATH id cause` | A unit in sight died (cause `BLADE`, `SHOT`, `FIRE`, `BLAST` …). This step's are in `state.deaths`. |
| `REMOVE id` | A unit or building you knew is gone (died, destroyed, cancelled). |

Hero-only state (`EXP`, `HERO_SKILLS`, `HERO_ITEMS`, `COOLDOWN`, `SKILL_ACTIVE`, `WOLF`, `GOLEM`, `MARSHAL`, `RECALL`, `RESPAWN`, `TEAM_RESPAWN`) and effects (`SKILL`, `MINION_HEAL`, `MINION_ARC`, `RAM_IMPACT`) may come too. The library keeps the last line of each in `state.other[keyword]`.

## Buildings

| Message | Meaning |
|---|---|
| `BUILDING type id team x z yaw` | A building came into sight. Your team's buildings are always in sight. Buildings built in a match have yaw 0. |
| `BUILDING_HIDE id` | An enemy building left sight. The library moves it to `state.remembered_buildings` (it may be destroyed in fog). |
| `BUILDING_VISION id 1\|0` | Whether an enemy building's outer wall is in sight now. |
| `CONSTRUCTION id progress payer` | Construction progress 0 to 100; **100 is finished**. Buildings finished from the start (HQ, fortresses) never send it. |
| `QUEUE id progress jobID:type:owner …` | Your team's production queue. The first job is in production; progress is its percent. |
| `RALLY id CLEAR` / `MOVE x z` / `GATHER x z resourceID` | Rally point of your team's production building. |
| `TUNNEL_LINK id partnerID` | Your team's tunnel's partner (0: no exit). |
| `STATE id ATTACK 0 targetID shotCount 0` | An attacking building fires. |

## Definitions (once, on connecting)

Costs, times and sizes may change between versions. Read these lines instead of writing numbers into your code.

| Message | Library | Meaning |
|---|---|---|
| `TRAIN_DEF unitType buildingType wood oil supply seconds` | `state.train_defs` | Units that can be trained |
| `BUILD_DEF buildingType wood oil seconds supplyGiven` | `state.build_defs` | Buildings workers can build |
| `REQUIRES UNIT unitType buildings…` | `state.unit_requires` | Finished buildings needed to train it |
| `REQUIRES BUILDING buildingType buildings…` | `state.building_requires` | Finished buildings needed to build it |
| `REQUIRES_TIER BUILDING buildingType hqTier` | `state.building_tiers` | Team HQ tier needed to build it |
| `BODY UNIT type radius` / `BODY BUILDING type x z` | `state.unit_radius`, `state.building_size` | Body size (buildings: side lengths along X and Z) |
| `SIGHT UNIT\|BUILDING type sight` | `state.unit_sight`, `state.building_sight` | Base sight |
| `ABILITY …`, `HERO_ABILITY …`, `MANA_COST …`, `ITEM_CATALOG {json}` | `state.other` | Skill and item definitions (for heroes) |

## Team technology (public for both teams)

| Message | Meaning |
|---|---|
| `TEAM_TIER team tier hqID targetTier secondsLeft totalSeconds nextWood nextOil nextSeconds` | HQ tier. Target and times are 0 when nothing is in progress. The last three are the next tier's cost (0 at the top tier). |
| `ARMY_UPGRADE team attackLevel hpLevel percentPerLevel maxLevel` + for each kind `forgeID target secondsLeft totalSeconds nextWood nextOil nextSeconds` (attack, then health) | Forge research. In the library `state.army_upgrades[team]["ATTACK"]` etc. |
| `KNIGHT_RESEARCH team unlocked labID secondsLeft totalSeconds wood oil seconds triggerRange speedFactor cooldownSeconds` | Wire charge research |
| `MINION_UPGRADE_STEP type hp damage` | What one research level adds to minions |
| `TEAM_LEVEL team level`, `TEAM_EXP …` | Team level (shared by the heroes) |

## Minions (to your team's commander only)

| Message | Meaning |
|---|---|
| `MINION_LANE lane revision count types…` | The lane's composition. Commands use this revision. |
| `MINION_WAVE nextWaveTick` | Tick of the next wave (compare with TICK). |
| `MINION_RULES maxSlots waveSeconds` | |
| `MINION_XP_RULE baseSlots percentLessPerSlot` | |
| `MINION_ADD_COST resource amount` | Price of an extra slot (magic stones). |
| `MINION_OPTION type resource …` | Types an extra slot can hold |
| `MINION_UPGRADE type fromType tier radius percent resource amount …` | Tier-2 upgrade definitions and costs |

## Trees and the map

The map's terrain, trees, bases, lanes, oil fields and fortress spots are public, so they are read from the map file (`maps/test.json`; library: `bot.map`).

- `rows`: one character per 1 m cell. `rows[0]` is the row with the smallest Z, and each row's first character is the cell with the smallest X. Cell (cx, cz) covers x ∈ [originX + cx, originX + cx + 1).
- Characters: `#` not ground, `W` wall, `.` grass (buildable), `R` road (walkable but not buildable), `T` tree.
- **Trees**: a `T` cell covers `treeSize`×`treeSize` cells towards +X and +Z. **Tree ID = cz × map width + cx + 1** (of that `T` cell); the starting amount is `treeAmount`; its position is the center of the cells it covers. Only changed trees come as `TREE id amountLeft`; 0 means it is gone (those cells turn to grass you can walk on and build on).
- `bases`: HQ positions of team 1 and team 2. `lanes`: minion lane waypoints (from team 1's side to team 2's). `oilFields`: derrick spots (`center`). `towers`: fortress spots.

## Item crates

| Message | Meaning |
|---|---|
| `ITEM_CRATE id heroPlayerID itemID carrierID x z` | An item crate a hero on your team bought. Carrier 0 means it is waiting. |
| `ITEM_CRATE_REMOVE id` | The crate was delivered or is gone. |

## Other

`TRIBUTE …` (central magic stone) and `NUGGET …` / `NUGGET_REMOVE` (jungle nuggets) are objectives heroes deal with. The library keeps the last line in `state.other`.

## Type numbers

Names as in [constants.py](../../burnquarter/constants.py).

| Unit | Number | | Building | Number |
|---|---|---|---|---|
| Worker | 0 | | Town hall (HQ) | 0 |
| Knight (melee) | 1 | | Fortress | 1 |
| Archer (ranged) | 2 | | Store (branch, dropoff) | 2 |
| Medic | 3 | | Supply | 3 |
| Flame automaton | 4 | | Barracks | 4 |
| Steam artillery | 5 | | Forge | 5 |
| Refueler | 6 | | Tower | 6 |
| Minion melee, ranged, healer | 100, 101, 102 | | Oil derrick | 7 |
| Tier-2 minion furnace, warden, arc | 103, 104, 105 | | Workshop | 8 |
| Hero wolf, golem, marshal, ranger | 200, 201, 202, 203 | | Research lab | 9 |
| Siege ram | 300 | | Coal drill | 10 |
| Jungle boar, treant | 400, 401 | | Tunnel | 11 |
