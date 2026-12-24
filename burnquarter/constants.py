"""Type numbers shared with the server. They never change meaning between versions.

Costs, sizes, build times and sight come from the server at connect time
(TRAIN_DEF, BUILD_DEF, BODY, SIGHT), so they are not copied here.
"""
from enum import IntEnum


class UnitType(IntEnum):
    CREW = 0             # 크루
    RAMMER = 1           # 램머 (근접 헤비)
    NAILER = 2           # 타카 (원거리 헤비)
    ASH = 3              # ASH (회복 헤비)
    # 4 was the flame automaton (화염기계), removed on 2026-12-21. The number is not reused.
    POUR_CANNON = 5      # 타설포 (공장. 현장 모드에서 범위 포격)
    # 6 was the refueler (급유 기계), removed on 2026-12-10. The number is not reused.
    GEAR_MELEE = 100
    GEAR_RANGED = 101
    GEAR_HEALER = 102
    GEAR_FURNACE = 103   # 2티어 근접
    GEAR_WARDEN = 104    # 2티어 근접
    GEAR_ARC = 105       # 2티어 원거리
    PILOT_WOLF = 200
    PILOT_GOLEM = 201
    PILOT_MARSHAL = 202
    PILOT_RANGER = 203   # 현상금 사냥꾼
    SIEGE_RAM = 300       # 공성추 (중앙 마석을 차지한 팀에게 나옴)
    JUNGLE_BOAR = 400
    JUNGLE_TREANT = 401

    # Names before the 2026-12-21 rename. Same numbers, kept so older bots still run.
    WORKER = 0
    KNIGHT = 1
    ARCHER = 2
    MEDIC = 3
    STEAM_ARTILLERY = 5
    MINION_MELEE = 100
    MINION_RANGED = 101
    MINION_HEALER = 102
    MINION_FURNACE = 103
    MINION_WARDEN = 104
    MINION_ARC = 105
    HERO_WOLF = 200
    HERO_GOLEM = 201
    HERO_MARSHAL = 202
    HERO_RANGER = 203


class BuildingType(IntEnum):
    TOWN_HALL = 0     # HQ (시작 전용)
    FORTRESS = 1      # 요새 (시작 전용)
    # 2 was the branch (브랜치), removed on 2026-12-10: crews drop loads on storage zones.
    # 3 was the supply house (숙소), removed with population on 2026-12-09.
    BARRACKS = 4      # 격납고: 램머·타카·ASH
    FORGE = 5         # 병기연구소: 공격력·체력 연구
    TOWER = 6         # 감시탑
    OIL_DERRICK = 7   # 시추탑: 유전 중심 전용
    WORKSHOP = 8      # 공장 (HQ 2티어)
    RESEARCH_LAB = 9  # 기술연구소 (HQ 2티어, 공장 필요)
    COAL_DRILL = 10   # 석탄 시추기 (HQ 2티어)
    TUNNEL = 11       # 땅굴 (HQ 2티어)


class Resource(IntEnum):
    WOOD = 0
    OIL = 2
    # 3 was the magic stone; commanders no longer get any.
    ETHER = 4  # 에테르: 맵 가운데 분출구에서 채취, 기어 슬롯을 사는 데 씀


CREW_TYPES = frozenset({UnitType.CREW})
COMMANDER_UNIT_TYPES = frozenset({  # Everything the commander produces: crews and heavies.
    UnitType.CREW, UnitType.RAMMER, UnitType.NAILER, UnitType.ASH,
    UnitType.POUR_CANNON,
})
ARMY_TYPES = COMMANDER_UNIT_TYPES - CREW_TYPES  # Heavies.
HEAVY_TYPES = ARMY_TYPES
GEAR_TYPES = frozenset(t for t in UnitType if 100 <= t < 200)
PILOT_TYPES = frozenset(t for t in UnitType if 200 <= t < 300)
# Names before the 2026-12-21 rename.
WORKER_TYPES, MERCENARY_TYPES = CREW_TYPES, COMMANDER_UNIT_TYPES
MINION_TYPES, HERO_TYPES = GEAR_TYPES, PILOT_TYPES
DROPOFF_TYPES = frozenset({BuildingType.TOWN_HALL})  # Where a full storage zone spills.
PUMP_TYPES = frozenset({BuildingType.OIL_DERRICK, BuildingType.COAL_DRILL})

# Unit activities in STATE.
IDLE, GUARD, HOLD, GATHER, ATTACK, BUILD, DASH, STUN, CHANNEL, INSIDE = (
    "IDLE", "GUARD", "HOLD", "GATHER", "ATTACK", "BUILD", "DASH", "STUN", "CHANNEL", "INSIDE")

TICK_RATE = 30            # 초당 틱
MAX_UNITS_PER_COMMAND = 64  # 명령 한 줄에 담을 수 있는 유닛 수 (라이브러리가 나눠 보냄)
