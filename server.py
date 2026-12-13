"""MCP server: lets Claude Code read and edit the Live Set through the ClaudeBridge Remote Script.
Times are in beats (1 bar of 4/4 = 4 beats). Pitches are MIDI numbers: 60 is the C that Live calls C3.
A clip is addressed by track (name or index) plus either slot (Session View row, from 0) or start (Arrangement position in beats).
Musical parts can be kept as JSON files in <project>/parts so that git is the version history. parts_sync keeps files and clips in step in
both directions and never overwrites a hand edit made in Live: run it before changing parts and after the user has worked in Live.
<project> is the folder the server is started in, or the one named by the environment variable ABLETON_BRIDGE_PROJECT."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp.server.fastmcp import FastMCP
import client

ROOT = os.environ.get("ABLETON_BRIDGE_PROJECT") or os.getcwd(); PARTS = os.path.join(ROOT, "parts")      # the music project: where parts/ lives and where git commits go
mcp = FastMCP("ableton")

def _ref(track, slot, start):
    if (slot is None) == (start is None): raise ValueError("give exactly one of slot (Session) or start (Arrangement, in beats)")
    r = {"track": track}
    if slot is not None: r["slot"] = int(slot)
    else: r["start"] = float(start)
    return r
def _call(command, params=None):
    try: return client.send(command, params)
    except (client.BridgeUnavailable, RuntimeError) as e: return {"error": str(e)}

@mcp.tool()
def ableton_status() -> dict:
    """Check the connection to Live and return tempo, time signature, transport state, track count and the names of the grooves in the Groove Pool."""
    return _call("song_info")

@mcp.tool()
def ableton_tracks() -> list | dict:
    """List all tracks: index, name, whether MIDI, mute/solo, how many Session and Arrangement clips, and device names."""
    return _call("list_tracks")

@mcp.tool()
def ableton_clips(track: str | int) -> dict:
    """List the clips on one track (Session slots and Arrangement clips) with name, length, loop and groove."""
    return _call("list_clips", {"track": track})

@mcp.tool()
def ableton_get_notes(track: str | int, slot: int | None = None, start: float | None = None) -> dict:
    """Read all notes of a MIDI clip: pitch, start, duration, velocity, mute, probability."""
    return _call("get_notes", _ref(track, slot, start))

@mcp.tool()
def ableton_set_notes(track: str | int, notes: list, slot: int | None = None, start: float | None = None, length: float | None = None,
                      name: str | None = None, replace: bool = True) -> dict:
    """Write notes into a MIDI clip. notes: list of [pitch, start, duration, velocity] or of objects with those keys (plus optional mute, probability).
    replace=True removes the clip's existing notes first. If the clip does not exist it is created when length (beats) is given."""
    p = _ref(track, slot, start); p.update(notes=notes, replace=replace)
    if length is not None: p["length"] = length
    if name is not None: p["name"] = name
    return _call("set_notes", p)

@mcp.tool()
def ableton_create_clip(track: str | int, length: float, slot: int | None = None, start: float | None = None, name: str | None = None) -> dict:
    """Create an empty MIDI clip of the given length (beats) in a Session slot or at an Arrangement position."""
    p = _ref(track, slot, start); p["length"] = length
    if name is not None: p["name"] = name
    return _call("create_clip", p)

@mcp.tool()
def ableton_delete_clip(track: str | int, slot: int | None = None, start: float | None = None) -> dict:
    """Delete a clip."""
    return _call("delete_clip", _ref(track, slot, start))

@mcp.tool()
def ableton_set_clip(track: str | int, slot: int | None = None, start: float | None = None, name: str | None = None, looping: bool | None = None,
                     loop_start: float | None = None, loop_end: float | None = None, groove: str | None = None) -> dict:
    """Change clip properties. groove: the name of a groove in the Groove Pool, or "" to remove the groove."""
    p = _ref(track, slot, start)
    for k, v in (("name", name), ("looping", looping), ("loop_end", loop_end), ("loop_start", loop_start), ("groove", groove)):
        if v is not None: p[k] = v
    return _call("set_clip", p)

@mcp.tool()
def ableton_create_midi_track(name: str, index: int = -1) -> dict:
    """Create a MIDI track (index -1 = at the end)."""
    return _call("create_midi_track", {"name": name, "index": index})

@mcp.tool()
def ableton_delete_track(track: str | int) -> dict:
    """Delete a track with all its clips and devices (one undo step in Live). Reports which devices the track had."""
    return _call("delete_track", {"track": track})

@mcp.tool()
def ableton_duplicate_track(track: str | int, name: str | None = None) -> dict:
    """Duplicate a track with its devices, clips, mixer settings and automation. The copy lands right after the original."""
    p = {"track": track}
    if name is not None: p["name"] = name
    return _call("duplicate_track", p)

@mcp.tool()
def ableton_keep_pitches(track: str | int, pitches: list[int]) -> dict:
    """On one track, remove from every MIDI clip the notes whose pitch is not listed (to split a drum pattern across tracks)."""
    return _call("keep_pitches", {"track": track, "pitches": pitches})

@mcp.tool()
def ableton_set_track(track: str | int, name: str | None = None, mute: bool | None = None, solo: bool | None = None) -> dict:
    """Rename, mute or solo a track."""
    p = {"track": track}
    for k, v in (("name", name), ("mute", mute), ("solo", solo)):
        if v is not None: p[k] = v
    return _call("set_track", p)

@mcp.tool()
def ableton_tempo(bpm: float) -> dict:
    """Set the song tempo (this overrides tempo automation until re-enabled in Live)."""
    return _call("set_tempo", {"bpm": bpm})

@mcp.tool()
def ableton_transport(action: str | None = None, position: float | None = None) -> dict:
    """Playback: action is play, stop or continue; position (beats) moves the playhead first."""
    p = {}
    if action is not None: p["action"] = action
    if position is not None: p["position"] = position
    return _call("transport", p)

@mcp.tool()
def ableton_fire(track: str | int, slot: int) -> dict:
    """Launch a Session clip."""
    return _call("fire", {"track": track, "slot": slot})

@mcp.tool()
def ableton_stop_track(track: str | int) -> dict:
    """Stop all clips on a track."""
    return _call("stop_track", {"track": track})

@mcp.tool()
def ableton_undo() -> dict:
    """Undo the last change in Live (each bridge command is one undo step)."""
    return _call("undo")

@mcp.tool()
def ableton_redo() -> dict:
    """Redo in Live."""
    return _call("redo")

@mcp.tool()
def ableton_devices(track: str | int) -> list | dict:
    """List the devices and plug-ins on a track, in chain order."""
    return _call("list_devices", {"track": track})

@mcp.tool()
def ableton_device_params(track: str | int, device: str | int) -> dict:
    """Read every parameter of a device (name or index): current value, range and how Live displays it."""
    return _call("get_device", {"track": track, "device": device})

@mcp.tool()
def ableton_set_param(track: str | int, device: str | int, param: str | int, value: float) -> dict:
    """Set one parameter of a device. value is in the parameter's own range (see ableton_device_params); it is clamped to that range."""
    return _call("set_param", {"track": track, "device": device, "param": param, "value": value})

@mcp.tool()
def ableton_load_device(track: str | int, name: str, where: str | None = None) -> dict:
    """Load a device or plug-in onto a track by its name in Live's browser (e.g. "Reverb", "EQ Eight", "Operator", or a plug-in name).
    where narrows the search: audio_effects, instruments, midi_effects, plugins, max_for_live, user_library."""
    p = {"track": track, "name": name}
    if where: p["where"] = where
    return _call("load_device", p)

@mcp.tool()
def ableton_setup_device(track: str | int, settings: dict, device: str | int | None = None, load: str | None = None, where: str | None = None) -> dict:
    """Set several parameters of a device in one step. Each setting is given as Live displays it: text for switches and choices ("On", "1/8", "Notes"),
    a number for continuous ones in the displayed unit (Hz, %, ms, dB), e.g. {"L Division": "1/8", "L Offset": -22, "HP Freq": 200}.
    With load="Echo" the device is loaded onto the track first and only switched on once it is fully set, so a half-set device is never heard."""
    p = {"track": track, "settings": settings}
    if device is not None: p["device"] = device
    if load: p["load"] = dict({"name": load}, **({"where": where} if where else {}))
    return _call("setup_device", p)

@mcp.tool()
def ableton_delete_device(track: str | int, device: str | int) -> dict:
    """Remove a device from a track."""
    return _call("delete_device", {"track": track, "device": device})

@mcp.tool()
def ableton_grooves() -> list | dict:
    """List the grooves in the Set's Groove Pool with their settings (base: 0 = 1/4, 1 = 1/8, 2 = 1/8T, 3 = 1/16, 4 = 1/16T, 5 = 1/32)."""
    return _call("list_grooves")

@mcp.tool()
def ableton_load_groove(name: str) -> dict:
    """Load a groove file from the User Library's Grooves folder into the Set's Groove Pool, by name. Assign it to clips with ableton_set_clip(groove=...)."""
    return _call("load_groove", {"name": name})

@mcp.tool()
def ableton_command(command: str, params: dict | None = None) -> dict | list:
    """Send any bridge command by name. Use this for commands added to the Remote Script after this server started (see ableton_reload_bridge)."""
    return _call(command, params or {})

@mcp.tool()
def ableton_reload_bridge() -> dict:
    """Make the Remote Script inside Live re-read its commands file, so newly written commands work without restarting Live."""
    return _call("reload")

# ---------------------------------------------------------------- parts: files in ../parts, kept in step with clips in Live
import hashlib, subprocess, glob
STATE_NAME = ".sync_state.json"          # what each part looked like, in the file and in Live, the last time they were in step (not committed)

def _part_path(part):
    if not part.replace("_", "").replace("-", "").isalnum(): raise ValueError("part names use letters, digits, - and _ only")
    return os.path.join(PARTS, part + ".json")
def _part_names(): return sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(PARTS, "*.json")))
def _state():
    try: return json.load(open(os.path.join(PARTS, STATE_NAME)))
    except Exception: return {}
def _save_state(st):
    os.makedirs(PARTS, exist_ok=True); json.dump(st, open(os.path.join(PARTS, STATE_NAME), "w"), indent=1, sort_keys=True)
def _norm(notes):
    """notes in any accepted form -> sorted tuples, rounded so that tiny float differences do not count as changes"""
    out = []
    for n in notes:
        if isinstance(n, dict): out.append((int(n["pitch"]), round(float(n["start"]), 4), round(float(n["duration"]), 4), round(float(n.get("velocity", 100)), 1), bool(n.get("mute", False)), round(float(n.get("probability", 1.0)), 3)))
        else: out.append((int(n[0]), round(float(n[1]), 4), round(float(n[2]), 4), round(float(n[3]), 1), False, 1.0))
    return sorted(out)
def _hash(notes, length): return hashlib.sha1(json.dumps([_norm(notes), round(float(length), 4)]).encode()).hexdigest()[:16]
def _file_notes(live_notes):
    """Live's notes -> the compact form used in part files"""
    return [[n["pitch"], n["start"], n["duration"], n["velocity"]] if not n.get("mute") and n.get("probability", 1.0) == 1.0 else n for n in live_notes]
def _where(d): return {k: d[k] for k in ("track", "slot", "start") if k in d}
def _read_part(part): return json.load(open(_part_path(part)))
def _live(d):
    """the clip a part points at, as (notes, length), or (None, reason) if it is not there"""
    r = _call("get_notes", _where(d))
    if "error" in r: return None, r["error"]
    return r["notes"], r["clip"]["length"]

def _status_one(part, st):
    d = _read_part(part); fh = _hash(d["notes"], d["length"]); notes, info = _live(d)
    if notes is None: return {"part": part, "status": "not in Live", "detail": info}
    lh = _hash(notes, info); known = st.get(part)
    if lh == fh:
        st[part] = {"file": fh, "live": lh}; return {"part": part, "status": "in step"}
    if known is None: return {"part": part, "status": "differs, never synced", "notes_in_repo": len(d["notes"]), "notes_in_live": len(notes)}
    live_changed = lh != known["live"]; file_changed = fh != known["file"]
    status = "changed in both" if (live_changed and file_changed) else "changed in Live" if live_changed else "changed in repo"
    return {"part": part, "status": status, "notes_in_repo": len(d["notes"]), "notes_in_live": len(notes)}

@mcp.tool()
def part_status(part: str | None = None) -> list | dict:
    """Compare parts (files in parts/) with their clips in Live. For each: in step, changed in Live (edited by hand since the last sync),
    changed in repo (file edited, not yet pushed), changed in both (conflict), not in Live, or never synced. Changes nothing in Live or in the files."""
    try:
        st = _state(); out = [_status_one(p, st) for p in ([part] if part else _part_names())]; _save_state(st); return out
    except Exception as e: return {"error": str(e)}

@mcp.tool()
def part_push(part: str, force: bool = False) -> dict:
    """Write the part stored in parts/<part>.json into its clip in Live, replacing the clip's notes. Refuses if the clip was changed in Live
    since the last sync (so hand edits are not lost) unless force=True; pull it or run parts_sync first.
    File format: {"track": ..., "slot": n or "start": beats, "length": beats, "name": ..., "groove": optional, "notes": [[pitch, start, duration, velocity], ...]}"""
    try: d = _read_part(part)
    except Exception as e: return {"error": "cannot read the part: %s" % e}
    st = _state(); cur = _status_one(part, st)
    if cur["status"] in ("changed in Live", "changed in both", "differs, never synced") and not force:
        return {"error": "the clip in Live differs from the last synced version (%s). Pull it first with part_pull('%s'), or push with force=True to overwrite Live." % (cur["status"], part), "status": cur}
    p = dict(_where(d), notes=d["notes"], length=d["length"], name=d.get("name", part), replace=True)
    r = _call("set_notes", p)
    if "error" in r: return r
    if d.get("groove") is not None:
        g = _call("set_clip", dict(_where(d), groove=d["groove"]))
        if "error" in g: r["groove_error"] = g["error"]
    notes, length = _live(d)                                    # record what Live actually holds now
    st[part] = {"file": _hash(d["notes"], d["length"]), "live": _hash(notes, length) if notes is not None else _hash(d["notes"], d["length"])}; _save_state(st)
    return r

@mcp.tool()
def part_pull(part: str, track: str | int | None = None, slot: int | None = None, start: float | None = None) -> dict:
    """Save a clip from Live into parts/<part>.json. For a part that already exists, give only its name: its clip is read and the file updated
    (the file's own unpushed changes are replaced by what is in Live). For a new part, say where the clip is: track plus slot or start."""
    try:
        existing = os.path.exists(_part_path(part))
        if track is None:
            if not existing: return {"error": "no part named %r yet; give track and slot (or start) to adopt a clip" % part}
            d = _read_part(part)
        else: d = dict({"track": track}, **({"slot": slot} if slot is not None else {"start": start}))
        r = _call("get_notes", _where(d))
        if "error" in r: return r
        d.update(length=r["clip"]["length"], name=r["clip"]["name"] or d.get("name", part), notes=_file_notes(r["notes"]))
        if "groove" in r["clip"]: d["groove"] = r["clip"]["groove"]
        os.makedirs(PARTS, exist_ok=True); json.dump(d, open(_part_path(part), "w"), indent=1)
        st = _state(); h = _hash(d["notes"], d["length"]); st[part] = {"file": h, "live": h}; _save_state(st)
        return {"saved": os.path.relpath(_part_path(part), ROOT), "notes": len(d["notes"]), "new_part": not existing}
    except Exception as e: return {"error": str(e)}

def _git(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True)

@mcp.tool()
def parts_sync(commit: bool = True) -> dict:
    """Bring every part and its clip into step, without losing anything. Call this before changing parts and after the user has worked in Live.
    - changed in Live only  -> the file is updated from Live (and committed to git when commit=True, so the hand edit is in the history)
    - changed in repo only  -> the clip in Live is updated from the file
    - changed in both       -> nothing is touched; reported as a conflict to be decided
    - not in Live           -> the clip is created from the file if its track exists"""
    try:
        st = _state(); pulled = []; pushed = []; conflicts = []; problems = []; in_step = []
        for part in _part_names():
            cur = _status_one(part, st); _save_state(st); s_ = cur["status"]
            if s_ == "in step": in_step.append(part)
            elif s_ == "changed in Live":
                r = part_pull(part); (pulled if "error" not in r else problems).append(part if "error" not in r else {part: r["error"]}); st = _state()
            elif s_ in ("changed in repo", "not in Live"):
                r = part_push(part); (pushed if "error" not in r else problems).append(part if "error" not in r else {part: r["error"]}); st = _state()
            else: conflicts.append(cur)
        out = {"in_step": in_step, "updated_file_from_live": pulled, "updated_live_from_file": pushed, "conflicts": conflicts, "problems": problems}
        if commit and pulled:
            _git("add", "--", *[os.path.relpath(_part_path(p), ROOT) for p in pulled])
            c = _git("commit", "-m", "Sync from Live: " + ", ".join(pulled) + " edited by hand", "--", *[os.path.relpath(_part_path(p), ROOT) for p in pulled])
            out["committed"] = c.returncode == 0; out["commit_message"] = (c.stdout or c.stderr).strip().split("\n")[0]
        return out
    except Exception as e: return {"error": str(e)}

@mcp.tool()
def parts_untracked() -> list | dict:
    """List MIDI clips in Live that no part file points at, so they can be adopted with part_pull(part, track, slot or start)."""
    tracks = _call("list_tracks")
    if isinstance(tracks, dict): return tracks
    known = set()
    for part in _part_names():
        d = _read_part(part); known.add((str(d["track"]), "slot", d.get("slot")) if "slot" in d else (str(d["track"]), "start", round(float(d["start"]), 3)))
    out = []
    for t in tracks:
        if not t["midi"]: continue
        c = _call("list_clips", {"track": t["index"]})
        if "error" in c: continue
        for cl in c["session"]:
            if (t["name"], "slot", cl["slot"]) not in known and (str(t["index"]), "slot", cl["slot"]) not in known: out.append({"track": t["name"], "slot": cl["slot"], "name": cl["name"], "length": cl["length"]})
        for cl in c["arrangement"]:
            if not cl["is_midi"]: continue
            if (t["name"], "start", round(cl["start"], 3)) not in known and (str(t["index"]), "start", round(cl["start"], 3)) not in known: out.append({"track": t["name"], "start": cl["start"], "name": cl["name"], "length": cl["length"]})
    return out

if __name__ == "__main__":
    mcp.run()
