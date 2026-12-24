# The practice server

`server/burnquarter-server` (`.exe` on Windows) is the same program as the real match server. Run with `-practice`, it opens one match on this computer without a lobby. An outside bot joins the commander seat and the server AI plays the other five seats (two pilots on your team, the enemy commander and two enemy pilots). Rules, sight, messages and the result are the same as online.

`play.py` and `burnquarter.run_game()` start the server for you, so you usually do not need this page. Read it when you write a bot in another language or start the server yourself to debug.

## Running it

```text
burnquarter-server -practice 1 -listen 127.0.0.1:7777 -map maps/test.json
```

| Flag | Meaning |
|---|---|
| `-practice 1` | The team whose commander seat the outside bot takes. `2`, or `1,2` for two bots against each other. |
| `-listen address` | TCP address. `127.0.0.1:0` picks a free port. Default `:7777` (all addresses). |
| `-map path` | The map file. It must be the same file the bot reads. |
| `-max-duration 30m` | **Game-time** limit. After it, `MATCH_END 0 TIME_LIMIT`. Default 2 hours. |
| `-practice-realtime` | Run in real time (30 ticks a second). Lockstep by default. |
| `-rl-policy policies/commander.json` | The AI commander uses a learned policy. Without it, a rule bot (the 0.2.0 release has no policies). |
| `-rl-pilot-policy policies/pilot.json` | The AI pilots (both teams) use a learned policy. Without it, rule bots. |
| `-match-replay replays/a.json` | Save a replay at the end. Open a `.json` in `tools/replay-viewer.html` with its [파일 열기] (Open file) button (a path ending in `.gz` is gzipped). |
| `-load-timeout 90s` | Real time to wait for bots to connect and send `LOADED`. If no bot came by then, the server exits; if one of two bots came, the AI takes the empty seat and the match starts. |

When ready, it prints `PRACTICE_READY 127.0.0.1:port` on standard output. When the match ends it prints `MATCH_RESULT {json}` (level per team, pilot kills and deaths per seat) and exits once the bots leave. The log goes to standard error.

## Connecting

1. Connect over TCP; `MAP 4 <sha256>` arrives.
2. Send `MAP_READY <sha256> COMMANDER`. No ticket is needed; you take the first free commander seat. With no free seat or a different hash, the connection closes.
3. After the snapshot (`WORLD_READY`, `WELCOME …`, definitions, units) send `LOADED`.
4. The match starts with `MATCH_START`.
5. It ends with `MATCH_END`. Send `LEAVE` and close the connection.

If the connection drops, the AI keeps playing that seat; connect again the same way to take it back. If all bots stay disconnected for 2 minutes, the match ends. `PING` is a command that does nothing.

## Lockstep and STEP

By default the server advances **only as far as the bots allow**.

```text
STEP n        # you may advance n more ticks (1 to 1800)
```

- Right after `MATCH_START` the world stands still at tick 0. It moves from the first `STEP` (a `STEP` before `MATCH_START` is ignored).
- `STEP n` adds n to that connection's tick budget. While every connected bot has budget left, the server computes ticks back to back, spending one per tick. So with two bots (`-practice 1,2`) it goes at the slower one's pace.
- A bot usually waits for `TICK_END t` (t = the last tick it allowed), looks at the state, sends commands, then `STEP n`. Commands sent before `STEP` apply from the next tick, the same moment as a human client's commands.
- Slow thinking never makes you miss a tick. But practice results may differ from real-time play: online, the game goes on while your bot thinks. The library's default `step_ticks = 6` (0.2 s) is no finer than a human.
- Speed: the first 5 minutes take about 2 seconds, a whole match a few seconds to a few tens of seconds (not counting the bot's own time).
- With `-practice-realtime` a `STEP` does nothing, so the same bot code runs in both modes.

## Writing a bot in another language

It is TCP, so any language works. Commands and messages are both [binary packets](messages.md#packets): `burnquarter/schema.txt` is the table of every field, and `burnquarter/wire.py` is an example that converts them with it. The minimum:

```text
← MAP 4 3f2a…            → MAP_READY 3f2a… COMMANDER
← … WELCOME 1 1 COMMANDER → LOADED
← MATCH_START             → (commands) STEP 6
← … TICK_END 6            → (commands) STEP 6
← … TICK_END 12           → …
← MATCH_END 2 BASE_DESTROYED 702  → LEAVE
```

Messages are in [messages.md](messages.md), commands in [commands.md](commands.md). See `burnquarter/state.py` for how to fold them into a state. Text is UTF-8 (refusal reasons are Korean).

## Replays

Replays saved with `play.py --replay-dir replays` or `-match-replay replays/a.json` open in `tools/replay-viewer.html` in a browser with the [파일 열기] (Open file) button; the viewer is in Korean. It shows the whole map for both teams, unit positions and each team's economy every 0.5 s (more than a bot sees during the match).
