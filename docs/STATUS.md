# Status

Newest first. Every session adds an entry before it ends.

## 2027-01-01 - v0.5.0 released
**Area:** GitHub release, `README.md`.

- Released on the owner's yes: everything since 0.4.0 (dictation key choice, live typing, recording bar, mute, saved text, microphone fixes). Built from `28662e9`; every workflow step passed, including an Arabic sentence through the installed engine.
- Built into a draft release first, checked, then published. The workflow fills an existing draft, so notes can be written and files checked before anyone sees them.
- Checked: checksums of the light archive and the installer, the light archive equals the code on `main`, public links of the installer and the three parts answer. A throwaway 0.4.0 copy updated itself to 0.5.0 from the public release (light update, about 0.5 MB).
- The owner's Mac was updated from 0.4.0.29 to 0.5.0 with the app's own updater code; the signature verifies and his settings are unchanged.
- Not checked: a fresh install from the public release on a second Mac (the workflow installs the same bundle); the update window's buttons by hand.
- Release notes: no HTML wrapper, because the update window (Qt markdown) scrambles Arabic text inside a `div`.
- README: the two "arrives with the next release" lines removed.

## 2027-01-01 - PR 36 merged and installed (0.4.0.29)
**Area:** `main`, the owner's Mac, the repository page.

- PR 36 merged on the owner's yes after GitHub's tests passed. Installed from `origin/main` with `dev/install_local.sh --restart`; the signature verifies and the installed files match `main`.
- His trial settings were carried over with Saghi stopped, after a backup beside `settings.json`: mic key, saved text, live typing, recording bar, mute. Automatic update checks stay on, as before.
- Checked on the installed copy: the mic key mapping is active, and a synthetic double tap of the key opened the microphone and pasted the saved text into TextEdit.
- Not checked on the installed copy: dictating real speech, live typing and mute. All three were checked on the trial copy, which ran the same code.
- Still open: a keyboard connected after Saghi started, Bluetooth outputs.
- Repository page: topic `notch` removed, since the bar no longer uses the notch.
- Deleted: branches `feat/batch-2`, `feat/offline-batch-1`, `feat/live-typing`, all fully in `main`. `feat/dictation-key` is in `main` too, but another session's worktree still uses it.
- Next: the dictionary learns from corrections made after a paste. The README says the new parts arrive with the release after 0.4.0; that release is the owner's decision.

## 2027-01-01 - One PR for everything, README and docs (branch `feat/batch-2`)
**Area:** `README.md`, `saghi-mac/packaging/README_AR.md`, `docs/UI_DESIGN.md`, `saghi-mac/dev/screenshots/`.

- The owner asked for batch 1, live typing, the dictation key and the saved text in one PR, in place of PR 35, with the README brought up to date in the same PR.
- README (Arabic and English): choosing the dictation key, the four extras, two new troubleshooting lines, file transcription from the sidebar; a note says the new parts arrive with the release after 0.4.0. Screenshots redrawn with `dev/grab_screens.py`'s made-up data; new `window-settings-extras.png` and `recording-bar.png`.
- The packaged guide no longer describes the old coloured indicator, which the app does not have.
- Merge and install wait for the owner's yes. At install, his trial settings are carried over.

## 2027-01-01 - Choose the dictation key: Fn, mic key or a custom shortcut (joined into `feat/batch-2`, NOT on main, NOT installed)
**Area:** new `saghi/mic_key.py`, `dev/test_mic_key.py`; `hotkey_spec.py`, `hotkey_labels.py`, `settings.py`, `ui/dictation.py`, `ui/settings_page.py`, `ui/strings.py`, `dev/test_batch1_integration.py`.

- Settings > Dictation > "dictation key" is now one list: Fn, mic key (F5 without Fn), or a shortcut the user records. It replaces the Fn switch under "extras". New setting `mic_key`; `fn_key` and `hotkey` keep their meaning.
- The mic key does not send F5: the keyboard turns it into the "voice command" consumer key (checked in this Mac's keyboard map), which opens Apple dictation or Siri. While it is chosen, Saghi maps it to F18 with `hidutil` and listens for F18. Fn+F5 stays F5. In memory only: given back on quit, on "dictation off" and when another key is chosen; a marker file undoes it after a crash. Other mappings the user has are kept.
- Saved text on a double tap (settings `quick_text_enabled`, `quick_text`, off by default): a second press within 0.6 s of the first drops the recording and pastes the user's own text when the key is released. Works with Fn, the mic key and a custom shortcut, and with "tap to start" on or off. Side effect: a recording stopped within 0.6 s is replaced by the text.
- Suite with the installed app's Python: 46 of 47 pass; `test_gui_apiserver` fails only because the running Saghi holds the API port. `test_paste_unit`, `test_e2e_dictation`, `test_dictation_flow` not run. Real `hidutil` on and off checked on the owner's Mac.
- The owner pressed the real mic key on the trial copy: it records and transcribes. At his request the emoji on Home became Apple's own microphone symbol beside "F5"; the menu names the key in words.
- The owner used the double tap on the trial copy with his own text: it pasted.
- Not verified: a keyboard connected after Saghi started (the mapping may not reach it until the key is chosen again).
- Deleted: a login item and a system-wide remap this session had first set up outside the app.

## 2026-12-31 - Batch 2, live typing back (branch `feat/batch-2`, on top of batch 1)
**Area:** merge of `feat/live-typing`; `livetype.py`, `ui/dictation.py`, `ui/settings_page.py`, `ui/strings.py`, `dev/test_live_typing.py`.

- Live typing joined with the mic fix and batch 1. Its switch ("extras", off by default) needs auto-paste.
- Fixed: the live text stopped for good as soon as the last typed words were transcribed differently. Replay of 13 long recordings (46 to 104 s) through the real model: before, 9 had a pause over 20 s (one 59 s recording showed 5 of 68 words); after, only the recording with real silence has one. Two new checks fail on the old code.
- Suite with the installed app's Python: 46 of 47; `test_gui_apiserver` fails only because a running Saghi holds the API port.
- Next: the owner tries it; then learning from corrections and ready texts.

## 2026-12-31 - Optional features, batch 1 (branch `feat/offline-batch-1`)
**Area:** new `saghi/system_mute.py`; `hotkey.py`, `hotkey_spec.py`, `hotkey_labels.py`, `settings.py`, `history.py`; `ui/dictation.py`, `app.py`, `mainwindow.py`, `notch.py`, `sounds.py`, `settings_page.py`, `history_page.py`, `home_page.py`, `strings.py`; new tests `test_hotkey_extra`, `test_system_mute`, `test_history_retry`, `test_batch1_integration`, `test_quit_sound`.

- Six features, each with its own switch under Settings > Dictation > "extras", all off by default, all offline: Fn alone as a second dictation key; notch bar with cancel / confirm; mute the Mac while recording; paste the last dictation again (Option+V, changeable); transcribe again from History (Arabic / English); last three dictations on Home.
- With every switch off: the wav is now written before the history row, and the row stores its name. Saghi's own Cmd+V no longer reaches the hotkey code, keycode 179 (Globe) no longer cancels a hold, and the key listener is re-enabled if macOS disables it. SIGTERM now quits through the normal path (forced after 1.6 s).
- Sound comes back on every way a recording ends, at the 5 minute cap, on quit, on SIGTERM, and at the next start after a crash (marker file in the data folder).
- Live on the owner's Mac (branch run from source, throwaway data folder, synthetic key and mouse events, speech from the speakers): Fn tap, Fn hold, main key, confirm and cancel clicks with TextEdit staying in front, Option+V, plain V still types, Fn+arrow does not record, real mute and restore for four endings, retry with the real model, SIGTERM and SIGKILL while muted. All passed.
- Found: another dictation app that also uses Fn starts at the same time, and with both on the microphone Saghi got empty text. With the other app closed the same speech came out right. Two apps should not share the key.
- Suite with the installed app's Python: 45 of 46 pass; `test_gui_apiserver` fails only because the running Saghi holds the API port. `test_paste_unit`, `test_e2e_dictation`, `test_dictation_flow` not run.
- Not verified: a physical Fn press, Bluetooth or unplugged outputs, a frozen UI with the native event loop.
- Known: an Fn press of about 0.2 to 0.55 s counts as a tap. A retry in the same language gives the same text unless the dictionary or cleanup changed.
- The owner tried it (from source, 2027-01-01): Fn tap and hold, the bar's buttons and mute all good with a real finger on Fn. Changed after it: Fn now replaces the saved shortcut instead of joining it; the bar floats 2 cm above the bottom of the screen instead of opening from the notch (`ui/notch.py` became `ui/recording_bar.py`).
- **Deleted at the owner's request, with their tests:** "paste last dictation", "last dictations on Home", "transcribe again" (so `history.py` and `ui/history_page.py` are as on main, and the wav is written after the row as before). The feature list above describes the first version; what remains is Fn, the floating bar and mute.
- Next: batch 2 (live typing, learning from corrections, ready texts). Batch 3 (large language model) is dropped by the owner's decision.

## 2026-12-31 - Root cause of the stuck microphone, fixed (PR 34, merged and installed as 0.4.0.7)
**Area:** `saghi/recorder.py`; new `dev/test_mic_stop_deadlock.py`; `dev/test_mic_devices.py` (its fake stream accepts `finished_callback`).

- Cause, from native stacks taken during a hang: a lock-order deadlock between PortAudio and CoreAudio. `Pa_StopStream` -> `AudioOutputUnitStop` holds the AudioUnit lock and waits in `HALC_ProxyIOContext::StopIOProc`; the audio IO thread holds that one and waits for the AudioUnit lock in PortAudio's `startStopCallback` -> `AudioUnitGetProperty`. Neither ever returns, so every later open hangs too.
- It happens on `main` with no live typing and no sounds: a lone process got stuck after 101 open/stop cycles, three parallel ones after 36, 46 and 61. So live typing is not required. Why the evening of 2026-12-30 was worse (4 in 29 recordings with live typing on) is still not explained.
- Fix: the audio thread ends the stream itself (the callback raises `CallbackStop`), then `stop()`/`close()` run once it has finished. If no callback arrives within 0.5 s (device gone) it falls back to the old way and logs "did not end by itself".
- Proof on the owner's Mac, built-in mic: 455 recordings through the fixed `Recorder` in three parallel processes, 0 stuck, slowest stop 0.12 s. The new test fails on the old code. Suite with the installed app's Python: 41 of 42 pass; `test_gui_apiserver.py` fails only because the running Saghi holds the API port. `test_paste_unit` and `test_e2e_dictation` not run (they act on the live desktop).
- Not verified: the fix inside the installed app in daily use, and with mics other than the built-in one. The 6 s give-up and red light from PR 33 stay as the safety net.
- Merged as PR 34 (CI green) and installed on the owner's Mac as 0.4.0.7 with `install_local.sh --restart`; signature verifies, installed code matches `main`. First three dictations after the restart: no hang; one came back empty (5 s, peak 0.12, about the level of the key click alone in other recordings, so probably no speech; that audio is not kept, so not proven).
- Deleted: branch `fix/mic-stop-deadlock`, local and remote.
- Next: watch `saghi.log` for "did not finish" and "did not end by itself". The live-typing trial build on that Mac was replaced, so its switch is gone from Settings until `feat/live-typing` is rebased on this and merged.

## 2026-12-30 - Live typing at the cursor (branch `feat/live-typing`, local only: NOT pushed, NOT released)
**Area:** `saghi/livetype.py` and `saghi/livetext.py` (new), `ui/dictation.py`, `recorder.py` (`read_since`), `settings.py` (`live_typing`), `ui/settings_page.py`, `ui/strings.py`, `dev/install_branch.sh` (new); test `dev/test_live_typing.py`.

- New switch in Settings, off by default. On: the words two engine runs in a row agree on (minus the newest two) are typed at the cursor while the user talks, same key as always. Off: one paste at the end; the live code never runs.
- The final text is still the normal transcription of the whole recording. At the end only the part of Saghi's own text that differs is selected, read back and typed over. The full text is always on the clipboard and in the history.
- Method: key events with Unicode text sent to the target process (`CGEventPostToPid`), so they cannot land in another app and the hotkey listener never sees them. Focus, cursor and own text are read through Accessibility before every step; anything unexpected ends live typing for that take.
- Fallback to the normal paste: password field, unreadable field, selected text, a field that ignores the keys, Saghi's own window, auto-paste off.
- Learned: Chromium answers the system-wide focus question with error -25204; asking the front app directly works, so `AXField` does both.
- Streaming models were not used: the engine transcribes a short take in about 0.3 s, so repeating it is enough.
- `dev/install_branch.sh <commit>` installs a local commit after the owner's yes and keeps the replaced version; `--undo` puts it back. `install_local.sh` (origin/main only) is unchanged; run it after the merge.
- Installed on the owner's Mac as 0.4.0.5.1 (signature valid, same signing requirement). 42 Mac tests pass; `test_gui_apiserver.py` (port held by the installed app) and `test_e2e_dictation.py` (opens the mic) were not run. Real apps, with synthetic speech: Notes, WhatsApp, TextEdit, a Chromium page (textarea, contenteditable, ProseMirror editor). 31 saved takes: final text identical.
- First real use: worked in the Claude desktop app, not elsewhere. Fixed after it: Saghi's own fields were refused; one failed engine run (noise) ended live typing; apps that report no focused field are now asked to show it (`AXManualAccessibility`); Safari-type fields that do not count a trailing space; one word is held back instead of two. The log now names the app when no field is found.
- The fixed build, with the owner's key, mic and voice: worked to the end in the Claude and Hermes desktop apps. Not tried yet: his own Safari and Chrome.
- `dev/test_paste_unit.py` used to post a real Cmd+V into the app in front; it no longer does.

## 2026-12-16 - Stuck mic: red light + give up, restart button, mic test (branch `fix/mic-hang-restart-tray`)
**Area:** `saghi/ui/dictation.py`, `settings_page.py`, `tray.py`, `app.py`, `mainwindow.py`, `strings.py`; tests `dev/test_mic_devices.py` (section 8), `dev/test_gui_smoke.py`.

- Symptom on the owner's Mac: Saghi showed green "ready" but did nothing. Log: a mic stream close did not finish (20:04:45), then the next open never answered (20:05:16) and Saghi waited forever. Ollama was running with no model loaded; not the cause (memory 84% free). Fixed for now by quitting Ollama and restarting Saghi.
- Root cause: `stream.stop()/close()` hung inside the audio driver (left on a helper thread), and every later open then hangs too. Only a restart clears it; Saghi cannot retry its way out.
- Fix: a mic open that has not answered in 6 s is given up. Status turns error (red) with "restart Saghi" in the menu bar and in the window's light (that light used to follow only the model, so it stayed green). Presses while stuck open nothing and repeat the message. A late answer is closed, not left recording.
- New: "restart Saghi" in Settings (next to quit) and in the menu-bar menu; "test microphone" button in Settings (records 2 s, says ok / silent / stuck).
- Menu-bar icon: it is there (waveform glyph, right of the notch); the owner did not recognise it. Open question: use the Saghi logo instead.
- Merged as PR 33 (CI green) and installed on the owner's Mac as 0.4.0.5 with install_local.sh; branch deleted. Tests: new section 8 fails on old main, passes here. mic_devices, status_ui, tap_toggle, home_page, gui_smoke, hotkey_custom, new_options, sidebar_fold, ui_redesign pass (installed app's Python). Not released.

## 2026-12-09 - v0.4.0 released and installed; Mac test script fixed (branch `fix/mac-session-gguf`)
- v0.4.0 (Transcribe 2.0) published and installed on the owner's Mac with the release installer. Mac tests: 42 of 43 pass; `test_gui_apiserver.py` fails only because the installed Saghi already holds the API port (401 from the real app), not a release bug. 60 s of Arabic audio transcribed in 6.4 s.
- `dev/mac_session.sh` still looked for the old PyTorch `model/` folder: it now checks `model-gguf/*.gguf`, defaults to `main`, and takes the test WAV as an argument or `SAGHI_TEST_WAV` (the app bundle has no sample audio).
- Rerun with the installed Saghi quit: `test_gui_apiserver.py` passes (6 checks), so all 43 Mac tests pass on v0.4.0. `~/.saghi-work` deleted.

## 2026-12-08 - Switch to Cohere Transcribe 2.0 (branch `feat/transcribe-2`, NOT installed, NOT released)
**Area:** `.github/workflows/build-app.yml`, `saghi-mac/packaging/build_bundle.py`, `docs/BUILDING.md`, `THIRD_PARTY_NOTICES.md`, README texts, `saghi/engine.py` docstring. No runtime code changed (the engine and model picker match files by the `Q6_K.gguf` / `Q8_0.gguf` suffix).

- Bundle now builds transcribe.cpp at `fcdf11c` (0.6.0 or newer, needed for Transcribe 2.0) and ships `cohere-transcribe-2.0-Q6_K.gguf` ("Fast", default) and `-Q8_0.gguf` ("Full"), sha256 and sizes pinned. The 2.0 GGUF repo has no LICENSE/NOTICE: the workflow takes the Apache-2.0 text from the earlier handy-computer repo and writes the NOTICE.
- The version stamp `REQUIREMENTS_SHA256` now also mixes in the model hashes, so installed apps get a **full** update (a light update only swaps `saghi/` and would never deliver the new model or CLI). Without this the release would have been a silent no-op for existing installs.
- Tests with the installed app's Python: gguf_engine, models_page, update_bundle_scope, new_options, bundle_sign, cleanup, update_restart, segmentation all pass. Evidence for the switch: `docs/TRANSCRIBE2_EVAL.md` (PR 26).
- Not done: the release. The first full update downloads about 4.2 GB.
## 2026-12-08 - Cohere Transcribe 2.0 / Nano vs current model (branch `docs/transcribe2-eval`, docs only)
**Area:** `docs/TRANSCRIBE2_EVAL.md` only. No app change, nothing installed.

- Official repos and GGUFs exist (Apache 2.0). Needs transcribe.cpp 0.6.0+; the bundled CLI is too old.
- 18 public reference clips, Q6_K: WER current 22.9%, Transcribe 2.0 20.4%, Nano 25.5% (differences are a few words, noise). Speed and RAM about equal for current and 2.0; Nano 2x faster, 0.42 GB.
- Second test on the owner's own 11 clips (WhatsApp + Voice Memos) through the real engine: Transcribe 2.0 clearly better by reading, cleanup already handles its fillers, no truncation. Recommendation: switch to Transcribe 2.0 Q6_K (needs newer bundled CLI + release, owner's yes). Q8_0 of Transcribe 2.0 tested too: no gain over Q6_K (5 words of 880 differ), so Q6_K stays the default.
- Deleted: scratch folder `~/.saghi-bench-v2` (clone, models, outputs) after the owner said done.

## 2026-12-05 - Plan: learn from fixes after paste (branch `plan/paste-learning`, local only, nothing built)
**Area:** `docs/PASTE_LEARNING.md` only.

- The owner asked whether to merge unfd into Saghi. Answer: no merge (Swift vs Python, separate releases); take unfd's idea of reading the focused field through Accessibility so the dictionary learns from fixes made after a paste.
- Plan written. Step 0 built: `saghi/paste_probe.py` logs one line after each completed auto-paste (bundle id, field role, readable, contains the pasted text, size bucket; never the text; password fields skipped), on a daemon thread with a 0.25 s AX timeout. Test `dev/test_paste_probe.py`; suite 38/38. Installed on the owner's Mac for a day of normal use. **Remove the probe** when step 1 (the watcher) lands, or if the plan is dropped.

## 2026-12-05 - Everything squashed into one PR (#24, branch `feat/meetings-dictionary-redesign`)
**Area:** whole repo (one squash of the meetings, dictionary, minutes, models page, API token, window redesign and sound work).

- The owner tried 0.3.3.50 daily-use build and said go. All local branches were checked to be inside the squash before it was made.
- Before the squash: invented words replace business-like ones in `dev/test_vocab_store.py`; README text and screenshots now show the new window, meetings and dictionary; 11 unused screenshots deleted.
- `check-repo.sh --public`: OK. Dev suite with the app's Python: 37/37.
- Deleted: worktrees `integration`, `live-capture-proto-f626cc`, `meetings-core-d1ad31`, `ui-layout`; local branches of all earlier session work; remote branches `claude/{api-token,live-capture-proto,llm-minutes,meetings-core,vocab-learn}-*`.
- Outside the repo: the owner's WhatsApp digest script and an agent note now send the API token (they got 401 since the token build was installed).
- Next: merge #24 when CI is green, install from main with `install_local.sh --restart`, delete the feature branch and the last worktree.

## 2026-12-05 - Start and stop tones now match Hermes (branch `claude/ui-redesign-de390f`, local only, installed on the owner's Mac as 0.3.3.49)
**Area:** `saghi/ui/sounds.py`, `saghi/ui/assets/sounds/stop.wav`, `dev/make_sounds.py`, new `dev/test_sounds.py`.

- The owner asked for the end-of-recording sound to match the Hermes desktop app. Hermes' default turn-end cue ("Two-note comfort": E4 then C4 over C3, 3.8 kHz low-pass, short noise reverb, MIT) is redone in numpy in `make_sounds.py` (fixed seed) and replaces the old 0.2 s pluck. Stop volume 0.32 -> 0.5 (the chime is low and soft). Start, discard and error tones unchanged.
- Saghi has no live meeting recorder (meetings are imported files), so only dictation's stop tone changed.
- `test_sounds.py` fails on the old file (0.2 s) and passes now. Full suite with the installed app's Python: 37/37. Installed and signed (team id unchanged); log shows the hotkey started, no permission warnings.
- Then the owner picked Hermes' rising "listening" chime (G5 -> C6, `wake-sound.ts`) for the start tone too; installed as 0.3.3.50. Suite 37/37.

## 2026-12-05 - Whole-window redesign to the macOS guidelines (branch `claude/ui-redesign-de390f`, local only, NOT pushed, NOT installed)
**Area:** all of `saghi/ui/` (new `pages.py`), `saghi/models.py` (`format_size` only), new `docs/UI_DESIGN.md`, new `dev/test_ui_redesign.py`, rewritten `dev/grab_screens.py`, updated `dev/test_{gui_smoke,sidebar_fold,models_page,home_page,vocab_integration,sf_symbols}.py`. Dictation (hotkey, recorder, paste, engine) untouched.

- **Spec:** `docs/UI_DESIGN.md` (navigation, each page, toolbar items, why, deviations). Reference: Apple HIG pages and the `apple-human-interface-skills` Claude skill (linked there).
- **Structure:** `saghi/ui/pages.py` is the one list of pages (key, title, symbol, group, builder, on-show, badge). Sidebar, page stack, toolbar titles and `MainWindow.navigate()` are built from it; a new page is one entry.
- **Owner complaints, each with checks in `dev/test_ui_redesign.py` (28 of the first 36 failed before; 39 checks now):**
  1. File transcription is a sidebar page («تفريغ ملف»), no longer a button in Settings > App; its dialog is gone.
  2. A meeting's actions are toolbar items: back, «اكتب المحضر», export (`square.and.arrow.up`, menu), delete (`trash`). No «المزيد».
  3. Dictionary: one sentence says what it does; each suggestion shows the right word, what was written instead and the sentence; one button «اعتمد», a small x dismisses (archived, not suggested again); «كلماتي» with a trash button each and two fields to add a word. It moved to the main sidebar with a count of waiting suggestions.
  4. Sidebar toggle is a flat `sidebar.right` button at the top of the window beside the sidebar, in a toolbar row that also carries the page title and the page's actions.
  5. Models > minutes: no «تلقائي» row; the recommended model is preselected (nothing is written until the user picks) and marked «موصى به» once.
  6. Also: page subtitles removed (the toolbar names the page); empty states with a symbol, a sentence and the next action; meetings list and history rows drawn the same way; History is side by side in a wide window; Latin-only labels (model names, sizes) sit on the reading side; selection uses the system accent colour instead of the pale text-highlight tint (white text on it was unreadable); the Home page no longer repeats the model picker (it lives on the Models page, with the restart note and button); default window 820x600; Cmd+, opens Settings.
- **Tests:** full suite (36 files, all but the 5 Mac/port tests) passes with the installed app's Python. Installed Saghi.app signature and Info.plist hash identical before and after.
- **Screenshots:** every page, light and dark, wide and narrow, looked at in Qt's Fusion style and in the real macOS control style (window never shown on screen). Not committed.
- **Not done / not verified:** not installed, not pushed, not tried by the owner. Not seen in the real running window (real title bar, mouse hover, VoiceOver). The toolbar is not merged into the title bar. (README images were refreshed later the same day.)
- **Deleted:** the file-transcription dialog and its Settings row; the Home page model card (and its tests, moved to `test_models_page.py`); `VocabularyPage.offer_learn` and `show_header`; History's own row delegate and refresh button; the sidebar version line; the «المزيد» menu; page-subtitle and other unused strings; the old `grab_screens.py` body (replaced).

## 2026-12-05 - Layout like common meeting apps (local branch `local/ui-layout`, NOT pushed)
**Area:** `saghi/ui/{mainwindow,sidebar,meetings_page,strings}.py`, `saghi/meetings/export.py`, new `dev/test_sidebar_fold.py`, updated `dev/test_gui_smoke.py`, `dev/test_meetings_page.py`. Built on the Models page branch.

- **Owner feedback:** the fixed sidebar ate the room in a small window; buttons and the import percent were clipped; a layout like other meeting apps (daily pages, settings with sections, meeting tabs) reads better.
- **Sidebar:** folds away below 760 px and has a toggle button at any width; window minimum is now 440x420. Order: Home, Meetings, History, then Settings at the foot with Dictation, Text, Models, Dictionary, App inside it.
- **Meeting page:** Summary / Transcript tabs (opens on Summary when minutes exist); export and delete moved into one «المزيد» menu; minutes use plain bullet lines (Qt put RTL list bullets on their own line); an action with an owner and no due date no longer shows «(name، )».
- **Meetings list:** grouped under «اليوم» / «أمس» / date headings; rows show the time.
- **Import:** the percent is in the label, not clipped inside the bar.
- **Deleted:** nothing.

## 2026-12-05 - Models page «النماذج» (branch `claude/models-page-3c5411`, local only, NOT pushed)
**Area:** new `saghi/models.py`, `saghi/ui/models_page.py`, `dev/test_models_page.py`; small edits in `llm.py`, `settings.py`, `meetings/notes.py`, `gguf_engine.py`, sidebar, main window, strings.

- **Page:** sidebar entry «النماذج». Transcription: the `.gguf` files found in the app (Q6_K fast, Q8_0 full, any other file), active one marked; the choice writes the same settings the Home page uses (`gguf_variant` / `gguf_model`). Minutes: Ollama models from `/api/tags` (name, size), recommended one marked, plus an "automatic" row.
- **No freeze:** the Ollama list is fetched on a worker thread, 127.0.0.1 only, 2 s timeout. If Ollama is not running the page shows a plain Arabic hint.
- **Apply on next take:** `GgufEngine.set_model()` swaps the file under the engine lock, so a dictation in progress finishes with the old model and the next take reloads. The Home page's "restart" note can still show after a switch here (cosmetic). PyTorch (developer machines) still needs a restart; the page says so.
- **Settings:** new `minutes_model` (default "" = unchanged behaviour). `notes.default_backend()` uses it when that model is installed, else falls back to `detect()`.
- **Test:** `dev/test_models_page.py` (fake Ollama server, fake model files, 22 checks); fails on the old code (no `saghi.models`). `test_gui_smoke.py` updated for the extra sidebar entry. Full suite (all but the 5 Mac/port tests) passes with the installed app's Python. Installed Saghi.app signature and Info.plist hash identical before and after.
- **Not done:** not installed, not pushed, not tried by the owner; no picker for the LLM beyond Ollama.
- **Deleted:** nothing.
## 2026-12-05 - Light update only re-signs its own bundle (branch `fix/update-bundle-scope`)
**Area:** `saghi/updater.py`, new `dev/test_update_bundle_scope.py`.

- **Bug:** `apply_light` found the bundle to re-stamp and re-sign from `sys.executable`. Dev tests run with the installed app's Python (`mac_session.sh tests`), so `test_new_options.py` (a light update into a scratch folder) re-signed the owner's real Saghi.app ad hoc and set its version to the test value. macOS then refused to start the app and its permissions were lost. Happened once on the owner's Mac; the app was restored with its real identity and version.
- **Fix:** the bundle now comes from the update target's path. A scratch target touches no bundle; the real app's own updates behave as before.
- **Test:** `dev/test_update_bundle_scope.py` fails on the old code (4 checks), passes now. Full suite run with the installed app's Python; app signature and Info.plist checked unchanged before and after.
- **Deleted:** nothing.
## 2026-12-05 - Integration of the five meetings branches (local branch `local/meetings-integration`, NOT pushed)
**Area:** merges of `claude/api-token-3e83ab`, `claude/vocab-learn-abeda3`, `claude/meetings-core-d1ad31`, `claude/live-capture-proto-f626cc`, `claude/llm-minutes-497dc4`, plus fixes on top. The owner asked to keep everything local until they review the version; nothing installed on the owner's Mac.

- **Wired:** Dictionary page in the sidebar («القاموس»); "write minutes" button on a meeting (local model via Ollama, checked by `saghi.minutes`, saved in `meeting_notes`, time links jump to the line, included in Markdown/HTML export); user corrections are the evidence the minutes use.
- **Fix, critical (also on main):** `updater.apply_light` re-signed and re-stamped the bundle derived from the running Python, so `dev/test_*` run with the installed app's Python re-signed the owner's Saghi.app ad hoc and set its version to the test value; the app then would not start. Now the bundle comes from the target package path. Test: `dev/test_update_bundle_scope.py`. The owner's app was restored with its real identity and version. Fixed on main too by PR #23.
- **Fix:** dictation stalled ~5 s when `saghi.db` was locked (approved rules re-read on every transcription). Now a read-only connection with 0.2 s timeout, falling back to `vocabulary.txt`. Test: `dev/test_vocab_integration.py`.
- **Fix:** multi-word vocabulary rules (names like «لوما تك => لومي تك») were ignored; now applied as phrases, longest first, whole words only. 2-to-2 name corrections are now learned (3-to-1 still ignored). Dictionary page refresh no longer leaves old rows painted.
- **Fix:** meeting import cut audio into ~2 s pieces, losing context. Imports now use 12-28 s windows (dictation unchanged). On a real 6.4-min recording: text similarity to a reference rose from 0.73 to ~0.88-0.92, import 11.5 s.
- **Fix:** minutes marked lines with numbers as unclear and copied lines verbatim; now only repetition/latin/unclear flags, and summary items must be short paraphrases. Real trial (E4B, same recording): 33.6 s, 6 summary items, 5 actions, 1 open question, 2 rejected, no invented fact kept.
- **Tests:** 33 of 33 tests pass (Mac clipboard, real-model and two port tests excluded; those passed in an earlier run); installed app checked untouched (signature and Info.plist hash) before and after each run.
- **Not done:** live capture is a standalone prototype, not wired, never tried on a real call; EmbeddingGemma search not built (FTS is enough so far); GGUF output lacks hamza/punctuation compared with the old PyTorch engine.
- **Note:** PRs #18-#22 (opened by the side sessions before the "no push" rule) were closed on the owner's request; the work returns as one squashed, reviewed branch. Their remote branches are kept until then.
- **Before any push:** squash this branch into one commit; earlier local commits had test strings taken from a real recording (replaced since).
- **Deleted:** nothing in the repo; test data only in the session scratch folder.

## 2026-12-05 - LLM + minutes layer with a deterministic fact checker (branch `claude/llm-minutes-497dc4`)
**Area:** new `saghi/llm.py`, `saghi/minutes.py`, `dev/test_minutes.py`, `dev/try_minutes.py`. Pure layer: no UI, no model bundling, not wired into the app yet.

- **llm.py:** `OllamaBackend` (local Ollama API, JSON schema in `format`, temperature 0, `think=false`), `LlamaServerBackend` stub; both refuse any host except `http://127.0.0.1`, and bypass system proxies. `detect()` lists local models and picks the default (E4B-class; the 26B class only on 32 GB+). `unload()` frees the model (keep_alive 0).
- **Finding:** with thinking on, Ollama did not enforce `format` on the Gemma 4 builds tried (free text or empty answer). Sending `think=false` fixes it on all three local models.
- **minutes.py:** `build_minutes(segments, llm, attendees, vocabulary)` and `ask(question, segments, llm)`. The model must cite segment ids; a checker with no model rejects items whose ids do not exist, or whose numbers (digits, Arabic-Indic digits, number words, "3 آلاف"), date words, names (attendees, vocabulary, Latin words) are not in the cited segments, or whose topic overlap is low. Owner/due kept only if in the evidence; decisions without a decisive phrase become «نُوقش ولم يُحسم». Rejected items go to `rejected`, never shown as facts. Long meetings are chunked at ~25 min and merged by dedupe (evidence unioned).
- **Tests:** `dev/test_minutes.py` (37 cases, fake backend, synthetic meeting). Rest of the suite unchanged; `test_gui_apiserver.py` fails on main too on a Mac with a warm engine (unrelated).
- **Trial** (local E4B on the owner's Mac, a real 16-segment meeting, nothing saved): ~70-90 s; kept 22 / rejected 2 in the last run; no invented fact survived. The model often calls plain statements "decisions" and "actions"; the checker softens decisions, but action quality needs better prompting or the 26B model.
- **Next:** wire into the meetings page; consider a second pass to drop non-actions; try 26B on the same transcript.
- **Deleted:** nothing; no stray files.
## 2026-12-05 - Live capture helper prototype (mic + computer's sound, branch `claude/live-capture-proto-f626cc`)
**Area:** `saghi-mac/native/saghi-capture/` (new), `docs/LIVE_CAPTURE.md` (new). Not wired into the app or the build workflow.

- **What:** standalone Swift helper `saghi-capture` (swiftc, no Xcode project): `record --dir DIR` writes `me.wav` (mic, AVAudioEngine, no voice processing) and `them.wav` (Core Audio process tap, macOS 14.4+), 16 kHz mono 16-bit, one clock, silence for gaps, header fsynced every 5 s; JSON lines on stdout (levels, warnings); `devices` lists inputs.
- **Result on the owner's Mac:** 20 s run with a looping system sound: `them.wav` has the sound, both files 20.217 s; `kill -9` keeps the audio; `mic_check.py` works during recording (no exclusive mic grab). No permission prompt appeared.
- **Not tried:** a real Zoom/Meet/Teams call, denied permission behaviour, headset switching. Without headphones the mic also hears the speakers.
- **Next:** wire start/stop from the Meetings page, transcribe both tracks, label me/them, bundle the helper and add usage strings to the app's Info.plist (see `docs/LIVE_CAPTURE.md`).
- **Deleted:** nothing; test recordings were in the session scratch folder only.
## 2026-12-05 - Meetings foundation: store, import, page (branch `claude/meetings-core-d1ad31`)
**Area:** new `saghi/meetings/` (store, importer, export), new `saghi/ui/meetings_page.py`, `saghi/ui/{mainwindow,sidebar,strings,app}.py`, three `dev/test_meetings_*.py`.

- **What:** a "الاجتماعات" page in the sidebar. Import a recording (button or drag and drop), keep an inbox, open a meeting, click a line to correct it (saved as `edited_text`, search index updated), search across all meetings and jump to the line, export Markdown or RTL HTML, delete. Tables `meetings / segments / segments_fts / meeting_notes` are created lazily in `saghi.db`; `history` is untouched.
- **Import:** `afconvert` to 16 kHz mono WAV (soundfile fallback for wav/flac), then the normal `FileJob` path with timestamps, current vocabulary applied. Runs on a QThread; lines wait while a dictation is in progress (engine proxy), and the page refuses to start while one is running. Flags: `repetition` (n-gram loop), `latin`, `number`.
- **Search:** FTS5 trigram over `norm_text` (same normalization as `vocabulary.normalize`, leading ال dropped from longer query words); queries under 3 characters use LIKE.
- **Corrections** call `saghi.vocab_store.learn` only if that module exists (guarded).
- **Tests:** test_meetings_store 24, test_meetings_importer 20 (fake engine, ALAC m4a via afconvert on macOS), test_meetings_page 10; test_gui_smoke updated for the new sidebar entry (121 pass). `test_gui_apiserver` fails on clean origin/main too (engine not "cold"), not caused by this change.
- **Not tested:** a real model transcription of a real meeting; real Voice Memos file; very long files; the page visually (no screenshot review).
- **Known gap:** the transcribe.cpp "repetition retry" is not exposed by the engine, so the `repetition` flag comes only from the n-gram check.
- **Wiring note:** one line added to `ui/app.py` so the page can ask the dictation controller whether it is busy.
- **Next:** merge, then try an import of a short real recording on the owner's Mac.
## 2026-12-05 - Learning dictionary (suggest, then approve) (branch `claude/vocab-learn-abeda3`)
**Area:** `saghi/vocab_store.py` (new), `saghi/vocabulary.py`, `saghi/gguf_engine.py`, `saghi/ui/vocabulary_page.py` (new), `dev/test_vocab_store.py` (new).

- **What:** `learn(before, after)` aligns a correction word by word and records 1-1, 1-2 and 2-1 replacements as suggestions in `vocab_rules` / `vocab_examples` (schema from the shared meetings contract). Punctuation, diacritic, alef/ta-marbuta, و/ال and spacing-only edits are ignored. Nothing is ever auto-approved.
- **Apply:** `approved_vocabulary()` merges approved rules with `vocabulary.txt` (file wins, file never written). `Vocabulary.load_merged()` is the safe entry point: any DB error falls back to `load()`. The GGUF engine (dictation and file jobs) now uses it, and re-reads at each transcription so an approval applies at once. With no approved rules the result equals the old behaviour.
- **Safety:** rules whose heard word is in a built-in list of ~300 common Arabic words carry `common=True`; the page shows a warning. `similar_clusters()` groups near spellings (edit distance 2, same first letter) for a "same word?" hint.
- **Page:** `VocabularyPage` (suggestions by hits with example, approve/archive/delete, approved list, add word) and `offer_learn(parent, before, after)`. NOT wired into the main window: the parent wires it after merge.
- **Tests:** `dev/test_vocab_store.py` (alignment, no-ops, approve then apply, file wins, DB-error fallback, page smoke). Full suite passes except `test_gui_apiserver.py` ("engine state is cold"), which fails identically on the base commit (pre-existing, not looked into) and the Mac-only tests not run here.
- **Next:** parent wires the page into the sidebar and calls `offer_learn` where a user edits a transcript; multi-word rules are stored but not applied (matcher is single-word).
- **Deleted:** nothing.
## 2026-12-05 - Token on the local API (branch `claude/api-token-3e83ab`)
**Area:** `saghi/api.py`, new `saghi/api_token.py`, `saghi/cli.py` (`token`), `PRIVACY.md`, README, `docs/BUILDING.md`, `dev/test_api_token.py`.

- **Why:** the API on 127.0.0.1:17865 had no authentication; any local process or a web page (DNS rebinding / CSRF) could read history or run transcriptions.
- **Change:** every route except `GET /api/health` needs `Authorization: Bearer <token>` (constant-time compare, 401). Token = 32 random bytes, urlsafe base64, created on first use in `<data dir>/api_token` (0600, not the Keychain, so no prompts). Foreign `Host` or any `Origin` header gets 403 (health too). Health now returns only `{"status": "ok"}`. `python -m saghi.cli token [--rotate]`; rotation applies without a restart.
- **Callers:** no in-repo caller needed the token (CI only calls health). `test_gui_apiserver.py` updated for the minimal health body and now also checks 401/200 over the real port. The owner's private meeting-notes script was updated outside the repo.
- **Deleted:** the engine `loading`/`cold`/`ready` state in health and the `_loading` flag behind it (nothing used it).
- **Tests:** new `dev/test_api_token.py` (28 checks); full suite passes except `test_gui_apiserver`, `test_gui_filejob`, `test_single_instance`, `test_e2e_dictation`, `test_dictation_flow`, `test_paste_unit`, not run here because the owner's Saghi was running on the port (and model/clipboard needs).
- **Next:** merge, then in the next release old clients without the token get 401.

## 2026-11-29 - Permissions lost after every install; sign with a stable identity (owner's Mac, branch `fix/stable-signing-identity`)
**Area:** `saghi/bundle_sign.py`, `dev/test_bundle_sign.py`, `docs/BUILDING.md`.

- **Symptom:** Saghi stopped working after another session ran `install_local.sh` at 11:41. The startup log said "This process is not trusted!" and Accessibility + Input Monitoring missing.
- **Cause:** the 2026-11-28 fix re-signs the app ad-hoc after every update. An ad-hoc signature is pinned to the bundle's exact hash, so each re-sign makes every macOS permission stale. So every update loses the permissions, by design.
- **Fix (owner's Mac, done):** signed Saghi.app with the local developer certificate (its designated requirement names the certificate, not a hash), reset Microphone/Accessibility/Input Monitoring, owner re-granted; restart is clean (no permission warnings).
- **Fix (code):** `bundle_sign.resign` now signs with the identity in `<data dir>/signing_identity` when that local file exists (opt-in, never in the repo), and falls back to ad-hoc with a warning if it fails. Without the file nothing changes. The owner's Mac has the file.
- **Tests:** test_bundle_sign gains two cases (identity used; bad identity falls back to ad-hoc); fails on the old code, passes now.
- **Verified after merge (PR #17):** `install_local.sh --restart` installed 0.3.3.17, logged "re-signed with the configured identity", the requirement is certificate-based, and Saghi started with no permission warnings and no re-grant.
- **Deleted:** branch `fix/stable-signing-identity` (local and GitHub).
- **Next:** confirm a real dictation in the log (not done yet when this entry was written). The developer certificate expires yearly; when it is renewed, update `signing_identity` and grant once more.

## 2026-11-29 - Empty or hallucinated takes no longer wipe the clipboard; old pill code removed; tidy-up (cloud + owner's Mac folder, branch `fix/empty-take-no-paste`)
**Area:** `saghi/cleanup.py`, `saghi/ui/dictation.py`, `saghi/ui/indicator.py` (deleted), `dev/test_cleanup.py`, `dev/test_status_ui.py`, `dev/test_empty_result.py` (new), `CLAUDE.md`.

- **Hallucinations:** on near-silent clips the model wrote «(تحذير حرق)» and «@@@فراغ» (seen 2026-11-24, not handled). `clean_transcript` now drops, at every level like tags: tokens starting with `@@`, and bracketed asides whose words are on a short known list (تحذير حرق، موسيقى، تصفيق، ضحك، صمت and English music/applause/laughter/silence). A real aside the user dictates, e.g. «(مثلًا الرياض)», and single-@ emails stay.
- **Empty take bug:** when the text came back empty, `_on_transcribe_finished` still called `paste_text("")` (wiped the clipboard and sent Cmd+V) and saved a blank history row. Now it logs and goes back to idle. The fix above makes empty takes more common, so both go together.
- **Tests:** test_cleanup 26/26 (6 new), new test_empty_result 15 checks (fails on the old code, passes now). Full Linux suite (27 files after the removal): every test passes except test_paste_unit (needs a Mac clipboard, expected).
- **Tidy-up (owner's Mac folder, local only):** removed the leftover `.claude/worktrees/sharp-elion-014219` (identical to main), pruned its worktree entry, deleted the merged local branches `claude/sharp-elion-014219` and `fix/resign-after-update`, cleared `__pycache__` and `.DS_Store`. The merged branch `fix/resign-after-update` still exists on GitHub; delete it there when convenient.
- **Dead code removed (owner's goal: stable and professional, daily use):** `ui/indicator.py` (~900 lines, the old floating pill, unused by the app), `dev/test_pill.py`, `dev/test_indicator_render.py` and their screenshots. `test_status_ui` used to spy on the old pill class while the app runs the notch island; it now spies on the real `NotchIsland` (145 pass) and checks that a click on the resting notch never opens Saghi (the owner's 2026-11-27 decision). The `floating_pill_*` settings stay so old settings.json files still load. Stale "pill" comments updated.
- **CLAUDE.md:** new "stability first" rule and a "Cleaning up" section (delete merged branches and worktrees, delete unused code instead of switching it off, list deletions in STATUS).
- **Next:** owner's yes to push + PR; then try a silent dictation on the Mac (nothing should paste, clipboard kept). Release v0.3.4 when the owner wants.

## 2026-11-28 - Light updates no longer break the app signature (branch `fix/resign-after-update`)
**Area:** `saghi/bundle_sign.py` (new), `saghi/updater.py`, `dev/install_local.sh`, `packaging/install-saghi.command`, `.github/workflows/build-app.yml`, `dev/test_bundle_sign.py`.

- **Cause:** the v0.3.3 light update rewrote `saghi/` and Info.plist inside the ad-hoc signed Saghi.app, so `codesign --verify` failed ("invalid Info.plist"). macOS then silently denied Microphone (silent recordings), Accessibility and Input Monitoring. Re-signing was blocked because `venv/bin/python3.12` is an absolute symlink (made by `python -m venv` in the installer).
- **Fix:** `bundle_sign.resign(app)` makes absolute in-bundle symlinks relative, runs `codesign --force -s -`, then `codesign --verify --strict`, and logs a clear WARNING if it fails. Called after every light update, by `install_local.sh`, and at the end of the installer. CI now fails if the installed app's venv symlink is absolute or the signature does not verify.
- **Tests:** new test_bundle_sign (codesign mocked) passes; test_new_options 116 pass.
- **Next:** merge, release; after the first light update check `codesign --verify --deep --strict` on the owner's Mac. Machines already broken need one `tccutil reset` and re-granting permissions.

## 2026-11-28 - Update rolled back the in-place fixes; one install path, repo tidied (owner's Mac, branch `housekeeping/install-local`)
**Area:** `saghi-mac/dev/install_local.sh`, `CLAUDE.md`, branches and tags.

- **Problem:** the notch/menu-bar fixes were installed in place with the version file kept at 0.3.2, so at 10:05 the app's updater installed GitHub's 0.3.3 over them (0.3.3 is older than main: PR #13 was merged after it).
- **Fix:** new `dev/install_local.sh` installs only `origin/main` and stamps the version `<last release>.<commits since>` (now 0.3.3.8). That sorts above the last release and below the next one, so an older release can never be offered again, and the next real release replaces it normally. Installed and restarted; installed `saghi/` equals main. **All in-place installs go through this script from now on.**
- **Tidy-up:** unmerged branches kept as tags `archive/notch-ui`, `archive/gguf-engine-v2`, `archive/idle-unload`, `archive/dock-reopen-shows-window`; every branch except `main` deleted (local and GitHub); the extra worktrees (release folder, two `.claude/worktrees`) removed. Old backups, patches, old installers and the stale untracked `_version.py` moved to an archive folder outside the repo.
- **Seen, not caused here:** the log says Input Monitoring is missing (also at 10:06 before this change); the shortcut may need it granted again.
- **Next:** next release (v0.3.4) from main when the owner wants.

## 2026-11-27 - Menu-bar waveform moves while recording; notch stays closed (owner's Mac, branch `notch-idle-passthrough`)
**Area:** `saghi/ui/notch.py`, `saghi/ui/tray.py`, `dev/test_notch.py`, `dev/test_status_ui.py`, `README.md`.

- **Owner's decision:** the notch must never open Saghi's window, and dictation should show in the existing menu-bar waveform icon instead of the notch. No new icon, no other changes.
- **Change:** `notch._ISLAND_OPENS = False`: the island keeps its states (the controller reads them for the status) but never opens or draws. The tray's recording state uses the same `waveform` glyph cycling levels (0.45, 0.7, 1.0, 0.7) instead of the red `mic.fill`; processing and the rest are unchanged. A click on the notch never emits `open_requested`.
- **Tests:** test_notch 45, test_status_ui 145, test_gui_smoke 120, test_sf_symbols 177 pass.
- **Installed in place** on the owner's Mac (only `ui/notch.py` and `ui/tray.py` copied into the installed bundle, version file kept; backup in `~/.saghi-work/`). Not re-signed, so permissions stay. Owner dictated and confirmed the icon moves.
- **Next:** release (owner's decision) so the in-app updater does not bring back the old notch.

## 2026-11-27 - Idle notch lets the mouse through (owner's Mac, branch `notch-idle-passthrough`)
**Area:** `saghi/ui/notch.py`, `dev/test_notch.py`, `README.md`.

- **Problem:** while idle the island still sat over the notch with an input mask the size of the notch, so it caught hover and clicks there. Another notch app (the owner was trying one with a "Dynamic Island" card) could not be opened.
- **Fix:** once the island is closed and its springs have settled it goes *dormant*: `NSWindow.ignoresMouseEvents = YES`, an empty input mask, and nothing painted. Any `show_*` call wakes it at once (mouse back on, same open animation). Recording, processing and error behave as before. A click while dormant never emits `open_requested`. The idle hover "grow" hint is gone with it.
- **What replaces "click the notch to open Saghi":** the menu-bar icon's «فتح إعدادات صاغي» (already there). Clicking the open notch (error state) still opens the window. README updated (it also still said "no menu-bar icon").
- **Proof on the owner's Mac** (repo code run with the installed app's Python, installed Saghi stopped meanwhile): accessibility hit-test at the notch centre (735, 8) after a synthetic hover. Before: the element is Saghi's window. After: the frontmost app's menu bar / window (Claude, TextEdit). Dictation (simulated Left Control tap): hit-test returns Saghi's window while recording and processing, the screenshot shows the open notch with the dots; after Esc or after the text is pasted it returns TextEdit again. Not proven: that the other notch app's card opens. Control run with Saghi fully quit: the same hover and click at the notch made no window of that app appear either, so its notch feature was not active (or does not react to synthetic events) at test time. The owner needs to try it by hand once.
- **Tests:** test_notch 43 (8 new), test_status_ui 145, test_pill 158, test_new_options 116 pass.
- Not merged, not released, not installed: the installed app still runs `main`.

## 2026-11-27 - freeze on stopping a recording + menu-bar icon back (owner's Mac, branch `fix/menubar-icon-and-stop-freeze`)
**Area:** `saghi/recorder.py`, `saghi/ui/app.py`, `saghi/ui/tray.py`, `saghi/login_item.py`, `packaging/launcher/`, `packaging/install-saghi.command`, `.github/workflows/build-app.yml`, `dev/test_recorder_stop_timeout.py`, `dev/test_new_options.py`.

- **Freeze:** the app hung for good after a dictation (2026-11-26 and 2026-11-27). The watchdog stacks show the UI thread in `Recorder._stop_stream` -> `stream.stop()` -> `Pa_StopStream` -> CoreAudio `AudioOutputUnitStop`, waiting on a CoreAudio mutex. Fix: the stream is stopped and closed on a helper thread; the UI thread waits at most 1.5 s and then carries on with the audio it already has. The stuck stream stays counted as open until its thread ends, so a device refresh never terminates PortAudio under it. New test `test_recorder_stop_timeout.py` (9 checks, fake streams).
- **Menu-bar icon:** removed with the notch UI (#6); the owner wants it back and no Dock icon. `SaghiTray` is created again in `build()`. Resting glyph is now `waveform` (was `mic`). The tray opens the window through the app's show function (brings the app forward). The update notice stays the dialog only (`connect_updates(notify=False)`). Dock icon stays hidden (Accessory policy, unchanged).
- **Why the icon was hidden, and the fix:** macOS 27 hides a status item whose process is not a real app. Saghi.app's executable was a bash script that `exec`s `venv/bin/python3.12`, so the process was a bare python3.12; macOS never listed Saghi under System Settings > Menu Bar > Allow in the Menu Bar and drew nothing (the tray geometry logged `QRect(0, 956, 23, 0)`). A bare QSystemTrayIcon from a terminal was hidden the same way. Fix: `packaging/launcher/saghi_launcher.c`, a native executable that runs Python inside Saghi.app's own process (PyConfig with the venv's interpreter path, `-m saghi.ui.app`). CI compiles it (`Saghi-Mac-Portable/Saghi-launcher`), the installer copies it to `Contents/MacOS/Saghi` (shell script stays as fallback), and the LaunchAgent now starts `Contents/MacOS/Saghi` instead of bare python (`login_item.native_launcher`). On the owner's Mac: icon visible at x=1060 (screenshot), also when started through launchd. A spawn-and-wait launcher was tried first and did not help. Not the menu-bar hider app.
- **Permissions:** each ad-hoc re-sign gives the app a new identity, so Accessibility (hotkey + auto-paste) and possibly Microphone must be granted again. Removing and re-adding the row did not take; what worked: `tccutil reset Accessibility io.github.alpha2xyz.saghi-mac`, relaunch, the owner switched Saghi on in the prompt, relaunch again -> no "not trusted" warning. Input Monitoring (the shortcut's listen-only event tap) and Microphone were stale the same way: `tccutil reset ListenEvent|Microphone io.github.alpha2xyz.saghi-mac`. Saghi never asked for Input Monitoring itself (it only worked because an older copy had it), so `app._request_input_monitoring()` now calls `CGRequestListenEventAccess()` on start-up when it is missing. After that a simulated Left Control hold started a recording. Do not re-sign the owner's app again without need.
- **Menu (owner's ask, same day):** status line, hotkey hint, «فتح إعدادات صاغي», «إنهاء». Removed: engine line, «إظهار التبويب العائم دائمًا», «تفعيل الإملاء», «التحقق من التحديثات…» (updates keep their own dialog). A click on the icon only opens the menu. The window used to open on every app activation (the icon click activates the app); now it opens only on the "reopen" Apple event (Saghi.app opened again), registered 0.5 s after start because AppKit replaces handlers set before launch finishes. Verified: second `open` logs "Saghi.app opened again".
- **Existing installs** get the native launcher only with a full install of the next release (light updates replace `app/saghi` only).
- **Tests:** test_new_options 116, test_recorder_stop_timeout 9, test_mic_devices 54, test_gui_smoke 120, test_status_ui 145, test_tap_toggle 31, test_hotkey_custom 142 pass. test_gui_apiserver fails the same way on `main` while the installed app holds the API port (not from this change).
- **Installed in place:** this diff patched onto the installed 0.3.2 bundle (which also carries the unmerged punctuation and quit commits from `claude/both-models`); backup in `~/.saghi-work/` outside the repo. Bundle re-signed ad-hoc (its Info.plist had been edited by the updater, leaving the signature invalid); re-signing may reset the Microphone/Accessibility permissions, so check the next dictation.
- **Merged** as PR #11 on 2026-11-27 after the owner's dictation test (log: 3.08 s captured, peak 0.26, transcribed in 0.6 s). Dry-run build on `main` (publish off) passed, including the new launcher step and the Mach-O check in the install smoke test. Nothing published; v0.3.2 is still the latest release.
- **Punctuation + quit fixes** from `claude/both-models` reached `main` via PR #12 (cherry-picked, merged 2026-11-27). `main` now equals the owner's installed app code; `claude/both-models` deleted (local + remote). Next: release 0.3.3 (owner's decision) so other installs get the native launcher with a full install.
- **v0.3.3 published** 2026-11-27 on the owner's yes (build run 45913025191 from `main` e2e99db, marked Latest): full bundle in 3 parts, light update zip, installer, SHA256SUMS. Install smoke test in that run checked the native launcher. The in-app updater will offer 0.3.3 as a light update (code only); the menu-bar icon needs the native launcher, which comes with a full install.

## 2026-11-25 - Update installed but never loaded: quit was cancelled (owner's Mac, branch `claude/both-models`)
**Area:** `saghi/ui/app.py` (`_quit`, `main`), `dev/test_update_restart.py`.

- Owner's report: the app offered an update; pressing update/restart (several times) and quitting changed nothing.
- Log + `sample` of the live process: the light update to 0.3.2 installed twice, "Quitting Saghi" was logged, but the main Qt loop kept running; the 20:33 process never ended, so the new code never loaded and every reopen just showed the old window.
- Cause: `_quit()` used `QApplication.quit()`, which in Qt 6 first asks every window (and macOS) to close; one refusal silently cancels it. Fix: `app.exit(0)`, plus a 5 s daemon timer after `exec()` returns that hard-exits, so the relaunch (which waits for the PID to end) always fires.
- Why an update was offered at all: the in-place punctuation install had no `_version.py` (source tree), so the app reported 0.0.0. The update then overwrote the punctuation fix with plain 0.3.2. **In-place installs must keep the installed `_version.py`** (rsync with `--exclude=_version.py`).
- Tests: new `test_update_restart` (fails before the fix with exit 99, passes after), `test_gui_apiserver` 6/6, `test_finish_dictation` 14/14.
- Installed in place again (repo code incl. punctuation fix, version file kept at 0.3.2; backup `Resources/app/saghi.before-quitfix`), old process stopped, Saghi reopened. Owner still to confirm the quit button now closes the app.

## 2026-11-24 - Auto full stop + space after each dictation (owner's Mac, branch `claude/both-models`)
**Area:** `saghi/cleanup.py` (`finish_dictation`), `saghi/ui/dictation.py`, `dev/test_finish_dictation.py`.

- Owner's report: no full stop at the end of a take, and the next take glues onto the previous one, so speaking sentence by sentence was slow.
- Fix: before pasting a live dictation, Saghi adds «.» when the take ends without punctuation («؟» when it opens with a question word such as هل/كيف/وش/ليش; "?" for English), then one trailing space. History keeps the text without the extra space. File jobs are unchanged.
- Tests: test_finish_dictation 14/14, test_cleanup 20/20.
- Owner's decision: the owner's name and other words NOT added to `vocabulary.txt` for now. The ط/ظ/ض/ص mix-ups come from the model; later option is the OpenRouter text polish.
- 2026-11-25: copied in place into the owner's installed Saghi.app (backup in `~/.saghi-work/backup-before-punct-2026-11-25/`), re-signed ad-hoc, restarted; app runs. Owner wants to batch more changes before the next release. Not yet tried by voice.

## 2026-11-24 - § key crash + «آآ» left in the text (owner's Mac, branch `claude/both-models`)
**Area:** `saghi/hotkey.py`, `saghi/cleanup.py`, `dev/test_cleanup.py`.

- **Crash:** choosing the key left of 1 (vk:10) as the shortcut quit Saghi; reopening worked. Three crash reports (SIGTRAP, `dispatch_assert_queue` in `TSMGetInputSourceProperty`): pynput's listener thread reads the keyboard layout when it starts, and recent macOS kills the app when that runs off the main thread. It hit when the listener restarted from `set_combo` (modifier-only -> key combo). Fix: `_listener_class` reads the layout on the caller's (main) thread and gives it to the listener. Hotkey tests pass; a start/switch/stop cycle runs clean. The crash itself is not reproducible on demand, so the owner must confirm by setting the § key again.
- **Fillers:** the GGUF model writes the short «آآ» (2 letters), which the 3+ rule missed, and leaves «فـ» before it. Cleanup now drops «آآ»/«آآه» and glues a lone «فـ»/«وـ» onto the next word. 20/20 cleanup tests.
- Also seen in history: «(تحذير حرق)» and «@@@فراغ» on near-silent clips (model hallucination, not handled yet).
- Ships as 0.3.2 (0.3.1 was already published on 2026-11-24 09:37 UTC).

## 2026-11-24 - v0.3.0 published and verified

- Released v0.3.0 (publish run on main). Assets: installer, light update zip, bundle parts (2.02 GB total), SHA256SUMS.
- The updater (`updater.check('0.2.1')`) sees v0.3.0.
- Fresh install on the owner's Mac from the release: app version 0.3.0, engine gguf, installed size 2.4 GB, no PyTorch model. A generated Arabic sentence transcribed correctly.
- Next: owner tries real dictation by voice; watch for first-run feedback.

## 2026-11-24 — v0.3.0: Saghi Fast ships in the release (branch `claude/release-0.3.0`, from `main` 3e71352)
**Area:** `.github/workflows/build-app.yml`, `packaging/` (build_bundle, installer), `dev/requirements-arm64.txt`, `saghi/engines.py`, `settings.py`, `ui/home_page.py`, notices, docs.

**Owner's decision (2026-11-24):** Fast only. The PyTorch model (3.8 GB) and the torch stack are no longer shipped.

**Built:** the workflow compiles transcribe.cpp (`adfc50210a3f026a655a3e19937d90ef2bf0728c`, deployment target 13.0, static, Metal embedded; fails if anything outside `/usr/lib` and `/System/Library` is linked), fetches the Q6_K `.gguf` from Hugging Face at a pinned revision and sha256 (Apache 2.0, LICENSE/NOTICE shipped beside it), and bundles both as `Resources/bin/transcribe-cli` and `Resources/model-gguf/`. New `publish` input (default off) so a build can be tested without releasing. Default engine is `gguf`; a saved `pytorch` setting runs GGUF when no PyTorch model folder exists (so 0.2.x installs keep working after the update); the Full row is hidden then. The requirements lost torch, transformers, librosa and friends (hash changes, so 0.2.x updates through the full installer, which also deletes the old `model/` and recreates the venv if torch is in it).

**Verified:** CI dry run (publish off) green: bundle built, installer smoke test, `find_cli`/`find_model` resolve, torch absent, API health ok. Download is 2.02 GB (two parts), was 3.6 GB. Locally: tests pass in a torch-less venv (460 MB; test_gui_smoke, status_ui, new_options, home_page, gguf_engine, notch, apiserver, segmentation, cleanup); the freshly built binary transcribed a spoken Arabic sentence on Metal in 5.6 s cold.

**Not done / next:** the CI runner has no Arabic voice, so no transcription check ran there (fixed the voice match, may still skip). Release (publish on), then verify the in-app updater and a fresh install on the owner's Mac. The owner's Mac still runs from the repo source and has the trial install: reinstall or restore the LaunchAgent before the updater check.

## 2026-11-24 — 0.3.1 prepared: two GGUF models + Dock fix (owner's Mac, branch `claude/both-models`)
**Area:** `saghi/ui/app.py`, `settings.py`, `gguf_engine.py`, `engines.py`, `ui/home_page.py`, `ui/strings.py`, packaging, workflow, docs.

**Owner's reports and decisions:**
- "No text" was no real key press reaching Saghi after the shortcut changed to ctrl+cmd; a synthetic ctrl+cmd hold recorded and transcribed fine.
- Dock icon did nothing: when Saghi is started from Saghi.app, re-opening it re-activates the running process instead of starting a second copy, so `single_instance` never fired. Fix: `_install_reopen_handler` shows the window on `applicationStateChanged(Active)`, but only while dictation is idle and NSApp is really active (Qt reported "active" once when the notch island appeared mid-dictation, which popped the window and would have stolen the paste).
- Owner wants the model choice back. A first try shipped PyTorch beside GGUF (bundle ~6.3 GB; its dry-run build failed); reverted. Owner chose instead: «صاغي السريع» = Q6_K (default), «صاغي الكامل» = Q8_0, both GGUF via transcribe-cli, no torch (the 2026-11-18 measurements show every quant matching or beating PyTorch WER). New setting `gguf_variant`; a saved engine "pytorch" without the PyTorch folder runs Full; choosing a model clears an old explicit `gguf_model` path.

**Verified:** dry-run workflow (publish off) passed, bundle 4.3 GB. On the owner's Mac the installed 0.3.0 bundle was updated in place (new `saghi/`, Q8_0 cloned into `model-gguf/`, version 0.3.1, re-signed ad-hoc; backup in `~/.saghi-work/backup-before-0.3.1/`): Home page shows both models; dictation on Q8_0 and on Q6_K transcribes; two dictations with Finder in front left Finder in front; re-opening Saghi.app shows the window. Tests: test_gguf_engine 59, test_home_page 49, test_new_options 114, test_gui_smoke 123, test_status_ui 161 pass.

**Next:** owner's yes, then merge and publish 0.3.1 (workflow with publish on). Branch `claude/dock-reopen-shows-window` is superseded by this one.

## 2026-11-23 — notch UI redesign (owner's Mac, branch `claude/notch-ui`, from `claude/gguf-engine-v2` + `claude/idle-unload`)
**Area:** `saghi/ui/notch.py` (new), `ui/dictation.py`, `hotkey.py`, `ui/sounds.py` + `ui/assets/sounds/`, `ui/mainwindow.py`, `ui/home_page.py` (new), `ui/settings_page.py`, `ui/app.py`, `history.py`.

**Built (owner's request: Saghi lives in the notch, one key, a simple Apple-style window):**
- Notch island replaces the floating pill: one black shape fused to the hardware notch (size read from NSScreen; 179x32 pt on the owner's MacBook Air), opens with a spring, shows level dots that scroll left (one slot per 0.2 s; silence stays flat, height = real mic level only), then a shimmering "processing" label; closes back into the notch. Click it to open the window. Macs without a notch: the island only appears while active.
- Hotkey: tap (< 0.35 s) starts and the next press stops; or hold to talk; Esc discards (setting `tap_to_toggle`, default on).
- Sounds: Saghi's own synthesized tones (`dev/make_sounds.py`): start, stop, discard, error.
- Window: Home (time saved / words / time spoken, how to use, model choice «صاغي السريع» GGUF / «صاغي الكامل» PyTorch with restart), Configuration, History. No tray icon, no Dock icon; the app starts quietly (window only on first launch).
- Rule change: the old pill's "nothing moves in silence" contract is replaced by "the dots scroll as a clock but never grow without sound" (test_indicator_render still covers the old pill class, which stays in the repo unused).

**Verified live on the owner's Mac (branch run from source):** island pinned over the notch; tap -> Arabic sentence transcribed and pasted; Esc discarded (nothing pasted); clicking the notch opened the window; all three pages render. Tests: test_notch 35, test_tap_toggle 31, test_hotkey_logic 46, test_status_ui 161, test_gui_smoke 110, test_new_options 125, test_home_page 33 pass.

**Round 2 (same day, owner's notes):** any 1-2 key shortcut via a recorder in Settings (single key like § is kept from typing via pynput darwin_intercept; verified live: § started/stopped dictation and no § was typed); macOS-style rounded buttons and fields; Settings split into Dictation / Text / App sub-pages in an animated sidebar sub-menu; pages fade in; Home stats count up; model rows show time per minute of speech (GGUF ~3 s, PyTorch ~12 s, from the 20.8 min file-job measurements); blue "local" chip and a green ready dot (cold now reads "ready").

**Not done / next:** owner reviews by using it; Dock-less window focus and the restart button not tried live; history page buttons still old-style; release needs the GGUF branch's bundling work (transcribe-cli + model asset). Running from source rewrote the login LaunchAgent's PYTHONPATH to the repo; restore it to the bundle's `Resources/app` (or reinstall) when the trial ends.

## 2026-11-18 (later) — GGUF one-week trial on the owner's Mac (branch `claude/gguf-engine-v2`)
**Installed for the trial:** the branch's changed files copied into the installed v0.2.1 bundle (`Resources/app/saghi/`), `transcribe-cli` (transcribe.cpp `adfc502`) into `Resources/bin/`, settings `"engine": "gguf"` with `gguf_model` pointing at the local Q6_K file; bundle re-signed ad-hoc. Backup of the old code and settings in `~/.saghi-work/backup-before-gguf-trial/` (outside the repo). `_version.py` left at 0.2.1.

**Verified live:** API health reports `stack: gguf, device: metal`; Arabic clips transcribe through the running app: first call 5.6 s (cold start: Metal and the model file paging in), then 0.25-0.5 s per 6-11 s clip. Whole app footprint 196 MB (was 9.3 GB with the PyTorch model loaded).

**Mic verified live:** after the re-sign the owner ran `tccutil reset Microphone io.github.alpha2xyz.saghi-mac` and allowed the prompt; dictation works (log: 8.71 s captured, peak 0.20, transcribed in 0.3 s). Owner's first impression: "very fast", about 90% accurate on their own dictation.

**Roll back:** quit Saghi, copy the backup `app/` over `Resources/app/`, restore `settings.json` (or set `"engine": "pytorch"`), re-sign ad-hoc.

**Next:** owner uses it for a week (to 2026-11-25). If no difference is noticed: release with Q6_K bundled as the only engine (option 1 in the owner's page).

## 2026-11-18 — GGUF engine (owner's Mac, branch `claude/gguf-engine-v2`, from `main`)
**Area:** `saghi/gguf_engine.py`, `saghi/engines.py`, `saghi/vocabulary.py`, the `engine` / `gguf_model` settings, `dev/test_gguf_engine.py`, `dev/bench_gguf.py`. Full results: `docs/GGUF_RESULTS.md`.

**Built:** an opt-in second engine: the same Cohere Arabic model as GGUF on transcribe.cpp (subprocess, no torch). Long audio is split exactly like the PyTorch path (cut points checked identical). `<hesitation>` stripped; chunks stopped by transcribe.cpp's repetition guard keep their text and are retried once as two halves. Default engine stays PyTorch (`"engine": "gguf"` in settings.json, `SAGHI_ENGINE=gguf` or `cli.py --engine gguf` to try it).

**Measured (Q8/Q6/Q5/Q4):** every quant matches or beats PyTorch WER (SADA 31.7% → 26.7-31.7%, MSA 4.3%, synthetic 8.3%); the 90 s clip is complete (242 words, no loop); real set within 0.8-2.5% of PyTorch's text; a 20.8 min file in 27-45 s (PyTorch 302 s) with no loop. Memory: file size + ~0.25 GB (Q4 ~1.8 GB) vs PyTorch 9-21 GB. Custom vocabulary: transcribe.cpp ignores `--vocabulary` for this model, so it is a post-correction; it changed no WER and made one wrong change (a brand name that is also a common word).

**Recommendation:** Q6_K (1.97 GB, ~2.2 GB in memory) as the GGUF default: on long real speech through the app's file-job path it tracks PyTorch like Q8_0 (4.2% on clean speech), Q4_K_M drifts twice as far (7.6%). File jobs with GGUF: 74 s vs PyTorch 242 s for 20.8 min (one process per segment; batching per read block would speed it up).

**Tests:** `test_gguf_engine.py` (40 checks + optional real run), test_cleanup, test_segmentation, test_new_options pass.

**Not done / next:** the GUI was not launched with GGUF (GUI smoke/status tests pass). transcribe-cli and the .gguf are not bundled in the app yet (needs the build workflow to compile transcribe.cpp and a release asset for the model; owner's yes). No UI switch yet. `claude/idle-unload` (local, unmerged) also edits `engine.py`/`app.py`; merge it before or after this and re-run the tests (the GGUF engine holds no model, so idle unload does not apply to it).

## 2026-11-17 — idle model unload (owner's Mac, branch `claude/idle-unload`)
**Found:** Saghi sat idle holding a 10 GB footprint (model loaded once, never freed), which pushed the owner's 32 GB Mac into 11.6 GB compressed memory and 3.7 GB swap.

**Fix:** `SaghiEngine` now unloads the model after 600 s with no transcription (`idle_unload_s`, env `SAGHI_IDLE_UNLOAD_S` overrides; one daemon timer, re-checks `last_used` under the engine lock, so long file jobs are not cut). The next dictation reloads it lazily. `EngineStatusBridge` goes back to "cold" after an unload. New test `dev/test_idle_unload.py` (17 checks); test_status_ui (161) and test_gui_smoke (112) pass.

**Measured with the real model on mps:** footprint 9.3 GB loaded -> 0.9 GB after the idle unload; reload took 3.4 s and transcribed again. **Next:** merge, release, install on the owner's Mac.

## 2026-11-02 (later) — model comparison + long-audio cut-off fix (same branch)
**Compared** Saghi's Cohere model with Whisper large-v3-turbo (mlx) and Nemotron 3.5 Transcribe on the same 6 Arabic clips (4 short read sentences with a known text, 2 real voice notes). Word error rate on the read sentences: Cohere 8%, Whisper 15%, Nemotron 17%. Cohere was also fastest (9.5 s for all six after a 3.4 s load) and clearest on the voice notes. Decision input: no need to add another model for quality.

**Bug found and fixed:** audio over ~35 s lost everything after the first clip. The processor returns one string per 35 s clip and `_infer_array` kept only `text[0]`. Now it joins them. Verified on a 65 s clip: full text returned. This hit long dictations too (same path via `transcribe_array`).

## 2026-11-02 — Mac session (owner's Mac, branch `claude/single-instance-slim`)
**Found:** two full Saghi copies running after boot (login LaunchAgent + a manual open 17 s later; no single-instance guard). Installed app is 6.2 GB: model 3.8 GB, venv 2.3 GB, of which PySide6 is 1.2 GB. The engine is Cohere transcribe-arabic, not Whisper.

**Fix 1, one copy only:** `saghi/ui/single_instance.py` (QLocalServer named from the data dir). A second launch asks the first to show its window and exits. Verified with two real `saghi.ui.app` processes: the second exited in 0.3 s and the first logged the show request. New test `dev/test_single_instance.py`.

**Fix 2, smaller:** `pyside6` -> `pyside6_essentials` in `dev/requirements-arm64.txt` (Saghi uses only QtCore/Gui/Widgets/Network; Addons is 885 MB). The installer removes the old full PySide6 from an existing venv before installing. Checked on an APFS clone of the installed venv: 2.3 GB -> 1.4 GB; test_single_instance, test_gui_smoke (112), test_status_ui (161), test_pill (158) pass; real model transcribed an Arabic sample through the GUI worker and the CLI. (test_gui_filejob's chunk-count check needs a 23 s WAV; the sample was shorter.)

**Not removed:** librosa/numba/scipy/sklearn (~320 MB). The model's own bundled code imports librosa at load time.

**Done:** merged (PR #5) and released as **v0.2.1** (download 3.96 GB -> 3.63 GB). **Verified live 2026-11-03 on the owner's Mac:** updated to 0.2.1 in-app; app 6.2 GB -> 5.4 GB (venv 1.4 GB, Essentials only); one process; launching the bundle again logged "already running" and exited; dictations transcribe (1.4-1.9 s). **Next:** optional: try an int8/fp16 model to cut the 3.8 GB (quality check first).

## 2026-10-29 — Mac session (owner's MacBook Air, branch `claude/mac-mic-only`)
**Solved:** "Saghi never works". Since the 2026-10-12 14:23 code copy into the unsigned `Saghi.app`, every mic (built-in included) gave bit-exact silence inside the app while the same mic gave real audio to a terminal Python: the macOS Microphone grant was stale. Plus the saved mic was the owner's iPhone (Continuity), slow and silent.

**Fix:** commit `0856b68`: the built-in mic is the default; iPhone/iPad mics are hidden and never auto-chosen; a silent non-built-in mic clears the setting so the next try uses the built-in mic; silence on the built-in mic shows a clear permission message. Installed into `Saghi.app`, bundle ad-hoc signed (`codesign --force --deep -s -`), then the owner ran `tccutil reset Microphone io.github.alpha2xyz.saghi-mac` and allowed the prompt. **Verified live:** peak 0.18, text out in 0.5 s.

**Lesson:** after copying code into the bundle, re-sign it ad-hoc and reset the Microphone grant, or audio is silent.

**Tests:** test_mic_devices (54), test_status_ui (161) and the other GUI tests pass. Not run: test_e2e_dictation (quiet room).

**Next:** merge to main (owner's yes); Continuity mics with a custom name (no "iPhone" in it) are not hidden by name yet; make the release build sign ad-hoc so this does not repeat.

## 2026-10-12 — Mac session (owner's MacBook Air, macOS 27.0.1, branch `claude/elegant-germain-dec7cb`, on top of `claude/friendly-planck-ygkqn4`)
**Solved:** the pre-existing `dev/test_sf_symbols.py` failure ("a symbol AppKit does not know is drawn by the fallback"). The test was wrong, not `saghi/ui/sf_symbols.py`, and not macOS 27.

**Cause:** section 3 set `sys.platform` back to the real `darwin` between its fake-AppKit blocks. On a Mac with pyobjc, the drawn reference `ref` (used by 3f-3j) was therefore rendered by the real AppKit (Apple's filled hourglass), while the value under test was the pure-Python drawing. 3k ("never native off macOS") and the check after it would have failed next for the same reason. It only ever passed on Linux / without pyobjc. Checked: the real native hourglass on macOS 27 renders correctly (29x44 glyph, centred, coloured).

**Fix (test only):** the whole test now runs as `linux`; `fake_macos()` still switches to `darwin` inside each fake block. Result: `ALL PASSED (177 checks)` with the installed app's Python.

**Separate small cleanup in `sf_symbols.py`:** `_cg_image` imports Quartz so pyobjc 12 returns a real `CGImageRef` instead of a raw `objc.PyObjCPointer` (deprecated, printed an `ObjCPointerWarning` on every native icon render). Same pixels; warning gone.

**Other tests (installed app's Python):** all `dev/test_*.py` pass, except: `test_e2e_dictation.py` not run (needs speakers + quiet room, see below); `test_dictation_flow.py` and `test_gui_filejob.py` skip without a model path (as before); `test_gui_apiserver.py` fails its last check ("port 17865 is released after quitting") while the installed Saghi app is running, because the app holds that fixed port. With Saghi quit it passes (6 checks).

**Next:** the open items of the entry below still stand (quiet-room e2e run, release v0.2.1, "opening mic" hint).

## 2026-10-12 — Mac session (owner's MacBook Air, branch `claude/friendly-planck-ygkqn4`)
**Solved:** "since v0.2.0 no text, pill stops at 0:03, flat waveform". Not a permission problem and not the model.

**What was checked (installed v0.2.0's Python and model, branch code):**
- `dev/mic_check.py`: built-in mic OK (peak 0.27). Per device: "MacBook Air Microphone" OK, "Samsung USB C Earphones" OK, **"iPhone Microphone" = bit-exact silence** (peak 0.0).
- `saghi.cli transcribe` on a `say -v Majed` WAV: correct Arabic in 0.72 s (model load 8.8 s, MPS). The model is fine.
- App from the terminal + `saghi.log`: Settings had `"microphone": "iPhone Microphone"`. Every hold from it came back as pure silence ("تعذر الوصول إلى الميكروفون"). The watchdog caught a **5 s UI freeze inside the mic open/stop** on the iPhone mic.
- Timing per mic (open): Samsung 0.10 s, default 0.08 s, **iPhone 1.2-10.1 s** ("Audio Hardware Not Running"), then silence.
- The chosen mic is the owner's iPhone (Continuity mic). It sends silence while the iPhone is plugged into the Mac by cable; it works once the cable is out (owner confirmed).
- Separate bug: the Samsung earphones plugged in after Saghi started never appeared. PortAudio reads the device list once at `import sounddevice`.
- v0.1.1 worked because it used the default mic (owner confirmed). Nothing in 0.2.0 writes the mic setting on its own; a scroll-wheel theory was tested and ruled out (the macOS style ignores wheel on combos).

**Root cause:** the chosen mic (iPhone Continuity) opened slowly on the UI thread, freezing the whole app (pill stuck mid-count, flat wave), then delivered silence, which the app reported as a permission problem. Plus: hot-plugged mics were invisible.

**Fixes (commits `bcbcc2d`, `5894ade`):**
- `recorder.refresh_devices()` re-reads the device list (~3 ms) before every recording and whenever the Settings mic list is shown or opened; never while a stream is open.
- The mic opens on a helper thread; the UI waits at most 0.25 s, so a slow mic can no longer freeze the app. Release/Esc during a slow open are handled.
- A silent chosen mic is named in the pill («iPhone Microphone» لا يرسل صوتًا); an unplugged saved mic stays listed as "(غير متصل)".

**Verified live by the owner:** Samsung shows up after re-plugging and dictates (log: peak 0.17, text out); the iPhone mic opens in 4.3 s / 2.6 s with no freeze, the silent case shows the named message, and the iPhone mic dictates once the iPhone's cable is out.

**Tests:** new `dev/test_mic_devices.py` (39 checks, fake PortAudio: hot-plug, refresh guard, Settings list, error text, slow mic). New `dev/test_e2e_dictation.py` (real hotkey state machine -> real Recorder on a real mic -> real model -> text, with the Mac voice through the speakers). It ran end to end on the owner's Mac (mic heard the voice, model loaded and returned text, history and clipboard filled) but the transcript was wrong because the speakers were at 6% in a loud room (room rms 0.02-0.05). The test now checks volume >= 50% and room noise first and prints "SKIPPED (ROOM/VOLUME)" (exit 0) when that is the problem, so red always means a Saghi fault. Recorder also counts a stream as open from before the (slow) open, so a Settings refresh can never reset PortAudio mid-open. **Not yet passed in a quiet room** -- owner asked to run it later. All other `dev/test_*.py` pass on the Mac except `test_sf_symbols.py`, which already fails on unchanged code (not related).

**Installed on the owner's Mac (14:23):** the branch code (`283ec02`) was copied into `~/Applications/Saghi.app/Contents/Resources/app/saghi/` (requirements unchanged, same sha256; model and venv untouched) and the old 0.2.0 code removed (recoverable from tag `v0.2.0`). `_version.py` still says 0.2.0 on purpose, so the in-app updater will still offer the real v0.2.1. Installed app started cleanly. The owner will test it over the next two days.

**Merged to main (2026-10-12):** PR #3, merge commit `f7675eb`. Tests re-run on main: mic, smoke and status tests pass; `check-repo.sh --public` OK. No release yet: v0.2.1 still needs the owner's yes.

**Next:**
- Owner's report from two days of real use.
- Run `dev/test_e2e_dictation.py` once with the volume at 50%+ in a quiet room.
- Release v0.2.1 (run the build workflow) so the installed app gets the fixes. Until then the installed 0.2.0 still freezes on a slow mic: choose Samsung or the default mic in Settings.
- Look at the pre-existing `test_sf_symbols.py` failure.
- Speech said while a slow mic is still opening (iPhone: 1-10 s) is lost; an option is a short "opening mic" hint in the pill.

## 2026-10-12 — cloud session (branch `claude/friendly-planck-ygkqn4`)
**Open problem:** since v0.2.0 dictation gives no text. The pill stops at 0:03 and the waveform is flat. v0.1.1 worked on the owner's Mac.
**Suspects, in order:**
1. Microphone permission lost on reinstall (flat waveform means silence).
2. Lock contention between `Recorder.level()` and `stop()` (`saghi/recorder.py`).
3. Glass effect (`ui/macos_panel.py`), hotkey library on new macOS, or sounds.
4. Model path `engine._infer_array` on MPS, never verified since `c320334`.

**Done:**
- Added `saghi.log` + `crash.log` + freeze watchdog (`saghi/diagnostics.py`) and stage logs in `ui/dictation.py`.
- Added `dev/mic_check.py`, `dev/mac_session.sh`, this file, `CLAUDE.md`, and the cloud SessionStart hook.

**Next (on the Mac):**
- `mac_session.sh start`, then `mic`, then `model`, then `app` (try the hotkey), then `report`.
- Fix the real cause.
- Release v0.2.1.

A Mac session (`session_01UcqqWojo1WsTm9xegYeBaT`) started on this branch at the same time and is working on the diagnosis.

## 2026-12-16: launch README (docs only)
- PR #32 merged: Arabic-first README, selling points, quick start, troubleshooting, launch image and 12 s demo in docs/assets. Repo: menu-bar description, 20 topics, Discussions on.
- Deleted: branch docs/launch-readme. Next: owner uploads the social preview image in repo settings.
