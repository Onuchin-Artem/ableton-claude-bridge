"""Tests for the bridge that run without Live: a small imitation of the Live objects stands in for the Set.
They check the command logic, the socket protocol and the MCP tool functions. They cannot check Live's own behaviour.
run:  ../.venv/bin/python test_bridge.py"""
import json, os, socket, sys, tempfile, threading, types, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
spec = importlib.util.spec_from_file_location("commands", os.path.join(HERE, "ClaudeBridge", "commands.py")); commands = importlib.util.module_from_spec(spec); spec.loader.exec_module(commands)
import client, server

class Note:
    def __init__(self, **k): self.pitch = k["pitch"]; self.start_time = k["start_time"]; self.duration = k["duration"]; self.velocity = k.get("velocity", 100); self.mute = k.get("mute", False); self.probability = k.get("probability", 1.0)
class Param:
    def __init__(self, name, value, lo, hi): self.name = name; self.value = value; self.min = lo; self.max = hi; self.is_enabled = True; self.is_quantized = False
    def str_for_value(self, v): return "%.1f" % v
class Device:
    def __init__(self, name): self.name = name; self.class_display_name = name; self.parameters = [Param("Device On", 1, 0, 1), Param("Dry/Wet", 0.3, 0, 1), Param("Decay Time", 1200, 200, 60000)]
class Item:
    def __init__(self, name, children=(), loadable=False): self.name = name; self.children = list(children); self.is_folder = bool(children); self.is_loadable = loadable
class Browser:
    audio_effects = Item("Audio Effects", [Item("Reverb & Resonance", [Item("Reverb", loadable=True)]), Item("EQ Eight", loadable=True)]); instruments = Item("Instruments", [Item("Operator", loadable=True)])
    midi_effects = Item("MIDI Effects"); plugins = Item("Plug-Ins"); max_for_live = Item("Max"); user_library = Item("User")
    def load_item(self, item): song.view.selected_track.devices.append(Device(item.name))
Live = types.SimpleNamespace(Clip=types.SimpleNamespace(MidiNoteSpecification=Note), Application=types.SimpleNamespace(get_application=lambda: types.SimpleNamespace(browser=Browser())))
class Clip:
    is_midi_clip = True
    def __init__(self, length, start=None): self.name = ""; self.length = length; self.looping = True; self.loop_start = 0.0; self.loop_end = length; self.start_time = start or 0.0; self.end_time = (start or 0.0) + length; self.groove = None; self.notes = []; self.muted = False; self.start_marker = 0.0
    def get_notes_extended(self, fp, ps, ft, ts): return [n for n in self.notes if fp <= n.pitch < fp + ps and ft <= n.start_time < ft + ts]
    def remove_notes_extended(self, fp, ps, ft, ts): self.notes = [n for n in self.notes if not (fp <= n.pitch < fp + ps and ft <= n.start_time < ft + ts)]
    def add_new_notes(self, specs): self.notes += list(specs)
class Slot:
    def __init__(self): self.clip = None; self.fired = 0
    has_clip = property(lambda s: s.clip is not None)
    def create_clip(self, length): self.clip = Clip(length)
    def delete_clip(self): self.clip = None
    def fire(self): self.fired += 1
class Track:
    def __init__(self, name, midi=True): self.name = name; self.has_midi_input = midi; self.mute = False; self.solo = False; self.clip_slots = [Slot(), Slot()]; self.arrangement_clips = []; self.devices = []; self.arm = False; self.can_be_armed = True; self.mixer_device = types.SimpleNamespace(volume=Param("Volume", 0.0, -70.0, 6.0), panning=Param("Pan", 0.0, -1.0, 1.0), sends=[])
    def create_midi_clip(self, start, length): self.arrangement_clips.append(Clip(length, start))
    def delete_clip(self, clip): self.arrangement_clips.remove(clip)
    def create_audio_clip(self, path, start):
        c = Clip(8.0, start); c.is_midi_clip = False; c.warping = True; self.arrangement_clips.append(c)
    def duplicate_clip_to_arrangement(self, clip, to):
        import copy; c = copy.deepcopy(clip); c.end_time = to + (clip.end_time - clip.start_time); c.start_time = to; self.arrangement_clips.append(c)
    def stop_all_clips(self): pass
    def delete_device(self, i): self.devices.pop(i)
class Song:
    def __init__(self):
        self.tracks = [Track("Vocal", midi=False), Track("Chords")]; self.scenes = [0, 0]; self.tempo = 95.5; self.signature_numerator = 4; self.signature_denominator = 4
        self.view = types.SimpleNamespace(selected_track=None); self.master_track = Track("Main", midi=False); self.return_tracks = []
        self.is_playing = False; self.current_song_time = 0.0; self.groove_pool = types.SimpleNamespace(grooves=[types.SimpleNamespace(name="Swing 8ths")]); self.steps = 0; self.can_undo = False; self.can_redo = False
    def create_return_track(self):
        self.return_tracks.append(Track("A-Return", midi=False))
        for t in self.tracks: t.mixer_device.sends.append(Param("Send", -70.0, -70.0, 0.0))
    def create_midi_track(self, index): self.tracks.append(Track("MIDI"))
    def delete_track(self, index): self.tracks.pop(index)
    def create_audio_track(self, index): self.tracks.append(Track("Audio", midi=False))
    def duplicate_track(self, index):
        import copy; self.tracks.insert(index + 1, copy.deepcopy(self.tracks[index]))
    def start_playing(self): self.is_playing = True
    def stop_playing(self): self.is_playing = False
    def continue_playing(self): self.is_playing = True
    def begin_undo_step(self): self.steps += 1
    def end_undo_step(self): pass
song = Song(); PORT = 19848
def serve():
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(("127.0.0.1", PORT)); srv.listen(2)
    while True:
        conn, _ = srv.accept(); buf = b""
        while b"\n" not in buf:
            d = conn.recv(65536)
            if not d: break
            buf += d
        if buf:
            msg = json.loads(buf.split(b"\n")[0])
            try: out = {"ok": True, "result": commands.run(song, Live, msg["command"], msg.get("params", {}))}
            except commands.BridgeError as e: out = {"ok": False, "error": str(e)}
            conn.sendall((json.dumps(out) + "\n").encode())
        conn.close()
threading.Thread(target=serve, daemon=True).start()
real = client.send; client.send = lambda c, p=None: real(c, p, port=PORT)
import subprocess
TMP = tempfile.mkdtemp(); server.ROOT = TMP; server.PARTS = os.path.join(TMP, "parts"); os.makedirs(server.PARTS)
for a in (["init", "-q"], ["config", "user.email", "test@example.com"], ["config", "user.name", "test"]): subprocess.run(["git", "-C", TMP] + a, check=True)
ok = 0
def check(cond, what):
    global ok
    assert cond, "FAILED: " + what; ok += 1
def status(part): return server.part_status(part)[0]["status"]
def live_clip(track, slot): return song.tracks[track].clip_slots[slot].clip
def part_file(part): return os.path.join(server.PARTS, part + ".json")
def edit_file(part, fn):
    d = json.load(open(part_file(part))); fn(d); json.dump(d, open(part_file(part), "w"))

# ---- the basic tools
r = server.ableton_status(); check(r["tempo"] == 95.5 and r["grooves"] == ["Swing 8ths"], "status")
check(len(server.ableton_tracks()) == 2, "tracks")
r = server.ableton_create_midi_track("Melody"); check(r["name"] == "Melody" and r["index"] == 2, "create track")
mel = [[55, 0, 0.39, 90], [55, 0.39, 0.61, 90], [52, 1, 0.39, 90]]
r = server.ableton_set_notes("Melody", mel, slot=0, length=16, name="V1 melody"); check(r["written"] == 3 and r["created"], "write notes into a new Session clip")
r = server.ableton_get_notes("Melody", slot=0); check([[n["pitch"], n["start"], n["duration"], n["velocity"]] for n in r["notes"]] == [[55, 0, 0.39, 90], [55, 0.39, 0.61, 90], [52, 1, 0.39, 90]], "read notes back")
r = server.ableton_set_notes("Melody", [[60, 0, 1, 100]], slot=0); check(r["written"] == 1 and not r["created"], "replace notes")
check(len(server.ableton_get_notes("Melody", slot=0)["notes"]) == 1, "old notes are gone after replace")
server.ableton_set_notes("Melody", [[62, 1, 1, 100]], slot=0, replace=False); check(len(server.ableton_get_notes("Melody", slot=0)["notes"]) == 2, "add without replacing")
r = server.ableton_set_notes("Chords", [[57, 0, 4, 80], [60, 0, 4, 80]], start=36, length=16, name="V1 chords"); check(r["created"] and r["clip"]["start"] == 36, "create an Arrangement clip")
check(server.ableton_clips("Chords")["arrangement"][0]["name"] == "V1 chords", "list clips")
r = server.ableton_set_clip("Chords", start=36, groove="Swing 8ths"); check(r.get("groove") == "Swing 8ths", "set groove")
check("error" in server.ableton_set_clip("Chords", start=36, groove="nope"), "unknown groove gives an error")
check("error" in server.ableton_get_notes("Nope", slot=0), "unknown track gives an error")
check("error" in server.ableton_set_notes("Vocal", mel, slot=0, length=4), "refuses to create a MIDI clip on an audio track")
check("error" in server.ableton_get_notes("Melody", slot=1), "empty slot gives an error")
check(server.ableton_tempo(101.6)["tempo"] == 101.6 and "error" in server.ableton_tempo(5), "tempo and its limits")
check(server.ableton_transport("play", 36)["is_playing"] and song.current_song_time == 36, "transport")
try: real("nonsense", {}, port=PORT); check(False, "unknown command must fail")
except RuntimeError as e: check("unknown command" in str(e), "unknown command is refused")

# ---- devices
r = server.ableton_load_device("Vocal", "Reverb"); check(r["loaded"] == "Reverb" and r["devices_now"] == ["Reverb"], "load a device found inside a browser folder")
check("error" in server.ableton_load_device("Vocal", "No Such Thing"), "unknown device gives an error")
check(server.ableton_devices("Vocal")[0]["name"] == "Reverb", "list devices")
r = server.ableton_device_params("Vocal", "Reverb"); check([q["name"] for q in r["parameters"]] == ["Device On", "Dry/Wet", "Decay Time"], "read device parameters")
r = server.ableton_set_param("Vocal", "Reverb", "Dry/Wet", 0.18); check(r["value"] == 0.18, "set a parameter by name")
r = server.ableton_set_param("Vocal", 0, "decay time", 999999); check(r["value"] == 60000, "values are clamped to the parameter's range")
check("error" in server.ableton_set_param("Vocal", "Reverb", "Nope", 1), "unknown parameter gives an error")
r = server.ableton_setup_device("Vocal", {"Dry/Wet": 0.2, "Decay Time": 5000, "Device On": "1.0"}, device="Reverb")
check(r["set"] == {"Dry/Wet": "0.2", "Decay Time": "5000.0", "Device On": "1.0"}, "set several parameters by what Live displays")
r = server.ableton_setup_device("Chords", {"Dry/Wet": 0.1}, load="EQ Eight"); check(r["chain"] == ["EQ Eight"] and r["set"] == {"Dry/Wet": "0.1"} and song.tracks[1].devices[0].parameters[0].value == 1, "load a device and set it up in one step; it ends switched on")
check("error" in server.ableton_setup_device("Chords", {"Nope": 1}, device="EQ Eight") and "error" in server.ableton_setup_device("Chords", {"Device On": "Maybe"}, device="EQ Eight"), "unknown parameter or setting gives an error")
check(server.ableton_command("song_info")["tempo"] == 101.6, "any bridge command can be sent by name")
check(server.ableton_delete_device("Vocal", "Reverb")["deleted"] == "Reverb" and server.ableton_devices("Vocal") == [], "remove a device")

# ---- parts and synchronization
r = server.part_pull("mel", "Melody", slot=0); check(r["notes"] == 2 and r["new_part"], "adopt a clip as a new part")
subprocess.run(["git", "-C", TMP, "add", "-A"], check=True); subprocess.run(["git", "-C", TMP, "commit", "-qm", "first"], check=True)
check(status("mel") == "in step", "freshly pulled part is in step")
edit_file("mel", lambda d: d.__setitem__("notes", mel)); check(status("mel") == "changed in repo", "editing the file is seen as a repo change")
r = server.part_push("mel"); check(r["written"] == 3 and status("mel") == "in step", "push a changed file; then in step")
live_clip(2, 0).notes.append(Note(pitch=70, start_time=2.0, duration=0.5, velocity=100)); check(status("mel") == "changed in Live", "a hand edit in Live is detected")
edit_file("mel", lambda d: d["notes"].append([40, 3, 1, 80])); check(status("mel") == "changed in both", "edits on both sides are a conflict")
r = server.part_push("mel"); check("error" in r and len(live_clip(2, 0).notes) == 4, "push refuses to overwrite a hand edit")
r = server.parts_sync(commit=False); check(r["conflicts"] and not r["updated_file_from_live"] and not r["updated_live_from_file"] and len(live_clip(2, 0).notes) == 4, "sync leaves a conflict untouched")
subprocess.run(["git", "-C", TMP, "checkout", "-q", "--", "parts/mel.json"], check=True); edit_file("mel", lambda d: d.__setitem__("notes", mel))
check(status("mel") == "changed in Live", "with the file back at the synced version only Live has changed")
r = server.parts_sync(commit=True); check(r["updated_file_from_live"] == ["mel"] and r.get("committed"), "sync saves the hand edit to the file and commits it")
check(len(json.load(open(part_file("mel")))["notes"]) == 4 and status("mel") == "in step", "the file now holds the hand-edited notes")
log = subprocess.run(["git", "-C", TMP, "log", "--oneline"], capture_output=True, text=True).stdout; check("Sync from Live: mel" in log, "the commit is in the history")
edit_file("mel", lambda d: d["notes"].pop()); r = server.parts_sync(commit=False); check(r["updated_live_from_file"] == ["mel"] and len(live_clip(2, 0).notes) == 3, "sync pushes a file change into Live")
live_clip(2, 0).notes.append(Note(pitch=71, start_time=3.0, duration=0.5, velocity=100)); r = server.part_push("mel", force=True)
check("error" not in r and len(live_clip(2, 0).notes) == 3 and status("mel") == "in step", "force push overwrites Live on request")
json.dump({"track": "Melody", "slot": 1, "length": 8, "name": "second", "notes": [[48, 0, 2, 90]]}, open(part_file("second"), "w"))
check(status("second") == "not in Live", "a part with no clip yet")
r = server.parts_sync(commit=False); check(r["updated_live_from_file"] == ["second"] and len(live_clip(2, 1).notes) == 1, "sync creates the missing clip from the file")
u = server.parts_untracked(); check(len(u) == 1 and u[0]["track"] == "Chords" and u[0]["start"] == 36, "clips without a part file are listed")
server.part_pull("chords_v1", "Chords", start=36); check(server.parts_untracked() == [], "after adopting it, nothing is untracked")
r = server.parts_sync(commit=False); check(sorted(r["in_step"]) == ["chords_v1", "mel", "second"] and not r["conflicts"], "everything in step at the end")
check("error" in server.part_push("missing"), "missing part file gives an error")
check("error" in server.ableton_delete_clip("Melody", slot=5) and server.ableton_delete_clip("Melody", slot=0)["deleted"], "delete clip")
check(status("mel") == "not in Live", "a deleted clip is reported, not silently recreated by status")
server.ableton_create_midi_track("Scratch"); n = len(song.tracks); r = server.ableton_delete_track("Scratch")
check(r["deleted"] == "Scratch" and len(song.tracks) == n - 1 and "error" in server.ableton_delete_track("Scratch"), "delete a track; deleting it again gives an error")
server.ableton_create_midi_track("Kit"); server.ableton_set_notes("Kit", [[36, 0, 0.25, 100], [38, 1, 0.25, 100], [42, 0.5, 0.25, 80]], slot=0, length=4)
r = server.ableton_duplicate_track("Kit", name="Kit hi"); check(r["name"] == "Kit hi" and song.tracks[r["index"]].name == "Kit hi" and song.tracks[r["source_index"]].name == "Kit", "duplicate a track; the copy sits after the original")
r = server.ableton_keep_pitches("Kit hi", [42, 46]); k = server.ableton_keep_pitches("Kit", [36])
check(r["clips"][0]["before"] == 3 and r["clips"][0]["after"] == 1 and [n.pitch for n in song.tracks[-1].clip_slots[0].clip.notes] == [42] and [n.pitch for n in song.tracks[-2].clip_slots[0].clip.notes] == [36], "keep only chosen pitches on each copy")
check("error" in server.ableton_keep_pitches("Vocal", [36]), "keeping pitches on an audio track gives an error")
r = client.send("create_audio_track", {"name": "Rec"}); check(r["name"] == "Rec" and not song.tracks[r["index"]].has_midi_input, "create an audio track")
try: client.send("record_slot", {"track": "Rec"}); refused = False
except Exception: refused = True
client.send("set_track", {"track": "Rec", "arm": True}); client.send("record_slot", {"track": "Rec"})
check(refused and song.tracks[-1].clip_slots[0].fired == 1, "recording needs an armed track, then fires the empty slot"); server.ableton_delete_track("Rec")
server.ableton_create_midi_track("Dup"); client.send("set_notes", {"track": "Dup", "start": 8.0, "length": 4.0, "notes": [[60, 0, 1, 90]]})
r = client.send("duplicate_clip", {"track": "Dup", "start": 8.0, "to": 40.0}); m = client.send("set_clip", {"track": "Dup", "start": 40.0, "muted": True})
check(r["start"] == 40.0 and r["end"] == 44.0 and m.get("muted") is True and len(client.send("get_notes", {"track": "Dup", "start": 40.0})["notes"]) == 1, "copy an Arrangement clip to another place and deactivate it")
server.ableton_delete_track("Dup")
r = client.send("set_track", {"track": "Chords", "volume": -4.0, "pan": "15L"}); t = song.tracks[1].mixer_device
check(abs(t.volume.value + 4.0) < 0.06 and abs(t.panning.value + 0.3) < 1e-9 and "volume" in r and "pan" in r, "set a track's fader in dB and its pan as Live shows it")
def refused(c, q):
    try: client.send(c, q); return ""
    except RuntimeError as e: return str(e)
t.volume.automation_state = 1; r = refused("set_track", {"track": "Chords", "volume": 0.0}); t.volume.automation_state = 0
check("automated" in r and abs(t.volume.value + 4.0) < 0.06 and refused("set_track", {"track": "Chords", "pan": "70L"}), "an automated fader is refused; a pan outside the range is refused")
N = commands._shown_number; check(N("3.00 s") == 3000 and N("600 ms") == 600 and N("1.82 kHz") == 1820 and N("inf : 1") == float("inf") and N("-inf dB") == float("-inf") and N("2.00 : 1") == 2 and N("12 st") == 12, "read-outs in seconds, kHz and infinity are read as numbers")
fader = t.volume; fader.str_for_value = lambda v: "-inf dB" if v <= -69.9 else "%.1f dB" % v; client.send("set_track", {"track": "Chords", "volume": -12.0})
check(abs(fader.value + 12.0) < 0.06, "a fader whose bottom reads -inf dB can be set"); del fader.str_for_value; client.send("set_track", {"track": "Chords", "volume": -4.0})
r = client.send("set_track", {"track": "main", "volume": -10.0}); check(abs(song.master_track.mixer_device.volume.value + 10.0) < 0.06 and r["name"] == "Main", "set the main fader")
client.send("set_track", {"track": "Chords", "volume": 0.0, "pan": "C"}); client.send("set_track", {"track": "main", "volume": 0.0})
opt = lambda n: types.SimpleNamespace(display_name=n); comp = Device("Compressor"); comp.available_input_routing_types = [opt("No Input"), opt("Vocal"), opt("Chords")]; comp.available_input_routing_channels = [opt("Pre FX"), opt("Post FX"), opt("Post Mixer")]
comp.input_routing_type = comp.available_input_routing_types[0]; comp.input_routing_channel = comp.available_input_routing_channels[0]; song.tracks[1].devices.append(comp)
r = client.send("sidechain", {"track": "Chords", "device": "Compressor", "from": "Vocal", "tap": "Post FX"})
check(r["from"] == "Vocal" and r["tap"] == "Post FX" and comp.input_routing_type.display_name == "Vocal" and "Chords" in r["sources"], "set the sidechain source and tap of a compressor")
check(refused("sidechain", {"track": "Chords", "device": "Compressor", "from": "Nope"}) and refused("sidechain", {"track": "Chords", "device": "EQ Eight"}), "unknown sidechain source, or a device without one, gives an error")
song.tracks[1].devices.remove(comp); n = len(song.tracks[1].devices)
r = client.send("setup_device", {"track": "Chords", "load": {"name": "Reverb"}, "name": "MIX test", "settings": {"Dry/Wet": 0.5}})
check(r["device"] == "MIX test" and song.tracks[1].devices[-1].name == "MIX test" and len(song.tracks[1].devices) == n + 1, "a loaded device can be named"); song.tracks[1].devices.pop()
eq = song.tracks[1].devices[0]; eq.global_mode = 0
client.send("setup_device", {"track": "Chords", "device": eq.name, "eq_mode": "L/R", "settings": {}}); check(eq.global_mode == 1 and client.send("get_device", {"track": "Chords", "device": eq.name}).get("eq_mode") == "L/R", "an EQ Eight can be put in L/R mode, and the mode is reported")
check(refused("setup_device", {"track": "Chords", "device": eq.name, "eq_mode": "Wide", "settings": {}}), "an unknown EQ mode is refused")
r = client.send("setup_device", {"track": "main", "load": {"name": "Reverb"}, "name": "MASTER test", "settings": {"Dry/Wet": 0.5}})
check([d.name for d in song.master_track.devices] == ["MASTER test"] and client.send("list_devices", {"track": "main"})[0]["name"] == "MASTER test", "a device can be loaded and set on the main track")
client.send("delete_device", {"track": "main", "device": "MASTER test"}); check(not song.master_track.devices, "and deleted from the main track")
r = client.send("create_return", {"name": "Space"}); check(r["returns"] == ["Space"] and song.return_tracks[0].name == "Space", "a return track can be added and named")
r = client.send("set_send", {"track": "Chords", "send": "Space", "db": -12.0}); check(abs(song.tracks[1].mixer_device.sends[0].value + 12.0) < 0.06, "a send is set in dB by the return's name")
client.send("set_send", {"track": "Chords", "send": "Space", "off": True}); check(song.tracks[1].mixer_device.sends[0].value == -70.0, "a send can be closed")
client.send("setup_device", {"track": "return:Space", "load": {"name": "Reverb"}, "name": "Room", "settings": {}}); r = client.send("set_track", {"track": "return:Space", "volume": -3.0})
check([d.name for d in song.return_tracks[0].devices] == ["Room"] and abs(song.return_tracks[0].mixer_device.volume.value + 3.0) < 0.06, "devices and the fader of a return track are reached with return:<name>")
r = client.send("create_audio_clip", {"track": "Vocal", "path": __file__, "start": 68.0, "warp": False, "name": "bed"}); check(r["start"] == 68.0 and r["warping"] is False and r["name"] == "bed", "an audio file can be placed on an audio track, unwarped")
check(refused("create_audio_clip", {"track": "Chords", "path": __file__, "start": 0.0}) and refused("create_audio_clip", {"track": "Vocal", "path": "/no/such/file.wav", "start": 0.0}), "not on a MIDI track, not a missing file")
doc = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "COMMANDS.md")).read()
check(all("| `%s` |" % name in doc for name in list(commands.READ) + list(commands.WRITE)), "every command is listed in COMMANDS.md")
client.send = lambda c, p=None: real(c, p, port=19999)
check("Cannot reach Ableton Live" in server.ableton_status()["error"], "clear message when Live is not reachable")
print(f"{ok} checks passed")
