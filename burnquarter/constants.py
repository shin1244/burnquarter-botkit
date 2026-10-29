"""Type numbers shared with the server. They never change meaning between versions.

Costs, sizes, build times and sight come from the server at connect time
(TRAIN_DEF, BUILD_DEF, BODY, SIGHT), so they are not copied here.
"""
from enum import IntEnum


class UnitType(IntEnum):
    WORKER = 0           # 일꾼
    KNIGHT = 1           # 검방병 (근접)
    ARCHER = 2           # 공압사수 (원거리)
    MEDIC = 3            # 돌팔이 의사 (생체 회복)
    FLAME_AUTOMATON = 4  # 화염기계 (공장)
    STEAM_ARTILLERY = 5  # 증기포격차 (공장, SIEGE로 전개)
    REFUELER = 6         # 급유 기계 (기계 회복)
    MINION_MELEE = 100
    MINION_RANGED = 101
    MINION_HEALER = 102
    MINION_FURNACE = 103  # 2티어 근접
    MINION_WARDEN = 104   # 2티어 근접
    MINION_ARC = 105      # 2티어 원거리
    HERO_WOLF = 200
    HERO_GOLEM = 201
    HERO_MARSHAL = 202
    HERO_RANGER = 203
    SIEGE_RAM = 300       # 공성추 (중앙 마석 보상)
    JUNGLE_BOAR = 400
    JUNGLE_TREANT = 401


class BuildingType(IntEnum):
    TOWN_HALL = 0     # HQ (시작 전용)
    FORTRESS = 1      # 요새 (시작 전용)
    STORE = 2         # 브랜치: 자원 반납
    SUPPLY = 3        # 숙소: 인구
    BARRACKS = 4      # 인력 사무소: 검방병·공압사수·돌팔이 의사
    FORGE = 5         # 비허가 실험실: 공격력·체력 연구
    TOWER = 6         # 감시탑
    OIL_DERRICK = 7   # 시추탑: 유전 중심 전용
    WORKSHOP = 8      # 공장 (HQ 2티어)
    RESEARCH_LAB = 9  # 기술연구소 (HQ 2티어, 공장 필요)
    COAL_DRILL = 10   # 석탄 시추기 (HQ 2티어)
    TUNNEL = 11       # 땅굴 (HQ 2티어)


class Resource(IntEnum):
    WOOD = 0
    OIL = 2
    MAGIC_STONE = 3


WORKER_TYPES = frozenset({UnitType.WORKER})
MERCENARY_TYPES = frozenset({
    UnitType.WORKER, UnitType.KNIGHT, UnitType.ARCHER, UnitType.MEDIC,
    UnitType.FLAME_AUTOMATON, UnitType.STEAM_ARTILLERY, UnitType.REFUELER,
})
ARMY_TYPES = MERCENARY_TYPES - WORKER_TYPES
MINION_TYPES = frozenset(t for t in UnitType if 100 <= t < 200)
HERO_TYPES = frozenset(t for t in UnitType if 200 <= t < 300)
DROPOFF_TYPES = frozenset({BuildingType.TOWN_HALL, BuildingType.STORE})
PUMP_TYPES = frozenset({BuildingType.OIL_DERRICK, BuildingType.COAL_DRILL})

# Unit activities in STATE.
IDLE, GUARD, HOLD, GATHER, ATTACK, BUILD, DASH, STUN, CHANNEL = (
    "IDLE", "GUARD", "HOLD", "GATHER", "ATTACK", "BUILD", "DASH", "STUN", "CHANNEL")

TICK_RATE = 30            # 초당 틱
MAX_UNITS_PER_COMMAND = 64  # 명령 한 줄에 담을 수 있는 유닛 수 (라이브러리가 나눠 보냄)
