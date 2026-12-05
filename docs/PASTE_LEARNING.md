# Plan: learn from the owner's fixes after paste

Status: plan, not built. Date: 2026-12-05.

## Problem

The dictionary (`saghi/vocab_store.py`) learns only from edits inside a meeting transcript (`vocab_store.learn(...)` is called from `ui/meetings_page.py` only). Most dictation is pasted into other apps (chat, AI apps, mail). When the owner fixes a misheard name there, Saghi never sees it, so the same mistake comes back.

## Idea (taken from unfd, not merged with it)

unfd reads the focused text field through the Accessibility API, and learns only after a correction repeats. Saghi already holds the Accessibility grant (it needs it for auto-paste), so it can do the same without a new permission. The two apps stay separate (Swift vs Python, separate releases); only the idea moves.

## How it works

1. **After a paste,** Saghi remembers: the app, the focused field (AX element), the pasted text, the time.
2. **Anchor:** on the first read after the paste (never before Cmd+V, so a hung app cannot delay dictation), find the pasted text verbatim in the field's value and record the text just before and just after it. Not found: stop, learn nothing. Fields longer than 20,000 characters are not read.
3. **Watch window:** a worker thread (never the UI thread; AX messaging timeout 0.25 s via `AXUIElementSetMessagingTimeout`, already importable from the app's bundled PyObjC, no new dependency) reads the value once a second, for at most 60 s. Each read strips the recorded before/after text and keeps only the middle: the owner's version of the dictated text. If either anchor no longer matches, stop. It keeps the last good middle.
4. **Stop** when: 60 s pass, focus leaves the field, the field empties (message sent), the text diverges (under 60% of the pasted words still there: the owner rewrote it, not fixed a word), or a new dictation starts.
5. **Compare** the last good middle with the pasted text using the existing `vocab_store._pairs()` (word-level diff, 1-3 word replacements only, ignores prefix/spacing-only changes).
6. **Record** each pair as a suggestion with source `paste`. A paste suggestion appears on the Dictionary page only after it is seen **2 times** (meeting edits keep showing after 1, because they are deliberate). The same rule applies everywhere suggestions are counted: the Dictionary list, the sidebar badge and `similar_clusters`. Nothing is ever applied without the owner's «اعتمد», same as today.

## Privacy and safety

- Reads only the one field Saghi just pasted into, only for 60 s after the paste. No key logging, no other fields, no screen reading.
- Never in secure (password) fields or terminals with secure input.
- Stores only the word pair and a short sentence around it as the example: the paste path passes `learn()` a clipped ~80 characters, never the field text.
- One switch in Settings > Dictation: «تعلّم من تصحيحاتي بعد اللصق».
- Dictation itself is untouched: the watcher starts after `paste_text()` returns, and any error in it is logged and dropped.

## Risk to check first: can the field be read?

Electron apps (the desktop chat and AI apps the owner uses most) often expose no text value to Accessibility until asked (`AXManualAccessibility`). unfd never confirmed this live. So step 0 measures coverage before anything else is built.

## Steps

0. **Probe (log only).** After each paste, log the app's bundle id, the field role, and whether its value is readable and contains the pasted text: yes/no only, no text. Covers desktop apps, Electron apps and web chat boxes in browsers (a separate case). The owner dictates normally for a day. v1 sets no Accessibility flags on other apps (`AXManualAccessibility` / `AXEnhancedUserInterface` have side effects); the probe shows whether a later version needs them.
1. **Pure logic** `saghi/paste_learn.py`: `edits(pasted, snapshot) -> pairs`, the divergence rule, the clip of the example. Unit tests with Arabic cases (names, prefixes, a rewritten message that must teach nothing).
2. **Watcher:** worker thread, 1 s reads, stop rules above, AX reader behind an interface so tests use a fake.
3. **Store:** `source` and `paste_hits` columns on `vocab_rules` (added on demand, old databases keep working); the suggestion rule (meeting: 1 hit, paste: 2).
4. **UI:** the Settings switch; a paste suggestion says «من تصحيحك بعد اللصق» under it on the Dictionary page.
5. **Checks:** full Linux suite, a Mac check (dictate into a text editor, fix a word, dictate and fix it again, see one suggestion), install with the signed build, owner tries it live.

## Decision for the owner

- Switch on by default? Recommendation: **on**, because nothing is applied without his approval and the dictionary page is where he reviews it.
