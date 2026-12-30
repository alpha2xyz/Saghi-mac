# Typeless vs Saghi-mac: what is worth taking (2026-12-31)

Hands-on trial of Typeless 2.18.0 (Pro trial) on the owner's Mac, plus its official pages. No app code was changed. Nothing here is built until the owner says yes. The still-useful ideas from the Hex comparison (branch `docs/hex-comparison`) are folded into the one list below.

## Where Typeless runs
- **Cloud, not on the Mac.** Its data-controls page says "Transcription and AI processing run on secure cloud infrastructure" (https://www.typeless.com/data-controls). No model-sized file was found in the app, and it holds open network connections.
- The privacy policy names Microsoft and Google among its AI providers and says some nearby text and the app in use are sent too (https://www.typeless.com/privacy). The exact speech model and LLM are not disclosed. "On device" refers to the history only.
- Free plan: "limited words"; the app's own banner says 2,000 words a week after the trial.

## What was tried
Synthetic Arabic speech (macOS voice) played through the speakers into TextEdit. Saghi got the same clips as files, so this is **not an accuracy comparison**.

| Said | Typeless | Saghi 0.4.0 |
|---|---|---|
| Three tasks ("first ... second ... third") | Intro line plus a numbered list | Correct words, one paragraph |
| "Tuesday at four, no, I mean Wednesday at five" | Only Wednesday at 5 | Both, as spoken |
| An email with a spoken greeting and sign-off | Greeting, body, closing and name on separate lines | One paragraph |
| "Write an email to Sara ..." with the dictation key | Typed as said, no email written | not run |
| Arabic with English terms | "API" in Latin letters; other terms wrong (the synthetic voice mispronounces them) | Terms wrong |
| English sentence with the translate key | Good formal Arabic | no such feature |
| Selected paragraph, "make this formal and one line" | Replaced in place | no such feature |

- **No automatic signature was seen.** The name at the end was dictated. Mail apps were not tried.
- Not tested: the physical Fn key (the automation cannot press it; a second shortcut was used), whisper mode, personalization, per-app tone, exact delay.

## Can a local model do the tidying?
Gemma 26B through Ollama, on this Mac only, one prompt:
- The three structured clips came out nearly the same as Typeless, 0.8 to 1.5 s each once loaded (first load 6 to 8 s).
- 20 past dictations, read by hand: 13 fine or better, **7 with a problem** (a dropped phrase or hedge, a list that should not be one, a garbled name). Median 1.4 s, slowest 2.7 s.
- `faithful()` from `feat/live-tidy` let 4 of those 7 through and rejected 3 good results (numbers rewritten as digits). It also conflicts with self-corrections, which remove words on purpose.
- The small model (E4B) dropped "not certain" from a sentence, which reverses the meaning. Not usable for this.
- Conclusion: good enough **on request**, not as an automatic step on every dictation. The 26B model needs about 18 GB, so it suits large-memory Macs only.

## First: the microphone hang (stability)
The owner reported on 2026-12-30 that the mic drops often since the last change. The log agrees:

| Period | Recordings | Mic stop hung |
|---|---|---|
| 2026-12-16 to 12-29 | 489 | 4 |
| 2026-12-30, from the first live-typing use to the last hang | 29 | 4 |
| After that, with live typing off | 20 | 0 |

This is a strong link, not a proven cause, and the last row is a small sample. **Do not merge `feat/live-typing` until the hang is understood.**

## One ranked list

| # | Item | From | Size | Risk | Notes |
|---|---|---|---|---|---|
| 0 | Find the mic hang | owner's note | M | - | Before any feature |
| 1 | Fn alone as the shortcut | Typeless | S | Low | `hotkey_spec.py` bans vk 63 today, and pynput has no Fn flag, so every Fn event looks like a release. Needs handling in our own listener subclass. Untested: start with a press test on the owner's Mac. macOS has its own action on this key ("Press Globe key to"), which should be set to do nothing |
| 2 | Tidy on request (second shortcut): lists, self-corrections, message layout | Typeless | M | Medium | Local 26B; plain dictation stays untouched; original kept in History. Reopens work the owner set aside on 2026-12-30 |
| 3 | Transcribe again from the saved recording | Typeless | S | Low | Saghi already keeps the audio when "save recordings" is on; History has no button |
| 4 | Paste the last dictation again | Hex | S | Low | For text that landed in the wrong window |
| 5 | Silence other audio while dictating | Typeless | S | Low | Must restore the volume after a crash or restart |
| 6 | Learn from fixes after paste | Typeless, `PASTE_LEARNING.md` | M | Medium | Step 0 data is in: the pasted text was readable in 448 of 661 pastes (68%) |
| 7 | Edit selected text by voice | Typeless | L | Medium | After 2, same model |
| 8 | Translate by voice | Typeless | M | Low | After 2, same model |

Left out: cloud processing (breaks Saghi's promise), web answers, tone profiles that learn from the user's writing, mobile apps.
