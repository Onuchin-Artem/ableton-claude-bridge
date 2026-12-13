"""Commands the bridge accepts. Pure functions of (song, Live module, params) so they can be tested outside Live.
A fixed list: nothing here runs code sent from outside. All times are in beats; pitches are MIDI numbers (60 = C3 in Live's naming)."""

class BridgeError(Exception):
    pass

def _track(song, ref):
    tracks = list(song.tracks)
    if isinstance(ref, int):
        if not 0 <= ref < len(tracks): raise BridgeError("no track with index %d (there are %d)" % (ref, len(tracks)))
        return tracks[ref]
    hits = [t for t in tracks if t.name == ref]
    if not hits: raise BridgeError("no track named %r; tracks are: %s" % (ref, ", ".join(t.name for t in tracks)))
    if len(hits) > 1: raise BridgeError("%d tracks are named %r; use the index" % (len(hits), ref))
    return hits[0]

def _arr_clips(track):
    try: clips = list(track.arrangement_clips)
    except Exception: return []                # group tracks (and main, returns) have no Arrangement clips and raise when asked
    return sorted(clips, key=lambda c: c.start_time)

def _clip(song, p, must_exist=True):
    """clip reference: {"track": name|index, "slot": n}  or  {"track": ..., "start": beats} (Arrangement clip starting there)"""
    track = _track(song, p["track"])
    if "slot" in p:
        slots = list(track.clip_slots)
        if not 0 <= p["slot"] < len(slots): raise BridgeError("track %r has %d slots" % (track.name, len(slots)))
        slot = slots[p["slot"]]
        if slot.has_clip: return track, slot, slot.clip
        if must_exist: raise BridgeError("slot %d of track %r is empty" % (p["slot"], track.name))
        return track, slot, None
    if "start" in p:
        for c in _arr_clips(track):
            if abs(c.start_time - float(p["start"])) < 1e-3: return track, None, c
        if must_exist: raise BridgeError("no Arrangement clip starts at beat %s on track %r" % (p["start"], track.name))
        return track, None, None
    raise BridgeError('a clip reference needs "slot" (Session) or "start" (Arrangement)')

def _note_dict(n):
    return {"pitch": int(n.pitch), "start": round(float(n.start_time), 6), "duration": round(float(n.duration), 6), "velocity": round(float(n.velocity), 2),
            "mute": bool(n.mute), "probability": round(float(getattr(n, "probability", 1.0)), 3), "velocity_deviation": round(float(getattr(n, "velocity_deviation", 0.0)), 2)}

def _clip_dict(c, slot=None):
    d = {"name": c.name, "length": round(float(c.length), 6), "is_midi": bool(c.is_midi_clip), "looping": bool(c.looping),
         "loop_start": round(float(c.loop_start), 6), "loop_end": round(float(c.loop_end), 6)}
    if slot is not None: d["slot"] = slot
    else: d["start"] = round(float(c.start_time), 6); d["end"] = round(float(c.end_time), 6)
    try: d["start_marker"] = round(float(c.start_marker), 6)          # which point of the clip's content plays at the clip's start
    except Exception: pass
    if getattr(c, "muted", False): d["muted"] = True
    g = getattr(c, "groove", None)
    if g is not None and getattr(c, "has_groove", True): d["groove"] = g.name
    if not c.is_midi_clip:
        try: d["file"] = str(c.file_path)
        except Exception: pass
    return d

def _as_notes(notes):
    out = []
    for n in notes:
        if isinstance(n, (list, tuple)): n = dict(zip(("pitch", "start", "duration", "velocity"), n))
        if not 0 <= int(n["pitch"]) <= 127: raise BridgeError("pitch %s out of range" % n["pitch"])
        if float(n["duration"]) <= 0: raise BridgeError("note duration must be positive")
        out.append(n)
    return out

# ---------------------------------------------------------------- reading
def ping(song, Live, p):
    return {"ok": True, "bridge": "ClaudeBridge", "version": 1}

def song_info(song, Live, p):
    return {"tempo": round(float(song.tempo), 4), "signature": "%d/%d" % (song.signature_numerator, song.signature_denominator), "is_playing": bool(song.is_playing),
            "position_beats": round(float(song.current_song_time), 4), "tracks": len(list(song.tracks)), "scenes": len(list(song.scenes)),
            "grooves": [g.name for g in getattr(song.groove_pool, "grooves", [])],
            "file": str(getattr(song, "file_path", "") or ""), "name": str(getattr(song, "name", "") or ""), "start_marker": _start_marker(song),
            "locators": sorted([round(float(c.time), 4), c.name] for c in getattr(song, "cue_points", []))}

def list_tracks(song, Live, p):
    out = []
    for i, t in enumerate(song.tracks):
        out.append({"index": i, "name": t.name, "midi": bool(t.has_midi_input), "mute": bool(t.mute), "solo": bool(t.solo),
                    "session_clips": sum(1 for s in t.clip_slots if s.has_clip), "arrangement_clips": len(_arr_clips(t)),
                    "devices": [d.name for d in t.devices]})
    return out

def list_clips(song, Live, p):
    track = _track(song, p["track"])
    return {"track": track.name, "session": [_clip_dict(s.clip, i) for i, s in enumerate(track.clip_slots) if s.has_clip],
            "arrangement": [_clip_dict(c) for c in _arr_clips(track)]}

def get_notes(song, Live, p):
    track, slot, clip = _clip(song, p)
    if not clip.is_midi_clip: raise BridgeError("that clip is audio, not MIDI")
    notes = clip.get_notes_extended(0, 128, -1e6, 2e6)
    return {"clip": _clip_dict(clip, p.get("slot") if "slot" in p else None), "notes": sorted((_note_dict(n) for n in notes), key=lambda n: (n["start"], n["pitch"]))}

# ---------------------------------------------------------------- writing
def _write(Live, clip, notes, replace):
    if not clip.is_midi_clip: raise BridgeError("that clip is audio, not MIDI")
    if replace: clip.remove_notes_extended(0, 128, -1e6, 2e6)
    specs = tuple(Live.Clip.MidiNoteSpecification(pitch=int(n["pitch"]), start_time=float(n["start"]), duration=float(n["duration"]),
                                                  velocity=float(n.get("velocity", 100)), mute=bool(n.get("mute", False)),
                                                  probability=float(n.get("probability", 1.0)), velocity_deviation=float(n.get("velocity_deviation", 0.0))) for n in notes)
    if specs: clip.add_new_notes(specs)
    return len(specs)

def set_notes(song, Live, p):
    """write notes into a clip; replace=True (default) removes what was there first. Creates the clip if "length" is given and it is missing."""
    notes = _as_notes(p.get("notes", []))
    track, slot, clip = _clip(song, p, must_exist=False)
    created = False
    if clip is None:
        if "length" not in p: raise BridgeError('the clip does not exist; give "length" (beats) to create it')
        clip = _create(track, slot, p); created = True
    n = _write(Live, clip, notes, p.get("replace", True))
    if "name" in p: clip.name = p["name"]
    return {"written": n, "created": created, "clip": _clip_dict(clip, p.get("slot") if "slot" in p else None)}

def _create(track, slot, p):
    if not track.has_midi_input: raise BridgeError("track %r is not a MIDI track" % track.name)
    length = float(p["length"])
    if slot is not None:
        slot.create_clip(length); return slot.clip
    if not hasattr(track, "create_midi_clip"): raise BridgeError("this version of Live cannot create Arrangement clips from a script; use a Session slot")
    track.create_midi_clip(float(p["start"]), length)
    for c in _arr_clips(track):
        if abs(c.start_time - float(p["start"])) < 1e-3: return c
    raise BridgeError("the Arrangement clip was not created")

def create_clip(song, Live, p):
    track, slot, clip = _clip(song, p, must_exist=False)
    if clip is not None: raise BridgeError("there is already a clip there")
    clip = _create(track, slot, p)
    if "name" in p: clip.name = p["name"]
    return _clip_dict(clip, p.get("slot") if "slot" in p else None)

def delete_clip(song, Live, p):
    track, slot, clip = _clip(song, p)
    if slot is not None: slot.delete_clip()
    else: track.delete_clip(clip)
    return {"deleted": True}

def duplicate_clip(song, Live, p):
    """copy an Arrangement clip (MIDI or audio, with everything it holds) to another place on the same track: {"track", "start", "to": beats}"""
    track, slot, clip = _clip(song, p)
    if slot is not None: raise BridgeError("give the Arrangement clip by its start beat")
    track.duplicate_clip_to_arrangement(clip, float(p["to"]))
    for c in _arr_clips(track):
        if abs(c.start_time - float(p["to"])) < 1e-3: return _clip_dict(c)
    raise BridgeError("the copy was not created")

def set_clip(song, Live, p):
    """change clip properties: name, looping, loop_start, loop_end, groove (a groove name from the Groove Pool; a groove cannot be removed from a script)"""
    track, slot, clip = _clip(song, p)
    for key in ("name", "looping", "loop_end", "loop_start", "start_marker", "muted"):      # muted = the clip is deactivated: it stays in place, silent
        if key in p: setattr(clip, key, p[key])
    if "groove" in p:
        if p["groove"] in ("", None): raise BridgeError("Live does not let a script remove a clip's groove; choose None in the clip's Groove chooser in Live")
        else:
            hits = [g for g in song.groove_pool.grooves if g.name == p["groove"]]
            if not hits: raise BridgeError("no groove named %r in the Groove Pool; it has: %s" % (p["groove"], ", ".join(g.name for g in song.groove_pool.grooves) or "nothing"))
            clip.groove = hits[0]
    return _clip_dict(clip, p.get("slot") if "slot" in p else None)

def create_midi_track(song, Live, p):
    song.create_midi_track(int(p.get("index", -1)))
    track = list(song.tracks)[int(p["index"])] if int(p.get("index", -1)) >= 0 else list(song.tracks)[-1]
    if "name" in p: track.name = p["name"]
    return {"index": list(song.tracks).index(track), "name": track.name}

def duplicate_track(song, Live, p):
    """duplicate a track with its devices, clips, mixer settings and automation; the copy lands right after it. Optional "name" for the copy."""
    track = _track(song, p["track"]); i = list(song.tracks).index(track)
    song.duplicate_track(i)
    copy = list(song.tracks)[i + 1]
    if "name" in p: copy.name = p["name"]
    return {"index": i + 1, "name": copy.name, "source_index": i, "tracks": len(list(song.tracks))}

def keep_pitches(song, Live, p):
    """on one track, remove from every MIDI clip (Arrangement and Session) the notes whose pitch is not in "pitches"; the notes kept are not touched"""
    track = _track(song, p["track"]); keep = set(int(x) for x in p["pitches"])
    if not track.has_midi_input: raise BridgeError("track %r is not a MIDI track" % track.name)
    drop = [n for n in range(128) if n not in keep]; ranges = []
    for n in drop:
        if ranges and ranges[-1][0] + ranges[-1][1] == n: ranges[-1][1] += 1
        else: ranges.append([n, 1])
    out = []
    clips = [c for c in _arr_clips(track)] + [s.clip for s in track.clip_slots if s.has_clip]
    for c in clips:
        if not c.is_midi_clip: continue
        before = len(c.get_notes_extended(0, 128, -1e6, 2e6))
        for lo, span in ranges: c.remove_notes_extended(lo, span, -1e6, 2e6)
        out.append({"clip": c.name, "before": before, "after": len(c.get_notes_extended(0, 128, -1e6, 2e6))})
    return {"track": track.name, "kept_pitches": sorted(keep), "clips": out}

def delete_track(song, Live, p):
    """delete a track (by name or index) with everything on it; one undo step in Live"""
    track = _track(song, p["track"]); name = track.name; devices = [d.name for d in track.devices]
    song.delete_track(list(song.tracks).index(track))
    return {"deleted": name, "devices_it_had": devices, "tracks_left": len(list(song.tracks))}

def set_track(song, Live, p):
    """change a track: name, mute, solo, arm; "volume" in dB as the fader shows it; "pan" as Live shows it ("C", "15L", "25R");
    "input" = {"type": text, "channel": text} picks the input routing by the names Live shows (part of the name is enough).
    "track": "main" addresses the main track (volume and pan only). A fader or pan that carries automation is refused."""
    track = song.master_track if p["track"] == "main" else _track_or_main(song, p["track"])      # "return:<name>" addresses a return track
    def free(q, what):
        if int(getattr(q, "automation_state", 0)) != 0: raise BridgeError("the %s of %r is automated; change the automation in Live instead" % (what, track.name))
        return q
    if "volume" in p: q = free(track.mixer_device.volume, "volume"); q.value = _value_for(q, float(p["volume"]))
    if "pan" in p:
        q = free(track.mixer_device.panning, "pan"); t = str(p["pan"]).strip().upper()
        if t == "C": q.value = 0.0
        elif t[-1:] in ("L", "R") and t[:-1].isdigit() and int(t[:-1]) <= 50: q.value = (-1 if t[-1] == "L" else 1) * int(t[:-1]) / 50.0
        else: raise BridgeError("pan is given as Live shows it: C, 15L, 25R (up to 50)")
    if p["track"] == "main": return {"name": track.name, "volume": track.mixer_device.volume.str_for_value(track.mixer_device.volume.value), "pan": track.mixer_device.panning.str_for_value(track.mixer_device.panning.value)}
    for key in ("name", "mute", "solo"):
        if key in p: setattr(track, key, p[key])
    if "input" in p:
        want = p["input"]
        for key, attr, avail in (("type", "input_routing_type", "available_input_routing_types"), ("channel", "input_routing_channel", "available_input_routing_channels")):
            if key not in want: continue
            options = list(getattr(track, avail)); hits = [o for o in options if o.display_name == want[key]] or [o for o in options if want[key].lower() in o.display_name.lower()]
            if len(hits) != 1: raise BridgeError("input %s %r matches %d of: %s" % (key, want[key], len(hits), ", ".join(o.display_name for o in options)))
            setattr(track, attr, hits[0])
    if "arm" in p: track.arm = p["arm"]      # after the routing: Live disarms a track when its input changes
    out = {"name": track.name, "mute": bool(track.mute), "solo": bool(track.solo)}
    if "volume" in p: out["volume"] = track.mixer_device.volume.str_for_value(track.mixer_device.volume.value)
    if "pan" in p: out["pan"] = track.mixer_device.panning.str_for_value(track.mixer_device.panning.value)
    if getattr(track, "can_be_armed", False): out["arm"] = bool(track.arm)
    if "input" in p: out["input"] = {"type": track.input_routing_type.display_name, "channel": track.input_routing_channel.display_name}
    return out

def create_audio_clip(song, Live, p):
    """put an audio file on an audio track in the Arrangement at "start" (beats). "warp": false plays it at its own speed whatever the tempo does; "name" names the clip."""
    track = _track(song, p["track"]); start = float(p["start"])
    if getattr(track, "has_midi_input", False): raise BridgeError("track %r is a MIDI track" % track.name)
    if not hasattr(track, "create_audio_clip"): raise BridgeError("this version of Live cannot place audio files from a script")
    import os
    if not os.path.isfile(p["path"]): raise BridgeError("no such file: %s" % p["path"])
    before = list(track.arrangement_clips); track.create_audio_clip(p["path"], start)
    new = [c for c in track.arrangement_clips if not any(c == o for o in before)]
    if len(new) != 1: raise BridgeError("the clip did not arrive on the track")
    clip = new[0]
    if "warp" in p and hasattr(clip, "warping"): clip.warping = bool(p["warp"])
    if p.get("name"): clip.name = p["name"]
    return {"track": track.name, "start": clip.start_time, "end": clip.end_time, "name": clip.name, "warping": bool(getattr(clip, "warping", False))}

def probe_automation(song, Live, p):
    """read-only: what this version of Live offers a script for automation on a parameter of a track's device, seen from an Arrangement clip of that track. Changes nothing."""
    track = _track(song, p["track"]); dev = _device(track, p["device"]); q = _param(dev, p["param"]); out = {"parameter": q.name, "automation_state": int(getattr(q, "automation_state", -1))}
    names = lambda o: sorted(n for n in dir(o) if any(w in n.lower() for w in ("autom", "envelope", "breakpoint")))
    out["on_parameter"] = names(q); out["on_track"] = names(track); out["on_song"] = names(song); out["on_device"] = names(dev)
    clips = [c for c in track.arrangement_clips if c.start_time <= float(p.get("at", 0.0)) < c.end_time] or list(track.arrangement_clips)[:1]
    if clips:
        c = clips[0]; out["clip"] = {"start": c.start_time, "end": c.end_time, "names": names(c)}
        try:
            env = c.automation_envelope(q); out["clip"]["envelope"] = None if env is None else {"type": type(env).__name__, "names": sorted(n for n in dir(env) if not n.startswith("_"))}
            if env is not None and hasattr(env, "value_at_time"): out["clip"]["values"] = [[t, env.value_at_time(t)] for t in p.get("times", [])]
        except Exception as e: out["clip"]["envelope_error"] = str(e)
    return out

def create_return(song, Live, p):
    """add a return track at the end of the returns and name it"""
    before = len(song.return_tracks); song.create_return_track(); rets = list(song.return_tracks)
    if len(rets) != before + 1: raise BridgeError("Live did not add a return track")
    if p.get("name"): rets[-1].name = p["name"]
    return {"name": rets[-1].name, "index": len(rets) - 1, "returns": [t.name for t in rets]}

def set_send(song, Live, p):
    """how much of a track goes to a return: "send" is the return's name or position, "db" the level as Live shows it, or "off": true. An automated send is refused."""
    track = _track_or_main(song, p["track"]); rets = list(song.return_tracks); k = rets.index(_return(song, str(p["send"]))); sends = list(track.mixer_device.sends)
    if k >= len(sends): raise BridgeError("track %r has no send %d" % (track.name, k))
    q = sends[k]
    if int(getattr(q, "automation_state", 0)) != 0: raise BridgeError("that send of %r is automated; change the automation in Live instead" % track.name)
    q.value = float(q.min) if p.get("off") else _value_for(q, float(p["db"]))
    return {"track": track.name, "send": rets[k].name, "shown": q.str_for_value(q.value)}

def create_audio_track(song, Live, p):
    song.create_audio_track(-1); track = list(song.tracks)[-1]
    if "name" in p: track.name = p["name"]
    return {"index": len(list(song.tracks)) - 1, "name": track.name}

def record_slot(song, Live, p):
    """start recording into an empty Session slot of an armed track (this also starts playback from the current position)"""
    track = _track(song, p["track"]); slot = list(track.clip_slots)[int(p.get("slot", 0))]
    if slot.has_clip: raise BridgeError("that slot already has a clip")
    if not track.arm: raise BridgeError("track %r is not armed" % track.name)
    slot.fire(); return {"recording_into": track.name, "slot": int(p.get("slot", 0))}

def set_tempo(song, Live, p):
    bpm = float(p["bpm"])
    if not 20 <= bpm <= 999: raise BridgeError("tempo out of range")
    song.tempo = bpm; return {"tempo": round(float(song.tempo), 4)}

def _start_marker(song):
    try: return round(float(song.start_time), 4)
    except Exception: return None

def transport(song, Live, p):
    """action: play | stop | continue ; optional position (beats) to jump to first; optional start_marker (beats): where plain play,
    and a launched or recording Session slot, start from. "continue" plays from the position instead."""
    if "start_marker" in p: song.start_time = float(p["start_marker"])
    if "position" in p: song.current_song_time = float(p["position"])
    a = p.get("action")
    if a == "play": song.start_playing()
    elif a == "continue": song.continue_playing()
    elif a == "stop": song.stop_playing()
    elif a is not None: raise BridgeError("unknown transport action %r" % a)
    return {"is_playing": bool(song.is_playing), "position_beats": round(float(song.current_song_time), 4), "start_marker": _start_marker(song)}

def fire(song, Live, p):
    track, slot, clip = _clip(song, p)
    if slot is None: raise BridgeError("only Session clips can be launched")
    slot.fire(); return {"fired": True}

def stop_track(song, Live, p):
    _track(song, p["track"]).stop_all_clips(); return {"stopped": True}

def undo(song, Live, p):
    if not song.can_undo: raise BridgeError("nothing to undo")
    song.undo(); return {"undone": True}

def redo(song, Live, p):
    if not song.can_redo: raise BridgeError("nothing to redo")
    song.redo(); return {"redone": True}

# ---------------------------------------------------------------- devices and their parameters
def _track_or_main(song, ref):
    """a track by index or name, or the main track for "main" (devices only: the main track has no clips)"""
    if ref == "main" and not any(t.name == "main" for t in song.tracks): return song.master_track
    if isinstance(ref, str) and ref.startswith("return:"): return _return(song, ref[7:])
    return _track(song, ref)

def _return(song, ref):
    """a return track by its name or its position (0 = A)"""
    rets = list(song.return_tracks); hits = [t for t in rets if t.name == ref] or ([rets[int(ref)]] if str(ref).isdigit() and int(ref) < len(rets) else [])
    if len(hits) != 1: raise BridgeError("no single return track %r; returns are: %s" % (ref, ", ".join(t.name for t in rets) or "none"))
    return hits[0]

def _device(track, ref):
    devs = list(track.devices)
    if isinstance(ref, int):
        if not 0 <= ref < len(devs): raise BridgeError("track %r has %d devices" % (track.name, len(devs)))
        return devs[ref]
    hits = [d for d in devs if d.name == ref]
    if not hits: raise BridgeError("no device named %r on track %r; it has: %s" % (ref, track.name, ", ".join(d.name for d in devs) or "none"))
    return hits[0]

def _param(device, ref):
    ps = list(device.parameters)
    if isinstance(ref, int):
        if not 0 <= ref < len(ps): raise BridgeError("device %r has %d parameters" % (device.name, len(ps)))
        return ps[ref]
    hits = [q for q in ps if q.name == ref] or [q for q in ps if q.name.lower() == str(ref).lower()]
    if not hits: raise BridgeError("device %r has no parameter %r" % (device.name, ref))
    return hits[0]

def _param_dict(i, q):
    d = {"index": i, "name": q.name, "value": round(float(q.value), 5), "min": round(float(q.min), 5), "max": round(float(q.max), 5)}
    try: d["shown_as"] = q.str_for_value(q.value)
    except Exception: pass
    if getattr(q, "is_quantized", False): d["stepped"] = True
    return d

def list_devices(song, Live, p):
    track = _track_or_main(song, p["track"])
    return [{"index": i, "name": d.name, "kind": getattr(d, "class_display_name", getattr(d, "class_name", "")), "on": bool(d.parameters[0].value) if len(d.parameters) else True,
             "parameters": len(d.parameters)} for i, d in enumerate(track.devices)]

def get_device(song, Live, p):
    track = _track_or_main(song, p["track"]); dev = _device(track, p["device"])
    out = {"track": track.name, "device": dev.name, "parameters": [_param_dict(i, q) for i, q in enumerate(dev.parameters)]}
    if hasattr(dev, "global_mode"):                                       # EQ Eight: which mode its two sets of bands work in
        try: out["eq_mode"] = ("Stereo", "L/R", "M/S")[int(dev.global_mode)]
        except Exception: pass
    return out

def set_param(song, Live, p):
    """set one device parameter; the value is clamped to the parameter's range"""
    track = _track_or_main(song, p["track"]); dev = _device(track, p["device"]); q = _param(dev, p["param"])
    if not getattr(q, "is_enabled", True): raise BridgeError("parameter %r is disabled (automated or mapped)" % q.name)
    q.value = max(q.min, min(q.max, float(p["value"])))
    return _param_dict(list(dev.parameters).index(q), q)

def param_display(song, Live, p):
    """how Live would display given values of a parameter, without changing it: used to find the value for a wanted read-out"""
    track = _track(song, p["track"]); dev = _device(track, p["device"]); q = _param(dev, p["param"])
    return {"name": q.name, "min": float(q.min), "max": float(q.max), "value": float(q.value), "stepped": bool(getattr(q, "is_quantized", False)),
            "shown": [q.str_for_value(max(q.min, min(q.max, float(v)))) for v in p.get("values", [])]}

# ---------------------------------------------------------------- a full read-out of the Set, for storing in the repository
def _shown(q):
    try: return q.str_for_value(q.value)
    except Exception: return str(q.value)

def _automated(q):
    """1 if the parameter has automation in the Arrangement, 2 if that automation is currently overridden, else 0"""
    try: return int(q.automation_state)
    except Exception: return 0

def _param_full(q):
    d = {"name": q.name, "value": round(float(q.value), 6), "shown": _shown(q)}
    if _automated(q): d["automated"] = "overridden" if _automated(q) == 2 else True
    return d

def _device_full(d, depth=0):
    out = {"name": d.name, "kind": getattr(d, "class_display_name", ""), "class": getattr(d, "class_name", ""),
           "parameters": [_param_full(q) for q in d.parameters]}
    if getattr(d, "can_have_chains", False) and depth < 3:
        out["chains"] = [{"name": ch.name, "devices": [_device_full(x, depth + 1) for x in ch.devices]} for ch in d.chains]
    return out

def _mixer(t):
    m = t.mixer_device; out = {"volume": _shown(m.volume), "volume_value": round(float(m.volume.value), 6), "pan": _shown(m.panning), "pan_value": round(float(m.panning.value), 6)}
    try: out["sends"] = [_shown(x) for x in m.sends]
    except Exception: pass
    auto = [n for n, q in (("volume", m.volume), ("pan", m.panning)) if _automated(q)]
    try: auto += ["send %d" % (i + 1) for i, x in enumerate(m.sends) if _automated(x)]
    except Exception: pass
    for n in ("song_tempo", "track_activator", "crossfader"):
        try:
            if _automated(getattr(m, n)): auto.append(n)
        except Exception: pass
    if auto: out["automated"] = auto
    return out

def _track_full(t, with_clips=True):
    out = {"name": t.name, "mixer": _mixer(t), "devices": [_device_full(d) for d in t.devices]}
    for k in ("mute", "solo", "arm"):
        try: out[k] = bool(getattr(t, k))
        except Exception: pass
    try:
        if t.group_track is not None: out["group"] = t.group_track.name       # the group track this track sits in
    except Exception: pass
    try: out["output"] = t.output_routing_type.display_name
    except Exception: pass
    for k in ("output_meter_left", "output_meter_right"):                     # the level at this moment (0..1), only meaningful while playing
        try: out[k] = round(float(getattr(t, k)), 4)
        except Exception: pass
    if not with_clips: return out
    out["midi"] = bool(t.has_midi_input); clips = []
    for c in _arr_clips(t):
        d = _clip_dict(c)
        try: d["groove"] = c.groove.name if c.groove is not None else None
        except Exception: pass
        if c.is_midi_clip: d["notes"] = sorted([[int(n.pitch), round(float(n.start_time), 4), round(float(n.duration), 4), int(round(n.velocity))] for n in c.get_notes_extended(0, 128, -1e6, 2e6)], key=lambda x: (x[1], x[0]))
        else:
            for k in ("warping", "file_path", "gain_display_string"):
                try: d[k] = getattr(c, k)
                except Exception: pass
        clips.append(d)
    out["arrangement_clips"] = clips
    out["session_clips"] = sum(1 for sl in t.clip_slots if sl.has_clip)
    return out

def snapshot(song, Live, p):
    """everything the bridge can read about the Set: tracks, mixer, devices with every parameter, clips and their notes, locators"""
    out = song_info(song, Live, p)
    out["tracks"] = [_track_full(t) for t in song.tracks]
    out["return_tracks"] = [_track_full(t, False) for t in song.return_tracks]
    out["main"] = _track_full(song.master_track, False)
    try: out["locators"] = sorted([[round(float(c.time), 4), c.name] for c in song.cue_points])
    except Exception: pass
    for k in ("song_length", "last_event_time", "loop", "loop_start", "loop_length"):
        try: out[k] = getattr(song, k)
        except Exception: pass
    return out

def meters(song, Live, p):
    """the output level of every track and of the main track at this moment (only meaningful while playing). "peak" is on the scale of the
    volume faders (0.85 = 0 dB); "db" is that value as the fader would show it, which is an approximation of the meter reading."""
    def one(t):
        try: l, r = float(t.output_meter_left), float(t.output_meter_right)
        except Exception: return None
        d = {"name": t.name, "peak": round(max(l, r), 4), "left": round(l, 4), "right": round(r, 4)}
        try: d["db"] = t.mixer_device.volume.str_for_value(min(1.0, max(l, r)))
        except Exception: pass
        return d
    return {"is_playing": bool(song.is_playing), "position_beats": round(float(song.current_song_time), 3),
            "tracks": [x for x in (one(t) for t in song.tracks) if x], "main": one(song.master_track)}

def _find_drum_rack(devices, depth=0):
    for d in devices:
        if getattr(d, "can_have_drum_pads", False): return d
        if getattr(d, "can_have_chains", False) and depth < 3:
            for ch in d.chains:
                hit = _find_drum_rack(ch.devices, depth + 1)
                if hit is not None: return hit
    return None

def drum_pads(song, Live, p):
    """the filled pads of the first Drum Rack on a track (also one inside another rack): which note plays which sound"""
    track = _track(song, p["track"]); d = _find_drum_rack(track.devices)
    if d is None: raise BridgeError("no Drum Rack on track %r" % track.name)
    pads = []
    for pad in d.drum_pads:
        if not len(pad.chains): continue
        e = {"note": int(pad.note), "name": pad.name}
        f = _pad_sample(pad.chains[0].devices)
        if f: e["sample"] = f
        pads.append(e)
    return {"track": track.name, "rack": d.name, "pads": pads}

def _pad_sample(devices, depth=0):
    """the audio file a pad plays, when its chain holds a Simpler (also inside a nested rack)"""
    for dev in devices:
        smp = getattr(dev, "sample", None)
        if smp is not None:
            try: return str(smp.file_path)
            except Exception: return None
        if getattr(dev, "can_have_chains", False) and depth < 3:
            for ch in dev.chains:
                hit = _pad_sample(ch.devices, depth + 1)
                if hit: return hit
    return None

def _find_item(node, name, depth):
    for child in node.children:
        if child.name.lower() in (name.lower(), name.lower() + ".adv", name.lower() + ".adg") and child.is_loadable: return child
    if depth > 0:
        for child in node.children:
            if child.is_folder:
                hit = _find_item(child, name, depth - 1)
                if hit is not None: return hit
    return None

def load_device(song, Live, p):
    """load a device or plug-in from Live's browser onto a track, by name. where: audio_effects, instruments, midi_effects, plugins, max_for_live, user_library"""
    track = _track_or_main(song, p["track"]); browser = Live.Application.get_application().browser
    places = [p["where"]] if p.get("where") else ["audio_effects", "instruments", "midi_effects", "plugins", "max_for_live", "user_library"]
    for place in places:
        if not hasattr(browser, place): raise BridgeError("the browser has no section %r" % place)
        node = getattr(browser, place)
        for part in p.get("path", []):                                     # "path": folders to go into first, e.g. where="packs", path=["Mood Reel", "Instruments", "Dark Textures"]
            hits = [c for c in node.children if c.name == part]
            if not hits: raise BridgeError("no %r inside %r; it has: %s" % (part, node.name, ", ".join(c.name for c in node.children)))
            node = hits[0]
        item = _find_item(node, p["name"], 4)
        if item is not None:
            before = len(track.devices); song.view.selected_track = track; browser.load_item(item)
            return {"loaded": item.name, "from": place, "devices_before": before, "devices_now": [d.name for d in track.devices]}
    raise BridgeError("nothing named %r found in the browser sections: %s" % (p["name"], ", ".join(places)))

def list_browser(song, Live, p):
    """look inside a section of Live's browser: names of the items at a path, e.g. where="user_library", path=["Grooves"]"""
    browser = Live.Application.get_application().browser
    if not hasattr(browser, p["where"]): raise BridgeError("the browser has no section %r" % p["where"])
    node = getattr(browser, p["where"])
    for part in p.get("path", []):
        hits = [c for c in node.children if c.name == part]
        if not hits: raise BridgeError("no %r inside %r; it has: %s" % (part, node.name, ", ".join(c.name for c in node.children)))
        node = hits[0]
    return [{"name": c.name, "folder": bool(c.is_folder), "loadable": bool(c.is_loadable)} for c in node.children]

def list_grooves(song, Live, p):
    """the grooves in the Set's Groove Pool with their settings"""
    out = []
    for g in song.groove_pool.grooves:
        d = {"name": g.name}
        for k in ("base", "quantization_amount", "timing_amount", "random_amount", "velocity_amount"):
            try: d[k] = round(float(getattr(g, k)), 3)
            except Exception: pass
        out.append(d)
    return out

def load_groove(song, Live, p):
    """load a groove file from the User Library (folder Grooves) into the Set's Groove Pool, by name"""
    have = [g.name for g in song.groove_pool.grooves]
    if p["name"] in have: return {"already_loaded": True, "grooves": have}
    browser = Live.Application.get_application().browser; want = p["name"].lower()
    def find(node, depth):
        for c in node.children:
            if c.name.lower() in (want, want + ".agr") and c.is_loadable: return c
        if depth:
            for c in node.children:
                if c.is_folder:
                    hit = find(c, depth - 1)
                    if hit is not None: return hit
        return None
    item = find(browser.user_library, 3)
    if item is None: raise BridgeError("no groove named %r in the User Library" % p["name"])
    browser.load_item(item)
    return {"loaded": item.name, "grooves": [g.name for g in song.groove_pool.grooves]}

def _shown_number(text):
    """the number in a read-out, in the unit a caller gives numbers in: Hz (so "1.2 kHz" is 1200), ms (so "3.00 s" is 3000), dB, %"""
    import re
    text = text.replace(u"\u2212", "-").strip()
    if text.startswith("-inf"): return float("-inf")            # a fader at its bottom reads "-inf dB"
    if text.startswith("inf"): return float("inf")              # a ratio at its top reads "inf : 1"
    m = re.match(r"(-?[\d.]+)\s*(\S*)", text)
    if not m: raise BridgeError("cannot read a number from %r" % text)
    return float(m.group(1)) * (1000.0 if m.group(2) in ("k", "kHz", "s") else 1.0)

def _value_for(q, want):
    """the raw value at which Live displays the parameter as wanted: a string is matched exactly among the steps, a number is searched for"""
    lo, hi = float(q.min), float(q.max)
    if isinstance(want, str):
        steps = [lo + i for i in range(int(round(hi - lo)) + 1)]; shown = [q.str_for_value(v) for v in steps]
        if want not in shown: raise BridgeError("%s has no setting shown as %r; it has: %s" % (q.name, want, ", ".join(shown)))
        return steps[shown.index(want)]
    f = lambda v: _shown_number(q.str_for_value(v)); rising = f(hi) >= f(lo); want = float(want)
    def edge(strict):
        """the lowest raw value whose read-out has reached the wanted number (strict: has passed it), in the direction the read-out moves"""
        a, b = lo, hi
        for _ in range(40):
            mid = (a + b) / 2.0; x = f(mid)
            passed = (x > want if strict else x >= want) if rising else (x < want if strict else x <= want)
            if passed: b = mid
            else: a = mid
        return b
    return (edge(False) + edge(True)) / 2.0          # the middle of the range that displays as wanted, not its rounding edge

def setup_device(song, Live, p):
    """set several parameters of a device in one step, each given as Live displays it ("1/8", "On") or as a number in the displayed unit (Hz, %, ms, dB).
    With "load": {"name":…, "where":…} the device is loaded first, switched off while it is being set, and switched on at the end, so a half-set device is never heard.
    A loaded device is moved to the end of the track's chain if Live put it elsewhere; "name" renames the device;
    "eq_mode" sets an EQ Eight to "Stereo", "L/R" or "M/S"."""
    track = _track_or_main(song, p["track"]); settings = dict(p.get("settings", {}))
    for q_name, want in settings.items():
        if not isinstance(want, (str, int, float)) or isinstance(want, bool): raise BridgeError("setting %r must be text or a number" % q_name)
    if p.get("load"):
        old = list(track.devices)
        if old and hasattr(song.view, "select_device"): song.view.selected_track = track; song.view.select_device(old[-1])   # Live inserts after the selected device: make that the last one, never one inside a rack
        load_device(song, Live, dict(p["load"], track=p["track"])); devs = list(track.devices)
        new = [d for d in devs if not any(d == o for o in old)]
        if len(devs) != len(old) + 1 or len(new) != 1: raise BridgeError("the device did not arrive on the track")
        dev = new[0]; dev.parameters[0].value = 0
        if devs[-1] != dev and hasattr(song, "move_device"): song.move_device(dev, track, len(devs))
    else: dev = _device(track, p["device"])
    if p.get("name"): dev.name = p["name"]
    if "eq_mode" in p:                                                    # EQ Eight only: "Stereo", "L/R" (bands A = left, B = right) or "M/S"
        modes = ("Stereo", "L/R", "M/S")
        if p["eq_mode"] not in modes: raise BridgeError("eq_mode must be one of %s" % ", ".join(modes))
        if not hasattr(dev, "global_mode"): raise BridgeError("device %r has no such mode (it is not an EQ Eight)" % dev.name)
        dev.global_mode = modes.index(p["eq_mode"])
    out = {}
    try:
        for q_name, want in settings.items():
            q = _param(dev, q_name); q.value = _value_for(q, want); out[q.name] = q.str_for_value(q.value)
    finally:
        if p.get("load") and p.get("on", True): dev.parameters[0].value = 1
    return {"track": track.name, "device": dev.name, "set": out, "chain": [d.name for d in track.devices]}

def sidechain(song, Live, p):
    """the sidechain input of a compressor: with "from" (a track name as Live lists it; part of the name is enough if only one matches) and
    optionally "tap" ("Pre FX", "Post FX", "Post Mixer") it is set; without "from" the choices are only listed. Switching the sidechain on is
    the device's own parameter ("S/C On")."""
    track = _track(song, p["track"]); dev = _device(track, p["device"])
    if not hasattr(dev, "available_input_routing_types"): raise BridgeError("device %r has no sidechain input that can be set from here" % dev.name)
    def pick(key, attr, avail):
        options = list(getattr(dev, avail)); want = p[key]
        hits = [o for o in options if o.display_name == want] or [o for o in options if want.lower() in o.display_name.lower()]
        if len(hits) != 1: raise BridgeError("sidechain %s %r matches %d of: %s" % (key, want, len(hits), ", ".join(o.display_name for o in options)))
        setattr(dev, attr, hits[0])
    if "from" in p: pick("from", "input_routing_type", "available_input_routing_types")
    if "tap" in p: pick("tap", "input_routing_channel", "available_input_routing_channels")
    return {"device": dev.name, "from": dev.input_routing_type.display_name, "tap": dev.input_routing_channel.display_name,
            "sources": [o.display_name for o in dev.available_input_routing_types], "taps": [o.display_name for o in dev.available_input_routing_channels]}

def delete_device(song, Live, p):
    track = _track_or_main(song, p["track"]); dev = _device(track, p["device"]); name = dev.name
    track.delete_device(list(track.devices).index(dev)); return {"deleted": name}

READ = {"meters": meters, "probe_automation": probe_automation, "list_devices": list_devices, "get_device": get_device, "list_browser": list_browser, "drum_pads": drum_pads, "snapshot": snapshot, "param_display": param_display, "list_grooves": list_grooves,
        "ping": ping, "song_info": song_info, "list_tracks": list_tracks, "list_clips": list_clips, "get_notes": get_notes}
WRITE = {"set_notes": set_notes, "create_clip": create_clip, "delete_clip": delete_clip, "duplicate_clip": duplicate_clip, "set_clip": set_clip, "create_midi_track": create_midi_track,
         "set_param": set_param, "setup_device": setup_device, "sidechain": sidechain, "load_device": load_device, "delete_device": delete_device,
         "load_groove": load_groove, "delete_track": delete_track, "create_audio_track": create_audio_track, "record_slot": record_slot, "duplicate_track": duplicate_track, "keep_pitches": keep_pitches, "set_track": set_track, "create_return": create_return, "create_audio_clip": create_audio_clip, "set_send": set_send, "set_tempo": set_tempo, "transport": transport, "fire": fire, "stop_track": stop_track, "undo": undo, "redo": redo}

def run(song, Live, name, params):
    if name in READ: return READ[name](song, Live, params or {})
    if name in WRITE:
        step = name not in ("undo", "redo", "transport", "fire", "stop_track")
        if step and hasattr(song, "begin_undo_step"): song.begin_undo_step()          # one command = one undo step in Live
        try: return WRITE[name](song, Live, params or {})
        finally:
            if step and hasattr(song, "end_undo_step"): song.end_undo_step()
    raise BridgeError("unknown command %r; known: %s" % (name, ", ".join(sorted(list(READ) + list(WRITE)))))
