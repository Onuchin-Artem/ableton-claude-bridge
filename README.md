# ClaudeBridge: Claude Code and Ableton Live

A small local bridge that lets [Claude Code](https://claude.com/claude-code) read and edit the Live Set you have open: tracks, clips,
MIDI notes, devices and their settings, the mixer, sends and returns, grooves, tempo and transport.

```
Claude Code  ──MCP (stdio)──▶  server.py  ──TCP 127.0.0.1:19847──▶  ClaudeBridge Remote Script (inside Live)
your scripts ──client.send()───────────────────────────────────────▶
```

It grew out of one music project and is kept deliberately small: three Python files and a test.

## What it is made of

| Part | What it does |
|---|---|
| `ClaudeBridge/` | The Remote Script that runs inside Live. `__init__.py` is the socket server, `commands.py` the list of commands |
| `client.py` | One function, `send(command, params)`: a JSON line out, a JSON line back. For your own scripts |
| `server.py` | An MCP server for Claude Code with a tool for the common commands and `ableton_command` for all the others |
| `sync.py` | Command-line form of the two-way sync between part files and Live (see below) |
| `test_bridge.py` | Tests of the commands, the socket protocol and the tools against an imitation of Live |

Every command is listed in [COMMANDS.md](COMMANDS.md). Eleven ways of working with it, from trying chord progressions to mixing and
mastering, are in [WORKFLOWS.md](WORKFLOWS.md).

## Safety

- The Remote Script listens on `127.0.0.1` only. Nothing is reachable from another machine.
- It accepts a fixed list of commands. It never runs code that is sent to it, and there is no "evaluate" command.
- No telemetry, no network access of its own.
- It cannot save, close or open a Set. You save in Live.
- Each write command is one undo step in Live.

Anyone who can run programs on your machine can talk to the bridge while Live is open. That is the same trust as any local tool; keep it
in mind on a shared computer.

## Requirements

- Ableton Live 11 or 12 (developed and used with Live 12.2 on macOS; Arrangement clips need a recent Live 12).
- Python 3.10 or newer for the MCP server (`pip install -r requirements.txt`). `client.py` needs nothing beyond Python itself.

## Install

1. Get the repository and make an environment for the server:

   ```
   git clone https://github.com/Onuchin-Artem/ableton-claude-bridge.git
   cd ableton-claude-bridge
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   ```

2. Link the Remote Script into Live's User Library, so that Live runs what is in this folder:

   ```
   mkdir -p "$HOME/Music/Ableton/User Library/Remote Scripts"
   ln -s "$PWD/ClaudeBridge" "$HOME/Music/Ableton/User Library/Remote Scripts/ClaudeBridge"
   ```

   A plain copy works too, but then every change has to be copied again. On Windows the folder is
   `Documents\Ableton\User Library\Remote Scripts`.

3. Restart Live. In Settings → Link, Tempo & MIDI choose **ClaudeBridge** as a Control Surface, with Input and Output **None**.
   Live's status bar shows "ClaudeBridge ready (port 19847)".

4. Tell Claude Code about the server: put a file `.mcp.json` in your music project (see `mcp.example.json`) and start Claude Code in
   that folder. Approve the `ableton` server when asked.

Check it from a terminal: `python3 -c "import client; print(client.send('song_info'))"`.

## Using it

From Claude Code, the tools are named `ableton_...`: status, tracks, clips, reading and writing notes, clip and track properties,
grooves, tempo, transport, undo and redo, devices and their parameters, and `ableton_command(command, params)` for everything in
[COMMANDS.md](COMMANDS.md) that has no tool of its own.

From a script:

```python
import sys; sys.path.insert(0, "/path/to/ableton-claude-bridge")
import client

for t in client.send("list_tracks"):
    print(t["index"], t["name"], t["devices"])

# an EQ at the end of a track's chain, set as Live displays the values
client.send("setup_device", {"track": "Bass", "load": {"name": "EQ Eight", "where": "audio_effects"}, "name": "low cut",
                             "settings": {"1 Filter Type A": "High Pass 48dB", "1 Frequency A": 30, "1 Filter On A": "On"}})

# a clip of four beats with two notes in the Arrangement
client.send("set_notes", {"track": "Bass", "start": 16.0, "length": 4.0,
                          "notes": [{"pitch": 36, "start": 0.0, "duration": 1.0, "velocity": 100},
                                    {"pitch": 43, "start": 2.0, "duration": 1.0, "velocity": 90}]})
```

`client.send` raises `client.BridgeUnavailable` when Live cannot be reached and `RuntimeError` with Live's message when a command is refused.

## Things worth knowing

- **Addressing.** A track by name or index (use the index when names repeat); `"main"` for the main track and `"return:<name>"` for a
  return track where devices or the fader are meant. A clip by `slot` (Session row) or `start` (Arrangement position in beats).
- **Values as displayed.** `setup_device` takes each setting as Live shows it (`"On"`, `"1/8"`, `"Bell"`) or as a number in the shown
  unit (Hz, dB, ms, %); the bridge finds the raw value. A device loaded with `setup_device` is switched off while it is being set and
  placed at the end of the chain, so a half-set device is never heard.
- **Automation.** A script can see that a parameter is automated but can neither read nor draw the curve; Live offers no way.
  With Live stopped, moving the play position (`transport` with `position`) makes the automated read-out follow, so a curve can be
  sampled point by point. A fader or pan that carries automation is refused by `set_track`.
- **Live is busy sometimes.** It does not answer while it exports audio or shows a dialog; the command times out and nothing is changed.
- **Grooves.** Live applies a groove on a clip's own time line: a clip that starts between beats swings differently from one that
  starts on a beat.
- **Meters** are only meaningful while Live plays.

## Parts under version control (optional)

Live itself is not versioned. The server can keep musical parts as JSON files in `<project>/parts`, so that git is the history:

```json
{"track": "Melody", "slot": 0, "length": 16, "name": "…", "groove": "optional groove name", "notes": [[pitch, start, duration, velocity], …]}
```

(`"slot"` is a Session View row; use `"start": beats` for an Arrangement clip.) `<project>` is the folder the server is started in, or
the one named by the environment variable `ABLETON_BRIDGE_PROJECT`.

The bridge remembers what each part looked like, in the file and in Live, the last time the two agreed (`parts/.sync_state.json`, not
for git). From that it can tell which side changed:

| `part_status` says | Meaning | `parts_sync` does |
|---|---|---|
| in step | file and clip agree | nothing |
| changed in Live | the clip was edited by hand | updates the file from Live and commits it |
| changed in repo | the file was edited, or an older version checked out | writes the file into the clip |
| changed in both | conflict | nothing; reports it |
| not in Live | the clip does not exist | creates it from the file, if its track exists |
| differs, never synced | no record yet | nothing; reports it |

`part_push` refuses to overwrite a clip that changed in Live since the last sync unless `force=True`; `part_pull` saves a clip back
into its file or adopts a clip as a new part; `parts_untracked` lists MIDI clips no part file points at. Devices, mixer, automation and
audio clips are not synchronized: they live only in the Live Set.

## Adding a command

Add a function `name(song, Live, p)` to `ClaudeBridge/commands.py`, register it in `READ` or `WRITE`, add a case to `test_bridge.py`
and a row to `COMMANDS.md` (the tests check that every command is listed there). Then send `reload`: Live reads the commands file again,
no restart. Only a change to `ClaudeBridge/__init__.py` needs Live restarted.

The functions take the song, Live's module and a dictionary and return plain data, so they can be tested without Live:

```
.venv/bin/python test_bridge.py
```

The tests run against an imitation of Live. They cannot tell whether Live itself behaves as the imitation does; try a new command on a
scratch Set first.

## Limits

- No reading or writing of automation curves, no saving of the Set, no control of plug-in windows.
- Plug-in parameters are available only as far as Live exposes them (the plug-in's "Configure" list).
- Samples inside protected packs cannot be read from disk; the bridge loads them through Live's browser by name.
- One port, one Live. The port (19847) is fixed in `ClaudeBridge/__init__.py` and `client.py`.

## Licence and names

MIT, see [LICENSE](LICENSE). This is an independent project. It is not made, endorsed or supported by Ableton or by Anthropic;
"Ableton" and "Live" are trademarks of Ableton AG, "Claude" is a trademark of Anthropic.
