# Commands

Every command the Remote Script accepts, as `client.send(name, params)` or through the MCP tool `ableton_command`.
The list is fixed in `ClaudeBridge/commands.py` (`READ` and `WRITE`); nothing else can be asked of Live. Each write command is one undo step.

Conventions: times are in beats (a bar of 4/4 is 4 beats); pitch 60 is the C that Live calls C3; a track is given by its name or its index
(use the index when names repeat); a device by its name or its position on the track; a clip by `slot` (a Session View row, from 0) or
`start` (its position in the Arrangement, in beats). Values of device parameters can be given as Live displays them.

## Reading

| Command | Parameters | What it does |
|---|---|---|
| `meters` | none | The output level of every track and of the main track at this moment (only meaningful while playing). "peak" is on the scale of the volume faders (0.85 = 0 dB); "db" is that value as the fader would show it, which is an approximation of the meter reading. |
| `probe_automation` | `track`, `device`, `param`, `at`, `times` | Read-only: what this version of Live offers a script for automation on a parameter of a track's device, seen from an Arrangement clip of that track. Changes nothing. |
| `list_devices` | `track` | The devices on a track (or on `"main"`, or `"return:<name>"`): index, name, kind, on or off |
| `get_device` | `track`, `device` | One device with all its parameters: name, value, range, and the value as Live displays it |
| `list_browser` | `where`, `path` | Look inside a section of Live's browser: names of the items at a path, e.g. where="user_library", path=["Grooves"] |
| `drum_pads` | `track` | The filled pads of the first Drum Rack on a track (also one inside another rack): which note plays which sound |
| `snapshot` | none | Everything the bridge can read about the Set: tracks, mixer, devices with every parameter, clips and their notes, locators |
| `param_display` | `track`, `device`, `param`, `values` | How Live would display given values of a parameter, without changing it: used to find the value for a wanted read-out |
| `list_grooves` | none | The grooves in the Set's Groove Pool with their settings |
| `ping` | none | Check that the bridge answers |
| `song_info` | none | Tempo, time signature, whether Live plays, the play position, how many tracks, the locators, the grooves in the Groove Pool, the file the Set was saved as |
| `list_tracks` | none | Every track: index, name, MIDI or audio, mute and solo, how many Session and Arrangement clips, the names of its devices |
| `list_clips` | `track` | The clips on one track, Session slots and Arrangement clips, with name, position, length, loop and groove |
| `get_notes` | `track`, `slot` or `start` | The notes of a MIDI clip: pitch, start, duration, velocity. The clip is given by `slot` (Session row) or `start` (Arrangement position in beats) |

## Changing

| Command | Parameters | What it does |
|---|---|---|
| `set_notes` | `track`, `slot` or `start`, `notes`, `replace`, `length`, `name` | Write notes into a clip; replace=True (default) removes what was there first. Creates the clip if "length" is given and it is missing. |
| `create_clip` | `track`, `slot` or `start`, `length`, `name` | An empty MIDI clip of `length` beats, in a Session `slot` or at an Arrangement `start` |
| `delete_clip` | `track`, `slot` or `start` | Remove a clip (by `slot` or `start`) |
| `duplicate_clip` | `track`, `start`, `to` | Copy an Arrangement clip (MIDI or audio, with everything it holds) to another place on the same track: {"track", "start", "to": beats} |
| `set_clip` | `track`, `slot` or `start`, `name`, `looping`, `loop_start`, `loop_end`, `start_marker`, `muted`, `groove` | Change clip properties: name, looping, loop_start, loop_end, groove (a groove name from the Groove Pool; a groove cannot be removed from a script) |
| `create_midi_track` | `name`, `index` | Add a MIDI track, optionally at `index`, and name it |
| `set_param` | `track`, `device`, `param`, `value` | Set one device parameter; the value is clamped to the parameter's range |
| `setup_device` | `track`, `settings`, `load`, `device`, `name`, `eq_mode`, `on` | Set several parameters of a device in one step, each given as Live displays it ("1/8", "On") or as a number in the displayed unit (Hz, %, ms, dB). With "load": {"name":…, "where":…} the device is loaded first, switched off while it is being set, and switched on at the end, so a half-set device is never heard. A loaded device is moved to the end of the track's chain if Live put it elsewhere; "name" renames the device; "eq_mode" sets an EQ Eight to "Stereo", "L/R" or "M/S". |
| `sidechain` | `track`, `device`, `from`, `tap` | The sidechain input of a compressor: with "from" (a track name as Live lists it; part of the name is enough if only one matches) and optionally "tap" ("Pre FX", "Post FX", "Post Mixer") it is set; without "from" the choices are only listed. Switching the sidechain on is the device's own parameter ("S/C On"). |
| `load_device` | `track`, `where`, `path`, `name` | Load a device or plug-in from Live's browser onto a track, by name. where: audio_effects, instruments, midi_effects, plugins, max_for_live, user_library |
| `delete_device` | `track`, `device` | Remove a device from a track |
| `load_groove` | `name` | Load a groove file from the User Library (folder Grooves) into the Set's Groove Pool, by name |
| `delete_track` | `track` | Delete a track (by name or index) with everything on it; one undo step in Live |
| `create_audio_track` | `name` | Add an audio track and name it |
| `record_slot` | `track`, `slot` | Start recording into an empty Session slot of an armed track (this also starts playback from the current position) |
| `duplicate_track` | `track`, `name` | Duplicate a track with its devices, clips, mixer settings and automation; the copy lands right after it. Optional "name" for the copy. |
| `keep_pitches` | `track`, `pitches` | On one track, remove from every MIDI clip (Arrangement and Session) the notes whose pitch is not in "pitches"; the notes kept are not touched |
| `set_track` | `track`, `name`, `mute`, `solo`, `arm`, `volume`, `pan`, `input` | Change a track: name, mute, solo, arm; "volume" in dB as the fader shows it; "pan" as Live shows it ("C", "15L", "25R"); "input" = {"type": text, "channel": text} picks the input routing by the names Live shows (part of the name is enough). "track": "main" addresses the main track (volume and pan only). A fader or pan that carries automation is refused. |
| `create_return` | `name` | Add a return track at the end of the returns and name it |
| `create_audio_clip` | `track`, `start`, `path`, `warp`, `name` | Put an audio file on an audio track in the Arrangement at "start" (beats). "warp": false plays it at its own speed whatever the tempo does; "name" names the clip. |
| `set_send` | `track`, `send`, `off`, `db` | How much of a track goes to a return: "send" is the return's name or position, "db" the level as Live shows it, or "off": true. An automated send is refused. |
| `set_tempo` | `bpm` | Set the tempo in BPM |
| `transport` | `start_marker`, `position`, `action` | Action: play \| stop \| continue ; optional position (beats) to jump to first; optional start_marker (beats): where plain play, and a launched or recording Session slot, start from. "continue" plays from the position instead. |
| `fire` | `track`, `slot` | Launch a Session clip (`track`, `slot`) |
| `stop_track` | `track` | Stop the Session clips of a track |
| `undo` | none | Undo the last step in Live |
| `redo` | none | Redo it |

## Not in the tables

- `reload`: the Remote Script reads `commands.py` again, so a new or changed command works without restarting Live.
