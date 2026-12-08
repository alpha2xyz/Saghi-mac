# Hex vs Saghi-mac: feature gap list (2026-12-09)

Focus: the app's screens and behavior. The model is not compared: Saghi's Arabic model setup is the stronger one.

Read-only research. Sources: github.com/anomalyco/hex (README, ROADMAP, docs, release v3.7.0, open/merged PRs and issues), anoma.ly/hex, and this repo (README, `saghi-mac/saghi/`, `docs/STATUS.md`). Hex was not installed or run.

## What Hex is
Free, open-source (MIT, about 10k stars) local dictation by Kit Langton, now maintained by Anomaly. Hold a key, speak, it pastes. Mac, Windows, Linux, iOS and Android. Latest stable 3.7.0 (2026-12-07). Legacy Swift app: github.com/kitlangton/Hex (archived). It does not take pull requests (issues only).

**Arabic:** Hex 3.7.0 already ships Cohere Transcribe 2 and 2 Nano (14 languages incl. Arabic) via transcribe.cpp 0.6.0, the same engine family Saghi now uses. A contributor (yzn-h) opened issue 3568: with Transcribe 2 in auto mode, a clip that starts in English can drop a later Arabic sentence or spell it in Latin letters. He published a branch (Labs, "Mixed-language dictation") that re-decodes such stretches. Saghi has the same model, so it can hit the same bug if a clip starts in English. Saghi's language setting is Arabic by default, which likely avoids most of it (not tested).

## Comparison

| Area | Hex | Saghi-mac | Gap |
|---|---|---|---|
| Hotkey | Hold-to-talk or tap-to-toggle; modifier-only keys | Same: tap-to-toggle or hold, any key, one-key shortcuts, Esc discards | none |
| Paste | Pastes at cursor; Option-Shift-V re-pastes last dictation | Auto-paste, text also stays on clipboard | **re-paste hotkey** |
| Text cleanup | "Output" pipeline: word replacements, built-in cleanups, own scripts, optional OpenCode rewrite; different steps per app or website | Cleanup level (light etc.), optional rewrite through OpenRouter | **per-app steps**, **custom scripts** |
| Vocabulary | One list; fed to Whisper/Qwen/Parakeet while decoding | Dictionary with post-correction only (Cohere GGUF has no decoder biasing); learns from meeting corrections | Saghi's is similar in effect; Hex wins only on engines that bias |
| History | 7 days default, searchable, shows raw transcript, app, processing, model | Searchable, copy, export, auto-delete 7/30/90 days | small (raw vs cleaned view, app name) |
| Meetings | Records the call (system audio plus mic), live transcript, notes, chapters, search, MCP server for AI tools; off by default | Imports a recording, transcript, tap-to-correct, local-LLM minutes with timestamps, Markdown/HTML export | **live call recording**, **chapters/search across meetings**, MCP |
| Models | Parakeet, Whisper, Cohere 2 and Nano, Qwen3-ASR, Nemotron, Granite, language-specific; "Add model file" for GGUF | Cohere 2 Fast (Q6_K) and Full (Q8_0) only | model choice (low value: Cohere is the best Arabic option) |
| Live text | Some models write while you talk | Transcribes after stop (about 3 s per minute) | **live partial text** |
| Speed work | Disk work moved off the paste path; Apple Intelligence cleanup prewarmed; Bluetooth mic waits for real audio before start tone; quiet-room noise gating; hallucination filter ("Thank you." on silence) | Menu-bar waveform, sounds, watchdog; mic freeze fixed 2026-10 | **silence hallucination filter**, Bluetooth start-tone wait: check Saghi |
| Dev surface | `hex` CLI (transcribe files, control app), local API, TypeScript SDK, MCP server, Labs flag area | Local API on 127.0.0.1 with token, CLI `token` | CLI file transcribe (Saghi has it in the UI), MCP |
| Platforms | macOS, Windows, Linux, iOS, Android | Apple-silicon Mac only | out of scope |
| Updates | Signed, notarized, auto-updates, Homebrew | Update on click, SHA256-checked, unsigned installer (Gatekeeper steps) | **signing/notarization** (cost: Apple developer account) |
| Onboarding | Clean first-run demo; model downloads on first run | One 4.8 GB installer, permission prompts | smaller first download |
| Extras | Annotate (screen plus voice), screenshots, Omnissa Horizon typing | none | not relevant |

## Screen-by-screen (what the owner asked for: the app itself, not the model)
Hex's window is deliberately small: a sidebar with General, Output, History, Annotate and Labs (experiments, off by default), and a raised content panel. Saghi's window is already richer (Home with stats, Meetings, File transcription, History, Dictionary, Settings in four tabs, status dots). Ideas worth taking from Hex's screens:

| Hex screen | What it does | Idea for Saghi | Effort / risk |
|---|---|---|---|
| Output: "Every dictation, runs top to bottom" | A numbered list of cleanup steps (replace words, lowercase, no final period, smart quotes), each tagged Built in or JS | Show Saghi's cleanup as a visible list of steps the owner can switch on/off, instead of one "level" dropdown | M / low |
| Output: **Try box** | Type a sentence, see the cleaned result live beside it | A "try it" box on the Text settings page: instant feedback while choosing cleanup and dictionary words | S / none (UI only) |
| Output: "In some apps" | Per-app step lists (e.g. Slack gets fewer steps than a terminal) with the app icon | Per-app cleanup rules page | M / medium |
| Output: "Dictate without processing" | One switch to paste exactly what the model heard | Same switch in Saghi, handy when cleanup damages a word | S / low |
| History detail pane | Shows cleaned text, **raw transcript**, app, processing, model, latency (audio / inference / total ms) | Add raw-vs-cleaned and app name to Saghi's History; latency helps spot slowdowns | S / low |
| History header | "Kept 7 days" menu in the header | Move the retention choice from Settings into History's header | S / none |
| General/HUD | Small floating HUD while dictating, several styles | Saghi already has the menu-bar waveform and a floating pill; nothing to take | none |
| Edit with agent | A box to tell an AI agent "write lowercase in my messaging apps" and it edits the rules | Optional later: describe cleanup rules in Arabic and have the local model write them | L / medium |
| Window | One accent button per screen, few visible actions, overflow menu for the rest | Good rule for Saghi's pages (cleaner Meetings toolbar) | S / none |
| Sidebar footer | Version line and "Check for updates" always visible | Saghi hides this in Settings, App; a footer link is quicker | S / none |

Where Saghi's screens are better: Home stats (time saved, words), Meetings with minutes, file transcription with progress, Dictionary with suggestions, Arabic RTL layout, status dots (local, ready).

## Where Saghi is better
- Arabic first: Cohere Transcribe 2 is the default and only engine, tuned and tested for Arabic; Hex defaults to English models.
- Arabic UI and RTL-aware window and README.
- Meeting minutes with decisions and tasks, each linked to its moment in the recording, from a local model.
- File transcription with resume, SRT and WebVTT export.
- Dictionary that learns from corrections in meetings; paste-learning plan (`docs/PASTE_LEARNING.md`).
- Strict local-only rule for any LLM call (127.0.0.1) and a public repo that keeps the owner in control of releases.

## Candidate features (value / effort / stability risk)

| # | Feature | Value to the owner | Effort | Risk to stability |
|---|---|---|---|---|
| 1 | **Re-paste last dictation hotkey** | High: fixes the "pasted in the wrong window" case with no re-dictating | S | Low: reads history, one more hotkey |
| 2 | **Silence/hallucination filter** (drop invented "Thank you" style text from quiet audio) | High if it happens to Saghi: wrong text is the worst failure. Needs a check on real quiet clips first | S | Low: filter after the model |
| 3 | **Per-app cleanup rules** (e.g. no rewrite in code editors, light in chat) | Medium | M | Medium: needs frontmost-app detection; Accessibility already granted |
| 4 | Mixed Arabic/English fix (re-decode stretches, see issue 3568) | Medium: depends on how often the owner mixes English first | M | Medium: re-decode path, slower on long clips |
| 5 | Live call recording for Meetings | High for meetings, but big | L | High: system-audio capture, new permission |
| 6 | Live partial text while speaking | Nice, not needed | L | High: touches the recorder and engine |
| 7 | MCP server for meetings/history | Low now | M | Low |
| 8 | Signed, notarized builds | Medium: removes Gatekeeper steps for new users | M | Low for runtime; costs an Apple developer fee |
| 9 | Custom scripts per output step | Low for a non-engineer | M | Medium: runs user code |

## Recommended top 3 (screen and behavior together)
1. **Try box plus "dictate without processing" switch** on the Text settings page (S, no risk to dictation, UI only). Best value for the least risk.
2. **History detail with raw transcript, app name and latency** (S, low risk).
3. **Re-paste last dictation hotkey** (S, low risk). Then per-app cleanup rules (M) and the silence filter (S, needs a real test first). Do the mixed-language fix only if the owner mixes English into Arabic clips.

No app code was changed. Nothing here is built until the owner says yes.

## Notes
- Hex's PR 3576 also badges Cohere Transcribe 2 for four languages incl. Arabic, and issue 3551 made it the recommended Cohere model, so both projects now share the engine: Hex fixes found for Cohere 2 are likely relevant to Saghi, worth watching their issues.
- Facts about Hex come from its public repo as of 2026-12-09 and may change.
