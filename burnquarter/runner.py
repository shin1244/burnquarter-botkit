"""Starts a local practice server and plays one bot through a whole match.

    result = run_game(MyBot(), team=1, opponent="rule")

The server runs in lockstep: it waits for the bot's STEP after every step_ticks ticks,
so a slow bot never misses a tick and a match runs as fast as both sides compute.
connect() plays against a server you started yourself (docs/practice-server.md).
"""
from __future__ import annotations

import os
import platform
import socket
import subprocess
import sys
import threading
import time
import json
from dataclasses import dataclass, field

from .gamemap import GameMap
from .lang import say
from .state import GameState
from .wire import packet, read_lines

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_NAME = "burnquarter-server.exe" if os.name == "nt" else "burnquarter-server"


@dataclass
class Result:
    team: int            # The bot's team.
    winner: int          # 0 is a draw or time limit.
    reason: str          # BASE_DESTROYED, BOTH_BASES, TIME_LIMIT, or DISCONNECTED.
    seconds: int         # Game time.
    report: dict = field(default_factory=dict)  # The server's MATCH_RESULT (run_game only).
    wall_seconds: float = 0

    @property
    def outcome(self) -> str:
        if self.reason == "DISCONNECTED":
            return "error"
        if self.winner == 0:
            return "timeout" if self.reason == "TIME_LIMIT" else "draw"
        return "win" if self.winner == self.team else "loss"

    def __str__(self) -> str:
        return f"{self.outcome} (winner {self.winner}, {self.reason}, {self.seconds // 60}:{self.seconds % 60:02d})"


def find_file(*candidates: str) -> str | None:
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def default_server() -> str | None:
    return find_file(os.environ.get("BURNQUARTER_SERVER", ""), os.path.join(KIT_ROOT, "server", SERVER_NAME))


def default_map() -> str | None:
    # The kit ships maps/ next to the library; inside the server repository it is one level up.
    return find_file(os.path.join(KIT_ROOT, "maps", "test.json"), os.path.join(KIT_ROOT, "..", "maps", "test.json"))


def run_game(bot, *, team: int = 1, opponent: str = "rule", pilots: str = "rule", realtime: bool = False,
             time_limit: float = 30, server: str | None = None, map_path: str | None = None,
             replay: str | None = None, server_log: str | None = None, policies: str | None = None,
             verbose: bool = False) -> Result:
    """Plays one practice match on a fresh local server and returns the Result.

    team: 1 or 2. opponent / pilots: "rule" (rule bots) or "policy" (learned policies
    in policies/, when the release has them). pilots applies to both teams' AI pilots. time_limit: game
    minutes before TIME_LIMIT. replay: a .json path for tools/replay-viewer.html.
    """
    server = server or default_server()
    map_path = map_path or default_map()
    if not server:
        raise FileNotFoundError(say(f"서버 실행 파일이 없습니다: server/{SERVER_NAME} 또는 BURNQUARTER_SERVER",
                                    f"no server binary: server/{SERVER_NAME} or BURNQUARTER_SERVER"))
    if not map_path:
        raise FileNotFoundError(say("maps/test.json이 없습니다", "maps/test.json is missing"))
    args = [os.path.abspath(server), "-practice", str(team), "-listen", "127.0.0.1:0",
            "-map", os.path.abspath(map_path), "-max-duration", f"{int(time_limit * 60)}s"]
    if realtime:
        args.append("-practice-realtime")
    policies = policies or os.path.join(KIT_ROOT, "policies")
    for flag, choice, name in (("-rl-policy", opponent, "commander.json"), ("-rl-pilot-policy", pilots, "pilot.json")):
        if choice == "policy":
            path = os.path.join(policies, name)
            if not os.path.exists(path):
                raise FileNotFoundError(say(f"공식 정책 파일이 없습니다: {path}", f"no official policy file: {path}"))
            args += [flag, path]
        elif choice != "rule":
            raise ValueError(say(f"{flag}: rule 또는 policy", f"{flag}: rule or policy"))
    if replay:
        os.makedirs(os.path.dirname(os.path.abspath(replay)), exist_ok=True)
        args += ["-match-replay", os.path.abspath(replay)]
    _ensure_executable(args[0])

    log = open(server_log, "w", encoding="utf-8") if server_log else subprocess.DEVNULL
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=log, stdin=subprocess.DEVNULL,
                            text=True, encoding="utf-8")
    started = time.time()
    try:
        address = None
        for line in proc.stdout:
            if line.startswith("PRACTICE_READY"):
                address = line.split()[1]
                break
        if address is None:
            code = proc.wait()
            raise RuntimeError(say(f"연습 서버가 시작하지 못했습니다 (종료 코드 {code})",
                                   f"the practice server did not start (exit code {code})")
                               + (say(f", 로그: {server_log}", f", log: {server_log}") if server_log else ""))
        report = {}

        def read_stdout():  # Keep the pipe drained; keep the final report.
            for out in proc.stdout:
                if out.startswith("MATCH_RESULT "):
                    report.update(json.loads(out[len("MATCH_RESULT "):]))
        reader = threading.Thread(target=read_stdout, daemon=True)
        reader.start()
        host, port = address.rsplit(":", 1)
        result = connect(bot, host, int(port), map_path=map_path, verbose=verbose)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
        reader.join(timeout=5)
        result.report = report
        result.wall_seconds = time.time() - started
        return result
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if log is not subprocess.DEVNULL:
            log.close()


def _ensure_executable(path: str):
    if os.name != "nt" and not os.access(path, os.X_OK):
        os.chmod(path, os.stat(path).st_mode | 0o755)  # Zip files lose the executable bit.


def connect(bot, host: str = "127.0.0.1", port: int = 7777, *, map_path: str | None = None,
            ticket: str | None = None, verbose: bool = False) -> Result:
    """Plays the match on an already running practice server as a commander."""
    game_map = GameMap(map_path or default_map())
    state = GameState(game_map)
    bot.state = state
    sock = socket.create_connection((host, port))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    packets = sock.makefile("rb")
    send = lambda *commands: sock.sendall(b"".join(packet(command) for command in commands))
    next_step = None
    try:
        for line in read_lines(packets):
            keyword = state.handle(line)
            if keyword == "TICK_END":
                if next_step is not None and state.tick >= next_step:
                    next_step = _step(bot, state, send)
            elif keyword == "MAP":
                server_hash = line.split()[2]
                if server_hash != game_map.hash:
                    raise RuntimeError(say(f"맵 파일이 서버와 다릅니다: {game_map.path}",
                                               f"the map file differs from the server's: {game_map.path}"))
                send(f"MAP_READY {game_map.hash} " + (f"TICKET {ticket}" if ticket else "COMMANDER"))
            elif keyword == "WELCOME":
                if state.role != "COMMANDER":
                    raise RuntimeError(say(f"지휘관 자리가 아닙니다: {line.strip()}", f"not a commander seat: {line.strip()}"))
                send("LOADED")
            elif keyword == "MATCH_START":
                bot.on_start()
                next_step = _step(bot, state, send)
            elif keyword == "MATCH_END":
                winner, reason, seconds = state.result
                result = Result(state.team, winner, reason, seconds)
                send("LEAVE")
                bot.on_end(result)
                return result
            elif keyword == "ERR" and verbose:
                print(f"[{state.tick}] ERR {state.errors[-1]}", file=sys.stderr)
        result = Result(state.team, 0, "DISCONNECTED", state.tick // 30)
        bot.on_end(result)
        return result
    finally:
        sock.close()


def _step(bot, state: GameState, send) -> int:
    """Runs the bot's on_step and allows the server the next step_ticks ticks."""
    bot.errors, state.errors = state.errors, []
    bot._before_step()
    bot.on_step()
    state.deaths = []
    commands, bot._commands = bot._commands, []
    ticks = max(1, min(int(bot.step_ticks), 1800))
    commands.append(f"STEP {ticks}")
    send(*commands)
    return state.tick + ticks
