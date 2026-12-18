# Ableton's Live API (the LOM)

Ableton does not publish a public spec for this. The real API — the **Live
Object Model** (LOM) — only exists inside a Python **Remote Script** that
Live itself loads (Preferences > Link, Tempo & MIDI > a control-surface
slot). There is no external HTTP or socket API from Ableton: you have to be
code running inside Live to call `song.view.selected_track`,
`clip_slot.create_clip()`, and so on. The only way to know what is there is
to introspect it from inside a running Remote Script.

PushHack (`remote-script/PushHack/`, see
[pushhack-remote-script.md](pushhack-remote-script.md)) **is** that Remote
Script. Its `debug.dir` command does exactly this introspection, read-only,
over PushHack's own JSON socket, so you don't need to write a Remote Script
yourself to look:

```
{"ns":"debug","cmd":"dir","root":"song","path":"view"}
-> {"names":[{"n":"selected_track","t":"Track"}, ...]}
```

`root` is `"song"` (the live `Song` object), `"app"`
(`Live.Application.get_application()`), or `"Live"` (the `Live` package
itself — lists its classes). `path` is a dotted walk of plain attribute
access from there (no calls, no indexing by number — `song.tracks.0` does
not work, only named attributes).

Everything below was captured this way against a real Push 3 running Live
12.4.25b3 (checked 2026-12-17). Property lists are themselves part of the
LOM and can change between Live versions — treat this as a snapshot, and
re-run `debug.dir` against your own Live if something here seems missing.

## What PushHack already uses

Grouped by the object in the LOM, with the PushHack command(s) that touch
it. This is every `Live.*` reference and every `song`/`track`/`clip`/
`device`/`app` attribute PushHack's source (`remote-script/PushHack/ns/*.py`)
actually calls.

**`Song`** (the `song` root) — `tracks`, `return_tracks`, `master_track`,
`scenes`, `view`, `tempo`, `signature_numerator`, `signature_denominator`,
`is_playing`, `current_song_time`, `loop`/`loop_start`/`loop_length`,
`punch_in`/`punch_out`, `metronome`, `record_mode`, `session_record`,
`arrangement_overdub`, `is_counting_in`, `can_undo`/`can_redo`,
`can_jump_to_next_cue`/`can_jump_to_prev_cue`, `can_capture_midi`,
`root_note`, `scale_name`, `scale_intervals`, `scale_mode`, `groove_amount`,
`swing_amount`, `cue_points` — all read by `transport.get`/`notes.scale`/
`arrangement.snapshot`. Written by: `start_playing`/`stop_playing`/
`continue_playing`, `tempo =`, `current_song_time =`, `loop_start =`/
`loop_length =`, `loop =`/`punch_in =`/`punch_out =` (via `_flag`),
`metronome =`/`record_mode =`/`session_record =`/`arrangement_overdub =`
(via `transport.set`), `groove_amount =`/`swing_amount =`, `undo()`/
`redo()`, `tap_tempo()`, `jump_to_next_cue()`/`jump_to_prev_cue()`,
`capture_midi()`, `root_note =`/`scale_name =`/`scale_mode =`,
`create_midi_track()`/`create_audio_track()`/`create_return_track()`,
`stop_all_clips()`, `capture_and_insert_scene()`, `create_scene()`,
`duplicate_scene()`, `delete_scene()`, `move_device()`. `master_track`,
`return_tracks` and plain track equality are how `track.ref_of`/`kind_of`
tell a track's kind and reference.

**`Song.View`** (`song.view`) — `selected_track` (get/set), `selected_scene`
(get/set), `selected_device` is actually on `Track.View`, not here (see
below); `highlighted_clip_slot =`, `detail_clip` (get/set),
`follow_song`/`draw_mode` (get/set), `select_device()`. Used by
`modes.selection`, `session.select_clip_slot`, `arrangement._select_clip`,
`device.select`, `track.select`, `session.select_scene`.

**`Track`** (a track, return track, or the master) — `name`, `color`,
`mute`, `solo`, `arm`, `can_be_armed`, `is_foldable`, `fold_state`,
`group_track`, `is_frozen`, `is_visible`, `has_midi_input`/
`has_audio_input`, `current_monitoring_state`, `playing_slot_index`/
`fired_slot_index`, `input_routing_type`/`input_routing_channel`/
`available_input_routing_types`/`available_input_routing_channels`,
`output_routing_type`/`output_routing_channel`/
`available_output_routing_types`/`available_output_routing_channels`,
`output_meter_left`/`output_meter_right`, `mixer_device`, `devices`,
`clip_slots`, `arrangement_clips`, `view`. Written: `name =`, `color =`,
`mute =`/`solo =`, `arm =`, `current_monitoring_state =`,
`input_routing_type =`/`input_routing_channel =`/`output_routing_type =`/
`output_routing_channel =`, `fold_state =`, `stop_all_clips()`,
`delete_device()`, `move_device()` is on `Song`, not `Track`.

**`Track.View`** (`track.view`) — `selected_device` (get/set). The thing
that actually decides what Push's hardware Delete/Device-view/Replace acts
on. `select_device()` is on `Song.View`, confusingly, not here.

**`Track.MixerDevice`** (`track.mixer_device`) — `volume`, `panning`,
`sends`, `track_activator`. Each is a `DeviceParameter` (see below).

**`DeviceParameter`** (a knob — mixer volume/pan/send, or a device
parameter) — `value` (get/set, raw, between `min` and `max`), `min`, `max`,
`default_value`, `str_for_value()`, `is_quantized`, `value_items`,
`automation_state`, `is_enabled`.

**`ClipSlot`** (one session grid cell) — `has_clip`, `clip`, `is_playing`,
`is_triggered`. Written: `create_clip(length)`, `delete_clip()`, `fire()`,
`stop()`.

**`Clip`** — `name`, `color`, `is_midi_clip`/`is_audio_clip`, `length`,
`looping`, `loop_start`/`loop_end`, `start_marker`/`end_marker`, `muted`,
`is_playing`/`is_triggered`/`is_recording`, `playing_position`,
`signature_numerator`/`signature_denominator`, `launch_mode`,
`launch_quantization`, `legato`, `has_envelopes`, `velocity_amount` (MIDI),
`gain`/`gain_display_string`/`pitch_coarse`/`pitch_fine`/`warping`/
`warp_mode`/`file_path` (audio), `get_notes_extended()`,
`add_new_notes()`, `remove_notes_extended()`, `quantize()`, `crop()`,
`duplicate_loop()`. Most `set`-table properties are written the same way
they're read. A note is a `Live.Clip.MidiNoteSpecification(pitch=, 
start_time=, duration=, velocity=, mute=)`; reading one back gives
`note_id`, `pitch`, `start_time`, `duration`, `velocity`, `mute`,
`probability`.

**`Scene`** — `name`, `color`, `is_triggered`, `fire()`,
`fire_as_selected()`.

**`Device`** — `name`, `class_name`, `type`, `is_active`, `parameters`,
`chains`, `can_have_drum_pads`, `drum_pads`, `view`. `type` is
`Live.Device.DeviceType`. A device is deleted via its **track's**
`delete_device(index)`, not a method on the device itself.

**`Device.View`** (`device.view`) — `is_collapsed`, `selected_drum_pad`.

**`Chain`** (inside a rack) — `name`, `color`, `mute`, `solo`, `devices`,
`delete_device(index)`.

**`DrumPad`** — `note`, `name`, `mute`, `solo`, `chains`.

A **Simpler** device additionally has `sample`, `playback_mode`,
`slicing_playback_mode`; its `Sample` has `slices`, `length`.

**`Live.Conversions`** (module-level functions, not an instance) —
`create_midi_track_from_drum_pad(song, pad)`,
`sliced_simpler_to_drum_rack(song, device)`,
`audio_to_midi_clip(song, clip, Live.Conversions.AudioToMidiType.X)`,
`create_midi_track_with_simpler(song, clip)`,
`create_drum_rack_from_audio_clip(song, clip)`,
`is_convertible_to_midi(song, clip)`.

**`Live.Application`** — `Live.Application.get_application()` is the root
of `app`. `app.view` has `focus_view`/`show_view`/`hide_view`/
`toggle_browse`/`is_view_visible`/`focused_document_view`/`browse_mode`
(the view names PushHack knows: `Browser`, `Arranger`, `Session`, `Detail`,
`Detail/Clip`, `Detail/DeviceChain`).

**`app.browser`** (`Live.Application.get_application().browser`) — the
category roots `instruments`, `sounds`, `drums`, `audio_effects`,
`midi_effects`, `samples`, `places`, `plugins`, `user_library`,
`user_folders`, `current_project`, `packs`; `load_item(item)`; and
**`hotswap_target`** (get/set) — set it to a `Device` before `load_item()`
and the load replaces that device in place instead of appending; this is
what `browser.py`'s `"replace": true` is built on (see
[pushhack-remote-script.md](pushhack-remote-script.md)). A browser item
(`BrowserItem`) has `name`, `is_loadable`, `is_folder`, `uri`, `children`.

## Example: programming a drum clip

Putting several of the pieces above together: a basic drum groove, built
entirely over the socket, with no Live UI interaction. In order:

**1. Look up the actual pad mapping.** Don't assume General MIDI numbers —
every Drum Rack can differ (`notes.drum_pads`, which reads `Device.drum_pads`
and each `DrumPad`'s `note`/`name`):
```
{"ns":"notes","cmd":"drum_pads","track":0,"device":0,"filled":true}
```

**2. Check the Set's actual time signature** (`transport.get`, reading
`Song.signature_numerator`/`signature_denominator` — this Set is 3/4, not
4/4, which is why the clip below is 4 bars of 3 beats, not 4):
```
{"ns":"transport","cmd":"get"}
```

**3. Create an empty clip in an open slot** (`session.create_clip`, calling
`ClipSlot.create_clip(length)`; length is in beats — 4 bars × 3 beats = 12):
```
{"ns":"session","cmd":"create_clip","track":0,"scene":0,"length":12}
```

**4. Add the notes** (`clip.add_notes`, building a tuple of
`Live.Clip.MidiNoteSpecification` and calling `Clip.add_new_notes()`;
`start`/`duration` are in beats, `pitch` is the pad's MIDI note from step 1,
`velocity` is 1–127). Kick on beat 1, snare on beat 3, closed hihat on every
8th note, a crash on the downbeat:
```
{"ns":"clip","cmd":"add_notes","track":0,"scene":0,"notes":[
  {"pitch":49,"start":0.0,"duration":0.3,"velocity":100},
  {"pitch":36,"start":0.0,"duration":0.1,"velocity":112},
  {"pitch":38,"start":2.0,"duration":0.1,"velocity":105},
  {"pitch":42,"start":0.0,"duration":0.1,"velocity":78},
  {"pitch":42,"start":0.5,"duration":0.1,"velocity":60}
  ... (repeated per bar: kick at beat 0, snare at beat 2, hihat every 0.5 beats)
]}
```

**5. Name it** (`clip.set`, writing `Clip.name`):
```
{"ns":"clip","cmd":"set","track":0,"scene":0,"name":"Basic Groove 3-4"}
```

Each of the three mutating calls (`create_clip`, `add_notes`, `set`) is its
own separate undo step in Live — see `begin_undo_step()`/`end_undo_step()`
below for how a command could group them into one instead.

## What's available but unused

From the same introspection, grouped the same way — things PushHack's code
never touches. Not a recommendation list, just what's there. A lot of it is
read-only convenience or the event-driven half of the API (every listed
property below also has `add_<name>_listener(fn)` /
`remove_<name>_listener(fn)` — Live calling you back on change, instead of
polling with a topic the way PushHack does it).

**`Song`**
- `file_path` — the Set's file path, empty for an unsaved Set. Would answer
  "is this Set actually saved, and to what" directly (relevant to the
  "Untitled" Set confusion earlier in this project's own history).
- `begin_undo_step()` / `end_undo_step()` — group several LOM edits into one
  undo step. PushHack's own doc already flags that it does **not** do this:
  "the script does not group them." A multi-call command like the drum-clip
  recipe (`create_clip` + `add_notes` + `set name`) could wrap itself in
  one undo step with this instead of leaving three separate ones.
- `trigger_session_record()`, `session_record_status`,
  `session_automation_record`, `re_enable_automation()`/
  `re_enable_automation_enabled`.
- `exclusive_arm`, `exclusive_solo` — the "only one track armed/soloed at a
  time" switches.
- `is_ableton_link_enabled`, `is_ableton_link_start_stop_sync_enabled`,
  `tempo_follower_enabled` — Link state ([docs/audio-bus.md](audio-bus.md)
  territory, not currently read via PushHack).
- `groove_pool`, `tuning_system` — Live 12's groove and MPE/microtuning
  systems; neither has a PushHack namespace.
- `visible_tracks`, `is_cue_point_selected`, `set_or_delete_cue()`,
  `find_device_position()`, `play_selection()`, `scrub_by()`,
  `jump_by()`, `nudge_up()`/`nudge_down()`.
- `get_data()`/`set_data()` — a key-value store Live persists with the Set
  itself; a hack could stash its own small state inside the Set instead of
  (or alongside) `/data/push-hack/`.

**`Song.View`**
- `selected_chain`, `selected_parameter` — what's selected inside a rack and
  which parameter's mapped, beyond just the selected device.
- `mod_mapping_device`/`mod_mapping_parameter` — Live's "Configure" mod
  mapping target.

**`Track` / `master_track` / `selected_track`** (same class for all three)
- `take_lanes`, `create_take_lane()`, `duplicate_clip_to_arrangement()`,
  `duplicate_device()`, `insert_device()`, `create_audio_clip()`/
  `create_midi_clip()` (directly on the track, not through a `ClipSlot`),
  `jump_in_running_session_clip()`.
- `input_meter_left`/`input_meter_right`/`input_meter_level` — PushHack's
  `track.get`/`meters.get` only read **output** meters.
- `current_input_routing`/`current_output_routing` (and `_sub_routing`) —
  a lower-level routing read than the `input_routing_type`/`channel` pair
  PushHack uses.
- `is_part_of_selection`, `is_grouped`, `can_be_frozen`,
  `performance_impact` (Live 12's CPU-impact-per-track indicator),
  `muted_via_solo`, `implicit_arm`.

**`Track.View`**
- `device_insert_mode`, `select_instrument()`.

**`Track.MixerDevice`**
- `crossfader`, `crossfade_assign`, `crossfade_assignments`,
  `panning_mode`/`panning_modes` (Live 12 stereo/split-stereo pan),
  `cue_volume`, `left_split_stereo`/`right_split_stereo`, `song_tempo` (a
  per-track tempo-automation-follow parameter, distinct from `Song.tempo`).

**`Scene`**
- `tempo`/`tempo_enabled` and `time_signature_numerator`/
  `time_signature_denominator`/`time_signature_enabled` — **per-scene**
  tempo and time signature overrides (`session.set_scene` only writes
  `tempo`, never the time-signature-per-scene fields, and never reads
  `tempo_enabled`/`time_signature_enabled`).
- `is_empty`, `set_fire_button_state()`.

**`Device` / `Device.View`**
- `device_insert_mode` lives on `Track.View`, not here; nothing extra
  unused directly on `Device` beyond what's already listed above.

**`app` / `app.view`**
- `control_surfaces`, `number_of_push_apps_running`.
- `average_process_usage`/`peak_process_usage` — Live's own CPU-load
  reading, which `push-manager`'s own CPU numbers (its README mentions
  "Idle Push uses about 13% (Live)") currently come from the OS, not Live.
- `show_message()`/`show_on_the_fly_message()` — pop a message on Live's
  own UI (not Push's hardware screen) from a script.
- `get_version_string()`/`get_major_version()`/`get_minor_version()`/
  `get_bugfix_version()` — Live's own version, from inside the LOM, instead
  of reading `Log.txt`'s folder name the way this project's scripts do.
- `app.view.zoom_view()`, `app.view.scroll_view()`.

**`app.browser`**
- `clips` — a root category PushHack's `ROOT_ATTRS` does not include
  (alongside the ones it does: `instruments`, `sounds`, `drums`,
  `audio_effects`, `midi_effects`, `samples`, `places`, `plugins`,
  `user_library`, `user_folders`, `current_project`, `packs`).
- `colors`, `legacy_libraries`, `max_for_live`.
- `filter_type`, `preview_item()`/`stop_preview()` — audition a browser item
  without loading it.
- `relation_to_hotswap_target` — what a given browser item's relationship
  is to whatever `hotswap_target` is currently set to.

**`Live` module — classes with no PushHack namespace at all**
`CcControlDevice`, `Chain` (read via a rack device's `.chains`, but the
class itself — mixer, etc. — isn't walked further), `ChainMixerDevice`,
`CompressorDevice`, `DriftDevice`, `DrumCellDevice`, `DrumChain`,
`Eq8Device`, `Envelope` (clip automation envelopes — `Clip.has_envelopes`
is read, but no command reads or writes an envelope's breakpoints),
`Groove`/`GroovePool`, `HybridReverbDevice`, `Licensing`, `LooperDevice`,
`MaxDevice`, `MeldDevice`, `MidiMap`, `PluginDevice` (the class behind every
VST3 device `browser.py` loads, but nothing reads a `PluginDevice`-specific
attribute beyond what the generic `Device` class already gives),
`RackDevice`, `RoarDevice`, `ShifterDevice`, `SpectralResonatorDevice`,
`TakeLane`, `WavetableDevice`.

## Capturing more of this yourself

```
{"ns":"debug","cmd":"dir","root":"song","path":"view.selected_track.view.selected_device"}
```
returns nothing useful when no device is selected (an empty object has no
public attributes) — select a device first, on the hardware or via
`device.select`, then `dir` it. The same goes for anything keyed off a
current selection (`song.view.detail_clip`, `song.view.selected_chain`): the
object has to actually exist right now for `dir` to show anything.
