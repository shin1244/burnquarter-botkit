"""python play.py <bot.py> [--games N] ...: plays several practice matches and prints the record."""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import os
import sys

from . import lang
from .bot import Bot
from .lang import say
from .runner import run_game


def load_bot_class(path: str, name: str | None = None):
    spec = importlib.util.spec_from_file_location(os.path.splitext(os.path.basename(path))[0], path)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    spec.loader.exec_module(module)
    classes = [c for _, c in inspect.getmembers(module, inspect.isclass)
               if issubclass(c, Bot) and c is not Bot and c.__module__ == module.__name__]
    if name:
        classes = [c for c in classes if c.__name__ == name]
    if len(classes) != 1:
        found = ", ".join(c.__name__ for c in classes) or say("없음", "none")
        raise SystemExit(say(f"{path}: Bot을 상속한 클래스를 하나만 찾아야 합니다 (찾은 것: {found}). --bot 이름으로 고르세요",
                             f"{path}: expected exactly one Bot subclass (found: {found}). Pick one with --bot NAME"))
    return classes[0]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--lang" in argv[:-1]:  # Before building the help texts.
        lang.set_language(argv[argv.index("--lang") + 1])
    parser = argparse.ArgumentParser(prog="play.py", description=say(
        "로컬 연습 서버에서 봇을 여러 판 돌리고 승패를 출력합니다.",
        "Plays a bot in several matches on a local practice server and prints the record."))
    parser.add_argument("bot", help=say("Bot을 상속한 클래스가 있는 파이썬 파일 (예: examples/basic_macro.py)",
                                        "Python file with a Bot subclass (e.g. examples/basic_macro.py)"))
    parser.add_argument("--bot", dest="bot_class", help=say("파일에 봇 클래스가 여럿일 때 쓸 클래스 이름",
                                                            "class to use when the file has several bots"))
    parser.add_argument("--games", type=int, default=1, help=say("판 수 (기본 1)", "number of matches (default 1)"))
    parser.add_argument("--team", default="1", choices=["1", "2", "alternate"],
                        help=say("봇의 편. alternate는 판마다 바꿈", "the bot's team; alternate switches every match"))
    parser.add_argument("--opponent", default="rule", choices=["rule", "policy"],
                        help=say("상대 지휘관: 규칙 봇 또는 공식 학습 정책", "enemy commander: rule bot or the official learned policy"))
    parser.add_argument("--pilots", default="rule", choices=["rule", "policy"],
                        help=say("양 팀 AI 파일럿: 규칙 봇 또는 공식 학습 정책", "both teams' AI pilots: rule bots or the official learned policy"))
    parser.add_argument("--minutes", type=float, default=30,
                        help=say("게임 시간 제한(분). 넘으면 무승부 TIME_LIMIT", "game-time limit in minutes; a draw (TIME_LIMIT) after it"))
    parser.add_argument("--realtime", action="store_true",
                        help=say("실제 시간(초당 30틱)으로 진행", "run in real time (30 ticks a second)"))
    parser.add_argument("--replay-dir", help=say("판마다 리플레이 JSON을 저장할 폴더 (tools/replay-viewer.html로 재생)",
                                                 "folder for one replay JSON per match (open with tools/replay-viewer.html)"))
    parser.add_argument("--server-log", help=say("서버 로그를 저장할 파일", "file for the server log"))
    parser.add_argument("--server", help=say("서버 실행 파일 경로 (기본: server/burnquarter-server)",
                                             "server binary (default: server/burnquarter-server)"))
    parser.add_argument("--map", help=say("맵 파일 경로 (기본: maps/test.json)", "map file (default: maps/test.json)"))
    parser.add_argument("--verbose", action="store_true",
                        help=say("서버가 거절한 명령(ERR)을 출력", "print commands the server refused (ERR)"))
    parser.add_argument("--lang", choices=["ko", "en"], help=say("출력 언어 (기본: 시스템 언어)", "output language (default: system language)"))
    args = parser.parse_args(argv)

    bot_class = load_bot_class(args.bot, args.bot_class)
    record = {"win": 0, "loss": 0, "draw": 0, "timeout": 0, "error": 0}
    for game in range(1, args.games + 1):
        team = (1 if game % 2 else 2) if args.team == "alternate" else int(args.team)
        replay = os.path.join(args.replay_dir, f"game{game:03d}.json") if args.replay_dir else None
        result = run_game(bot_class(), team=team, opponent=args.opponent, pilots=args.pilots,
                          realtime=args.realtime, time_limit=args.minutes, server=args.server,
                          map_path=args.map, replay=replay, server_log=args.server_log, verbose=args.verbose)
        record[result.outcome] += 1
        print(say(f"{game:3d}판  {bot_class.__name__} ({team}팀) vs {args.opponent}: {result}  [{result.wall_seconds:.1f}초]",
                  f"game {game:3d}  {bot_class.__name__} (team {team}) vs {args.opponent}: {result}  [{result.wall_seconds:.1f} s]")
              + (say(f"  리플레이 {replay}", f"  replay {replay}") if replay else ""), flush=True)
    played = args.games
    draws, errors, rate = record["draw"] + record["timeout"], record["error"], 100 * record["win"] / played
    print("\n" + say(f"{bot_class.__name__}: {record['win']}승 {record['loss']}패 {draws}무"
                     + (f" {errors}오류" if errors else "") + f" / {played}판 (승률 {rate:.0f}%)",
                     f"{bot_class.__name__}: {record['win']} won, {record['loss']} lost, {draws} drawn"
                     + (f", {errors} errors" if errors else "") + f" / {played} game{'s' if played != 1 else ''} ({rate:.0f}% won)"))
