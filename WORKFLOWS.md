# Workflows

Ways of working that came out of the first project this bridge was built for: one finished track, arranged, mixed and mastered in
Live with Claude Code at the other end of the bridge. They are examples, not features: each one is a loop between a person with ears
and an assistant that can read the Set, measure audio files and write into Live.

The snippets use `client.send`; from Claude Code the same commands go through `ableton_command`. All of them were used in that
project, on Live 12.2.

## Rules that held throughout

- **The ear decides.** The assistant cannot hear. It can measure an export and say what it measured; whether something sounds right is
  the musician's call. Every finding was reported as "measured" or "not heard".
- **Read before writing.** The musician edits in Live at the same time. Before changing a clip, a device or a fader, read it; do not
  overwrite a note or a setting that was changed by hand, and do not put back a device that was removed.
- **New parts go in beside the old ones**, on their own tracks or in their own clips, never in place of what is there. Generated drums
  that sounded thin alone turned out right as a layer over the earlier ones.
- **Every change can be switched off.** A proposed change goes in as its own named device or its own clip, so that one click compares.
- **The transport belongs to the musician.** Playback is never started or moved without being asked.
- **Live is not versioned, so describe it.** After each save, the Set is read out into a text file and committed (workflow 9).

## 1. Trying chord progressions before anything is committed to Live

*Situation:* a melody exists, the harmony is open.

1. A script renders each candidate progression as a short audio file under the melody (plain triads, sevenths, slash chords, a rising
   bass line, jazz voicings), so the choice is made by listening, not by reading chord names.
2. The musician picks, often rejects all of them, and says why ("too functional", "does not sound natural"). The next round follows that.
3. The chosen progression is written into Live as MIDI, one looped clip per section, so that the instrument and the sound stay the
   musician's own:

```python
chords = {"Am": [57, 60, 64], "C": [60, 64, 67], "Dm": [62, 65, 69], "G": [55, 59, 62]}
notes = [{"pitch": p, "start": 4.0 * bar, "duration": 3.5, "velocity": 84}
         for bar, name in enumerate(["Am", "C", "Dm", "G"]) for p in chords[name]]
client.send("set_notes", {"track": "Chords", "start": 32.0, "length": 16.0, "notes": notes, "name": "Am C Dm G"})
client.send("set_clip", {"track": "Chords", "start": 32.0, "looping": True, "loop_start": 0.0, "loop_end": 16.0})
```

4. A different rhythm for the same chords is a different note list in the same clip (`"replace": True` is the default), which makes
   "play it as off-beats here, as long notes there" a one-line change per section.

The part tools (`part_pull`, `parts_sync`) keep such clips as JSON files in git, so an earlier version of a progression can be checked
out and pushed back into Live.

## 2. Taking the groove from a recording

*Situation:* a voice or an instrument with its own feel has to lead the rhythm section.

1. Measure, from the audio, where the syllables or hits fall inside the beat. In the first project the short syllable came early, at
   0.39 of the beat, not at 0.5.
2. Put that into a groove file, load it and set it on the clips, so that plain eighth notes written into Live land where the voice does:

```python
client.send("load_groove", {"name": "My swing 8ths"})                    # from User Library/Grooves
for c in client.send("list_clips", {"track": "Bass"})["arrangement"]:
    client.send("set_clip", {"track": "Bass", "start": c["start"], "groove": "My swing 8ths"})
```

3. Check on an export, not on the piano roll: measure each drum hit against the nearest syllable. A clip that starts between beats is
   swung on its own time line; give it a `start_marker` and write its notes from the beat before.

## 3. Drum parts from a brief

*Situation:* "the drums should be music too: no bar repeats, a different feel per section, and silent where they are silent now."

1. The brief becomes data in a script: sections, how busy each one is, which sounds, where fills and turnarounds go. A seeded random
   generator writes the bars, so the same run always gives the same part.
2. `--dry` prints the bars as a chart to read and argue about before anything is written.
3. The bars are written into the clips that exist; clips are never moved or deleted, so the musician's arrangement and silences stay:

```python
for c in client.send("list_clips", {"track": "Kick"})["arrangement"]:
    bars = bars_for(c["start"], c["end"])                                # your generator
    client.send("set_notes", {"track": "Kick", "start": c["start"], "notes": bars})
```

4. One section at a time can be rewritten (`--only <clip start>`), and the notes as they were are stored in a file first.

Related: splitting one drum track into kick, snare and hat tracks for mixing is `duplicate_track` twice and `keep_pitches` on each copy.

## 4. The mix loop

*Situation:* the arrangement stands; the mix is muddy, or a part is not heard.

1. The musician exports all individual tracks. Scripts measure the files: level of each part, where its energy lies, which parts sit in
   the lead's own range and how far under it, how much of a group's sound is reverb tail.
2. Findings go to the musician in plain words. What to do is agreed, then written down as a plan: a list of steps, each with its reason.
3. Where the export allows, a step is tried first on the exported files (rebuild the mix with the change) and the result is both a
   number and a pair of files to listen to.
4. The plan is applied through the bridge. Every device the pass adds is named, here with the prefix `MIX`, so that it is plain later
   what came from where:

```python
client.send("setup_device", {"track": "Strings", "load": {"name": "EQ Eight", "where": "audio_effects"},
                             "name": "MIX wash high-pass 180",
                             "settings": {"1 Filter Type A": "High Pass 12dB", "1 Frequency A": 180, "1 Filter On A": "On"}})
```

5. The pass can be run again at any time: a device that is there is left alone, and a fader that is at neither its old nor its planned
   value was moved by hand and is not touched.
6. The notes on the mix are generated from the plan and the Set, so they never drift from what is in Live.
7. Export again, measure again.

## 5. Ducking, and keeping it wired

*Situation:* instruments should step back while the voice sings; the bass should make room for the kick.

```python
client.send("setup_device", {"track": "Instruments", "load": {"name": "Compressor", "where": "audio_effects"},
                             "name": "MIX duck from voice", "settings": {"Threshold": -28.5, "Ratio": 2.0, "Attack": 20, "Release": 400}})
client.send("sidechain", {"track": "Instruments", "device": "MIX duck from voice", "from": "Voice"})
client.send("sidechain", {"track": "Instruments", "device": "MIX duck from voice", "tap": "Pre FX"})
```

Two things learned:

- A sidechain breaks silently when tracks are renamed, regrouped or rebuilt. A small check script reads every planned ducking back
  (device there, switched on, source, tap, the source track not muted) and is run after any such change.
- If the voice is ridden with automation inside its own effect chain, a compressor listening after that chain ducks harder whenever
  the voice is turned up. Listening before the effects (`"tap": "Pre FX"`), with the threshold moved to match, keeps the two apart.

## 6. A change on trial

*Situation:* a measurement suggests an EQ move, but only the ear can say whether it helps.

Each suggestion goes in as one device at the end of its chain, with a name that says what it does. Switched off it is the sound as
before; switched on it is the suggestion; deleted it is rejected.

```python
client.send("setup_device", {"track": "Pad", "load": {"name": "EQ Eight", "where": "audio_effects"},
                             "name": "MIX pad: 1.33 kHz tone down",
                             "settings": {"1 Filter Type A": "Bell", "1 Frequency A": 1330, "1 Gain A": -4.0,
                                          "1 Resonance A": 2.5, "1 Filter On A": "On"}})
```

To undo a boost inside the musician's own EQ without touching it, add the mirror band (same frequency and Q, opposite gain) in a new
device after it. For a comparison at equal loudness, give the device under test an output trim for the length of the test and name it
so that it cannot be forgotten.

Not every trial works. Centring the low end of a drum sound took 6 dB off one sample and nothing off another, so no level could
match it; the device was removed again.

## 7. One room for the dry parts

*Situation:* the voice has space around it, the band sounds flat and dry.

```python
client.send("create_return", {"name": "Space"})                          # Live names it "A-Space"
client.send("setup_device", {"track": "return:A-Space", "load": {"name": "Reverb", "where": "audio_effects"},
                             "settings": {"Dry/Wet": 100, "Decay Time": 1600, "Predelay": 25}})
for track, db in (("Snare", -10), ("Piano", -10), ("Arp", -12), ("Hats", -16)):
    client.send("set_send", {"track": track, "send": "A-Space", "db": db})
```

The return's fader is then the amount of room for the whole band, and muting the return compares.

## 8. Mastering on the main track, by measurement

*Situation:* the mix is done and has to reach a loudness without clipping.

1. Measure the exported mix: loudness, true peak, which part makes the peaks, and what a limiter would have to do for each target.
2. Effects on the main track work before its fader. If the fader was used to make headroom, move that amount into a Utility first:

```python
client.send("setup_device", {"track": "main", "load": {"name": "Utility", "where": "audio_effects"},
                             "name": "MASTER 1: level", "settings": {"Gain": -11.0}})
client.send("set_track", {"track": "main", "volume": 0.0})
client.send("setup_device", {"track": "main", "load": {"name": "Limiter", "where": "audio_effects"},
                             "name": "MASTER 2: limiter", "settings": {"Input Gain": 5.4, "Ceiling": -1.0, "Mode": "True Peak"}})
```

3. Export, measure the file, trim the limiter, export again. Each exported master is kept under its time until one is chosen.

## 9. A history for the Set

*Situation:* Live saves one binary file; nobody remembers what a compressor was set to last week.

After each save, one script takes `snapshot` and writes two files: everything readable as JSON, and the same as a text to read.
Both are committed with the Set file. Comparing the stored state with a fresh snapshot shows exactly what the musician changed since:

```python
old = {t["name"]: t for t in json.load(open("live_set_state.json"))["tracks"]}
for t in client.send("snapshot")["tracks"]:
    if t["name"] in old and old[t["name"]]["mixer"]["volume"] != t["mixer"]["volume"]:
        print(t["name"], old[t["name"]]["mixer"]["volume"], "->", t["mixer"]["volume"])
```

That comparison ran before almost every answer: "you moved the bass group by 1.5 dB and removed the piano EQ" is where a review starts.

## 10. Reading automation that cannot be read

*Situation:* the musician drew a volume ride and asks whether it is right. Live gives a script no access to the curve.

With Live stopped, moving the play position makes an automated control show its value there:

```python
home = client.send("song_info")["position_beats"]
for beat in range(32, 97, 4):
    client.send("transport", {"position": float(beat)})
    gain = [p["shown_as"] for p in client.send("get_device", {"track": "Voice", "device": "Utility"})["parameters"] if p["name"] == "Gain"][0]
    print(beat, gain)
client.send("transport", {"position": home})                             # put it back
```

Only when Live is not playing, and only when asked.

## 11. Sounds made outside Live

*Situation:* a layer that no instrument gives, such as a shaped bed of noise.

A script writes the audio file; the bridge places it, unwarped so that tempo automation does not stretch it:

```python
client.send("create_audio_clip", {"track": "Noise bed", "path": "/path/to/noise_bed.wav", "start": 68.0, "warp": False})
```

A preset from a pack is loaded by its place in the browser:
`client.send("load_device", {"track": 4, "name": "Field Recording Selector", "where": "packs", "path": ["Mood Reel", "Instruments", "Dark Textures"]})`.
