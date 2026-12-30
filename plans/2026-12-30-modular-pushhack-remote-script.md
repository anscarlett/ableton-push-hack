# Plan: modular PushHack Python script

**Status (2026-12-30): step 1 approved and built, not yet checked on a Push. Steps 2 to 6 are open.**

## Summary

Keep one Remote Script, PushHack, and keep its wire protocol unchanged while the inside is reorganised. The script is already split into a hub and 11 namespace files, so this is a restructure in small steps, not a rewrite.

- **Main gain:** each module loads on its own, so one broken module cannot stop the rest. Today it can.
- **Contract:** the 100 commands and 10 topics become a tested, machine-readable list that the Rust client can be built from.
- **Out of the script:** VST, NAM and other plugin modules belong on the Rust side. They reach Live through the same socket and add no Python.

This plan is based on `main` of both repositories on 30 December 2026 (script 0.5.10). Nothing was run on a Push.

## The script today

It lives in `ableton-push-hack/remote-script/PushHack/`, about 2,700 lines of Python. All 113 off-device tests pass.

| Part | Files | Job |
| --- | --- | --- |
| Live entry | `PushHack.py`, `__init__.py` | Control surface class. Live’s `update_display` drives everything, about every 100 ms |
| Plumbing | `server.py`, `protocol.py`, `hub.py`, `registry.py`, `errors.py` | Sockets, JSON lines, dispatch, subscriptions |
| Features | `ns/*.py` (11 files) | `transport`, `track`, `session`, `clip`, `device`, `notes`, `browser`, `arrangement`, `listen`, `modes`, `debug`, plus `meters` inside `track.py` |
| Shared helpers | `ns/common.py` | Finds tracks, scenes, clips and devices from a client’s reference |

The script does not handle pads, buttons, LEDs or the screen. Those go through ALSA MIDI and push-manager. Moving Slate to a user mode device therefore does not change the script’s role: it stays the data link to Live.

## The interface to the Go code

This is what a Rust client must speak. The full command reference is `docs/pushhack-remote-script.md`.

### Wire format

- **Address:** TCP `127.0.0.1:7704`, or the Unix socket `/tmp/push-hack.sock` (owner only).
- **Framing:** one JSON object per line in both directions, at most 1 MiB per incoming line. The first byte a client sends must be `{`.
- **Request:** `{"id":1,"ns":"transport","cmd":"get", ...arguments}`
- **Reply:** `{"id":1,"ok":true,"data":{...}}` or `{"id":1,"ok":false,"error":"code"}`. `data` is left out when there is none.
- **Event:** `{"t":"event","topic":"tempo","data":{...}}`, sent when a subscribed value changes, and once after subscribing.
- **Without `ns`:** `hello` (returns `protocol`, now 1, and `script_version`), `subscribe`, `unsubscribe`.
- **Topics:** `arrangement`, `device`, `meters`, `position`, `scale`, `selection`, `session`, `tempo`, `tracks`, `transport`.
- **Slow clients:** a client with more than 8 MiB of unread output is dropped.

### Timing

The script reads its sockets once per tick, so a call waits up to about 100 ms. All complete lines waiting on one connection run in order in the same tick, up to 64 KiB read per tick. A Rust client that keeps one connection open and sends several requests together already avoids most of the delay, with no script change.

### Who calls what

| Client | Connection | Uses |
| --- | --- | --- |
| Slate (`src/pushhack.go`) | A new TCP connection for every call, no subscriptions | `session`: get, fire\_clip, stop\_clip, delete\_clip, create\_scene · `clip`: get, notes, add\_notes, remove\_notes · `track`: list, set · `transport`: get, play, stop, continue, undo, set\_time, set\_loop, set\_loop\_on · `arrangement`: bta, place\_clip, clear\_track |
| push-manager (`live_bridge.go`) | A new TCP connection for every call | `hello` · `browser`: load, load\_sample, load\_plugin, list\_plugins · `transport`: get, play, stop · `notes.scale` · `listen` · `device.list` |
| push-manager (`devview.go`) | One long-lived connection | Subscribes to `device` |
| Other hacks | Through push-manager's `/api/live/*`, or directly | Tempo, scale and listen through `core/pmclient`. Braids is documented as using `track.ensure`, `tracks` and `meters` directly |

In user mode Slate polls `transport.get` every 100 ms and, while a song screen shows, `session.get` every second. The `transport` and `session` topics replace both.

### File contracts

push-manager also reads the script's files, so these must stay where they are:

- The folder name `PushHack`, with `__init__.py` in it.
- `protocol.py` at the top level, with a line that starts `SCRIPT_VERSION = "`. The System page reads the version with a pattern match.
- Every file is listed with its hash in the release manifest. The update swaps the whole folder.

## What to fix

| Problem | Evidence | Fix |
| --- | --- | --- |
| One bad module stops the whole script, silently | Reproduced off-device: when one namespace fails to register, the first start raises an error. The next instance starts with ports open and no server, so clients time out | Load each module separately. Report failures in `hello` and Live’s log |
| Layers are mixed | `ns/common.py` holds references, number checks and colours. `import Live` appears in five files | Separate plumbing, Live access and features |
| Large files with several jobs | `track.py` (351 lines) has mixer, routing, creation and meters. `session.py` (268) has grid, launching and scenes | Split by job, keep the command names |
| Arguments are checked by hand | A missing argument in `transport` or `browser` gives `failed`, not `bad_arg` | Declare arguments next to each command |
| References are positions | If a track is inserted between a read and a write, the write hits the wrong track | Add optional stable ids later |
| One feature is tied to one hack | `listen.py` hard-codes the track name “Stacks Listen” | Make the name an argument with the same default |

## Target layout

```
PushHack/
  __init__.py          unchanged
  PushHack.py          Live entry only: start, tick, stop
  protocol.py          stays here (version is read from it)
  core/                no Live imports
    server.py  hub.py  registry.py  errors.py
    loader.py          loads each module, isolates failures
    args.py            argument types and checks
  lom/                 the only place that imports Live
    app.py             browser, view, conversions, note class
    refs.py            track, scene, clip and device references
    values.py          safe reads, colours, parameters
  modules/
    transport.py  scale.py  modes.py  meters.py  debug.py
    track/             state, routing, create
    session/           grid, launch, scenes
    clip/              properties, notes, convert
    device/            devices, parameters, chains, drums, simpler
    arrangement/       read, edit
    browser.py  listen.py
```

Command names on the wire do not follow the folders. For example, `notes.drum_pads` keeps its name although its code moves to `device/`.

Each module provides a name, its commands with their arguments, its topics with their intervals, and an optional tick function. The loader registers a module completely or not at all.

The list of modules stays fixed in the repository. A folder where users drop their own Python is left out on purpose: that code would run inside Live during a performance. The October design for this script settled the same way.

## Steps

Each step is one pull request. Steps 1 to 5 keep protocol 1, and every existing client keeps working.

1. **Lock the contract.** Add a test that records every command, topic and error code. Fix the silent start-up failure.
2. **Bring in the Replace work.** Branch `feat/push-hack-replace-device` adds `"replace": true` to the browser loads (script 0.6.0). It started from script 0.5.0, so its version line, the changelog and the push-manager binary conflict with `main`. The NAM loader will probably want it, to swap captures in place.
3. **Separate the layers.** Create `core/` and `lom/`, move code, change no behaviour.
4. **Split the modules and add the loader.** `hello` gains a `modules` list with the state of each one.
5. **Declare arguments.** Generate `contract.json` and the command tables in the docs from the declarations. The Rust client tests against `contract.json`.
6. **Add what Rust Slate needs,** one at a time, each checked on a Push:
   - A faster tick for requests. [ableton-js](https://github.com/leolabs/ableton-js/blob/master/midi-script/AbletonJS.py) uses `Live.Base.Timer` with interval 1 to read its socket. [Another reference](https://photonicvelocity.github.io/LiveAPI/remote-scripts/) says scripts cannot register timers, so test this first.
   - `arrangement.rebuild_track`: clear, place all clips and restore the position in one call. Slate does this today in many calls.
   - A window for the `session` topic, which is fixed at 24 tracks by 40 scenes. Also a way to follow a chosen device by track and path, so a plugin module’s screen stays on its plugin when the selection moves. Today the device topic follows only the selected device. A path changes when devices are moved, so this works best with stable ids.
   - One undo step for a group of changes, and stable ids, if Live on the Push offers them.

## Testing

- **Off-device:** the 113 tests must pass after every step. Steps 3 and 4 change only their import paths.
- **On a Push:** after steps 1, 4 and each part of 6, install, restart Live, then check the System page, a preset load and Slate’s song screen. This needs your Push.
- **Undo:** keep the previous script folder. Copy it back and restart Live.

## Risks

- **Upstream merges.** `ableton-push-hack` is a fork of `federico-pepe/ableton-push-hack`. Moving files means later upstream changes to the script must be merged by hand.
- **Old and new files together.** Copying the new layout over the old folder leaves stale files. The release update swaps the folder. Hand copies during testing must delete it first.
- **Both rewrites at once.** Rust work can start against protocol 1 now. Only step 6 needs the two sides to agree.
