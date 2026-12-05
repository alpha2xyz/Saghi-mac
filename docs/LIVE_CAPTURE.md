# Live capture helper (prototype)

`saghi-mac/native/saghi-capture/` is a small standalone Swift program that records a meeting without a bot: the microphone ("me") and the computer's sound, i.e. the other side of a Zoom/Meet/Teams call ("them"), as two tracks. Nothing in the app or the build workflow uses it yet.

## Use

```
cd saghi-mac/native/saghi-capture && ./build.sh      # swiftc only, no Xcode project
./saghi-capture devices                              # JSON list of input devices (uid, name, default)
./saghi-capture record --dir DIR [--mic UID] [--seconds N]
```

`record` writes `DIR/me.wav` and `DIR/them.wav` (16 kHz, mono, 16-bit). `stop` on stdin, stdin EOF, SIGINT/SIGTERM, or `--seconds` ends it cleanly. Exit codes: 2 = macOS older than 14.4, 3 = microphone permission denied, 64 = bad usage, 1 = other error. Errors are also a JSON line.

stdout is JSON lines: `started`, `level` (10 per second, `me` and `them` peak 0..1), `warning` (`no-system-audio`, `mic-gone`, `device-changed`), `info` (`mic-back`, `system-audio-back`), `stopped` (final durations of both tracks).

## Design

- **Mic:** `AVAudioEngine` input node, voice processing is NOT enabled (it ducks other apps and silenced the mic for the other side in Zoom). `--mic UID` selects a device; default is the system input.
- **Computer's sound:** Core Audio process tap (`CATapDescription`, stereo global tap excluding this process, not muted so the user still hears the call) read through a private aggregate device. Needs macOS 14.4+ (audio-capture permission).
- **One clock:** every buffer carries its host time. Each track writer places samples by that time; a gap longer than 100 ms is filled with silence, and on stop both tracks are padded to the same length. So `me.wav` and `them.wav` have identical durations and line up sample for sample.
- **Crash safety:** WAV data is appended as it arrives and the header (sizes) is rewritten and fsynced every 5 s. After `kill -9` the files play, minus at most the last 5 s.
- **Resilience:** mic engine restarts on a configuration change or when the mic comes back; the tap is rebuilt when the default output device changes.

## Permissions

- Microphone: `NSMicrophoneUsageDescription`.
- System audio: `NSAudioCaptureUsageDescription`. macOS shows its own prompt on first tap; it is listed in System Settings > Privacy & Security > "Screen & System Audio Recording" (audio-only section).
- Both strings live in `Info.plist`, embedded in the binary with `-sectcreate` (see `build.sh`), and the binary is signed with identifier `app.saghi.capture`.
- When run from a terminal or another app, macOS attributes the permission to the parent ("responsible") app. Inside Saghi.app the helper is launched by the app, so the app itself needs both usage strings in its own `Info.plist` and its stable signing identity (otherwise the grant is lost on every update, see STATUS 2026-11-29). The helper binary should ship in `Contents/MacOS/` or `Contents/Helpers/` and be signed with the same identity.
- Product rules decided by the owner: macOS 14.4+ only, a consent notice before the first recording, a recording indicator that is always visible.

## Proven on a real Mac (2026-12-05, macOS 27, Apple silicon, built-in mic)

- Builds with `swiftc` (target macOS 14.4), no warnings.
- 20 s run with `afplay` Glass.aiff in a loop and nobody speaking: `them.wav` 20.217 s with the Glass sound clearly present (peak about 0.09, near silence between plays), `me.wav` 20.217 s (identical). The mic track also heard a little speaker sound (peak about 0.04): without headphones the mic hears the speakers.
- `kill -9` after about 10 s: both files readable, about 10.2 s each.
- `dev/mic_check.py` ran while recording: the mic works for both (no exclusive grab). The Saghi app was running at the same time.
- No permission prompt appeared on this Mac (already granted to the parent app).

## Not proven / left to do

- Real Zoom/Meet/Teams call (the process tap should see their audio; not tried).
- A denied system-audio permission: macOS may just deliver silence instead of an error; there is no reliable check, so the UI should show the level meter and the `no-system-audio` warning.
- Bluetooth headsets switching profile mid-call, long recordings (hours), sleep/wake.
- Echo: with speakers, the "them" voice also lands in `me.wav`. When transcribing, drop `me` segments that overlap loud `them` audio, or advise headphones.

## To wire (Python side)

1. Meetings page: start = spawn `saghi-capture record --dir <meeting dir>` with stdin kept open; stop = write `stop\n` and wait for the `stopped` line (kill after a timeout, the files are still valid). Show the always-visible recording indicator and the consent notice first.
2. Read stdout lines: `level` for meters, `warning` for toasts.
3. Transcribe `me.wav` and `them.wav` separately with the existing engine (same clock, so segment times merge directly); store segments with `track = 'me'|'them'` (see the meetings schema).
4. Bundle: `build.sh` in `build-app.yml` (Xcode command line tools are on the runner), copy the binary into the app, add the usage strings to the app's `Info.plist`, sign with the app's identity.
5. Optional: let the user pick the mic (`devices`), keep or delete the WAV files after transcription.
