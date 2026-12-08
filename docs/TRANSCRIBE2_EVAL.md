# Cohere Transcribe 2.0 and Nano vs the current model (2026-12-08)

Question: should Saghi switch from `cohere-transcribe-arabic-07-2026` (Q6_K "Fast") to Transcribe 2.0 or Nano?

## What exists
- Official: `CohereLabs/cohere-transcribe-2.0` (2B) and `CohereLabs/cohere-transcribe-2.0-nano`, Apache 2.0, released 2026-12-07, Arabic included.
- Ready GGUFs (Q4_K_M to BF16): `handy-computer/cohere-transcribe-2.0-gguf` and `...-nano-gguf`, Apache 2.0.
- They need transcribe.cpp 0.6.0 or newer (architecture `cohere_v2`). The `transcribe-cli` bundled in Saghi today is older, so a switch also means shipping a new CLI.

| Model | Q6_K | Q8_0 |
|---|---|---|
| current arabic-07-2026 | 1.97 GB | 2.41 GB |
| Transcribe 2.0 | 1.84 GB | 2.35 GB |
| Nano | 0.42 GB | 0.53 GB |

## Test
Same 18 public clips as `GGUF_RESULTS.md` (SADA Saudi 180 words, Common Voice MSA 47, synthetic Saudi 48; 142.6 s) plus the 90 s long clip. Q6_K for all three, fresh transcribe.cpp build, through `dev/bench_gguf.py`, in a scratch folder (installed app untouched). Run while the Mac was in normal use.

| | WER Saudi (SADA) | WER MSA | WER synthetic | All 275 words | 142.6 s clips | 90 s clip | Peak RAM |
|---|---|---|---|---|---|---|---|
| current Q6_K | 31.7% | 4.3% | 8.3% | 22.9% | 12.3 s* | 2.3 s | 0.26 GB |
| Transcribe 2.0 Q6_K | 28.9% | 2.1% | 6.3% | 20.4% | 6.4 s | 2.4 s | 0.27 GB |
| Nano Q6_K | 35.0% | 4.3% | 10.4% | 25.5% | 3.1 s | 1.1 s | 0.23 GB |

\* the first model in the run, probably includes a cold file cache. On the 90 s clip (same warm state) current and Transcribe 2.0 are equal, so treat them as the same speed. Nano is about 2x faster. RAM is the memory-mapped footprint, not comparable to the 9 GB PyTorch figure.

## Reading
- Transcribe 2.0 is 7 words better than current out of 275 (SADA 5 of 180). The set is tiny (see `GGUF_RESULTS.md`): this is a hint, not proof.
- Nano is 7 words worse than current, 0.42 GB and 2x faster. Not worth the accuracy loss for a daily dictation tool.
- The partner numbers (Saudi podcast WER 17.66% vs 18.52%) come from a day-0 launch partner and were not reproduced here.
- Not tested: the owner's private real-voice clips (no reference text), noisy rooms, long meetings, dictionary/vocabulary behaviour.

## Second test: the owner's own audio (2026-12-08)
10 clips, 310 s: 8 WhatsApp voice notes (13-41 s) and 2 Voice Memos clips (20 s and 60 s), Saudi speech, mixed topics. No reference text: the owner reads the side-by-side (kept outside the repo, it is private). Q6_K, raw `transcribe-cli` output.

| | total time for 310 s (includes loading the model 10 times) |
|---|---|
| current | 14.6 s |
| Transcribe 2.0 | 8.5 s |
| Nano | 3.9 s |

What the raw outputs show (reviewer's reading, not a measured WER):
- Transcribe 2.0 adds punctuation and hamza forms, and fixes several words the current model got wrong (for example a pest-control phrase and "six offers"). It still misreads a few things (a number read as "1-1").
- On the 60 s Voice Memos clip the raw CLI output of the current model stops about two thirds in. Through Saghi's own engine (chunking) all three models transcribe the whole clip (102 / 102 / 101 words), so that was a raw-CLI artifact, not a model difference.
- Transcribe 2.0 and Nano write fillers as plain text ("اه", "ااا") instead of the `<hesitation>` tag the current model uses, but Saghi's existing `light` cleanup already removes them: 0 filler tokens left for all three models over the 11 clips.
- Nano is faster but makes more word errors than Transcribe 2.0.

### Through Saghi's engine (`GgufEngine`, cleanup light, new CLI), 11 clips, 490 s
Inference time: current 15.1 s, Transcribe 2.0 12.9 s, Nano 5.7 s. A 3 minute Voice Memos clip: 295 / 306 / 304 words, no truncation or repeat loops seen. Transcribe 2.0 needs no cleanup change.

## Q8_0 vs Q6_K for Transcribe 2.0
Public set: SADA 31.1% (Q8_0) vs 28.9% (Q6_K), MSA 2.1% both, synthetic 6.3% both: the 4-word SADA gap is noise, Q8_0 is not better. Speed and RAM equal (about 6 s for 142.6 s, 0.28 GB). Owner's 11 clips (490 s): Q8_0 and Q6_K text differ by 5 words of 880, 8 of 11 clips identical. Q8_0 costs +0.5 GB for no measurable gain: keep Q6_K as the default.

## Recommendation
Transcribe 2.0 Q6_K is worth switching to: same size and speed as today, fewer word errors on the owner's own clips and on the public set, punctuation included, and no cleanup change needed. Requirements before a release: bundle `transcribe-cli` from transcribe.cpp 0.6.0 or newer, ship the 2.0 GGUF (Q6_K 1.84 GB, Q8_0 2.35 GB), re-run `dev/test_gguf_engine.py`. Nano is not recommended (more errors). Needs the owner's yes; nothing in the app changed.
