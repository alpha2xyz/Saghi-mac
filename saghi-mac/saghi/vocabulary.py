"""
Custom vocabulary as a post-correction of the transcript.

transcribe.cpp ignores `--vocabulary` / `--prompt` for the cohere_asr model
(it logs "does not support vocabulary"), so names cannot bias the decoder.
Instead, a small rule file rewrites whole words after transcription.

File: `vocabulary.txt` in the data dir (or SAGHI_VOCAB_FILE). Never shipped
in the repo: it holds the user's own names. One rule per line:

    wrong => right        rewrite the word `wrong` to `right`
    right                 rewrite any word that spells `right` without
                          diacritics/alef/ta-marbuta differences to `right`
    # comment

Matching is whole-word and ignores diacritics and the usual spelling
variants (أ/إ/آ -> ا, ى -> ي, ة -> ه). A leading «ال» or «و» on the spoken
word is kept («المنصه» with rule «منصة» -> «المنصة»).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

_DIACRITICS = re.compile(r"[ً-ْـٰ]")
_WORD = re.compile(r"[\w؀-ۿ]+")
_PREFIXES = ("وال", "ال", "و")


def normalize(word: str) -> str:
    w = _DIACRITICS.sub("", word)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه")):
        w = w.replace(a, b)
    return w


def default_path() -> Path:
    env = os.environ.get("SAGHI_VOCAB_FILE")
    if env:
        return Path(env).expanduser()
    from . import paths

    return paths.data_dir() / "vocabulary.txt"


@dataclass
class Vocabulary:
    rules: dict = field(default_factory=dict)  # normalized spoken form -> replacement
    # multi-word spoken forms: normalized words joined by one space -> replacement
    phrases: dict = field(default_factory=dict)

    @classmethod
    def parse(cls, text: str) -> "Vocabulary":
        rules, phrases = {}, {}
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=>" in line:
                wrong, right = (s.strip() for s in line.split("=>", 1))
            else:
                wrong = right = line
            if wrong and right:
                words = wrong.split()
                if len(words) > 1:
                    phrases[" ".join(normalize(w) for w in words)] = right
                else:
                    rules[normalize(wrong)] = right
        return cls(rules, phrases)

    @classmethod
    def load(cls, path: Optional[Union[str, Path]] = None) -> "Vocabulary":
        p = Path(path).expanduser() if path else default_path()
        try:
            return cls.parse(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            return cls()

    @classmethod
    def load_merged(cls, path: Optional[Union[str, Path]] = None) -> "Vocabulary":
        """File rules plus the user's approved learned rules (vocab_store).

        Never raises: on any database problem it returns exactly `load(path)`,
        so dictation cannot fail because of the learning dictionary.
        """
        try:
            from . import vocab_store

            return vocab_store.approved_vocabulary(path)
        except Exception:
            return cls.load(path)

    def _fix(self, m: re.Match) -> str:
        word = m.group(0)
        n = normalize(word)
        if n in self.rules:
            return self.rules[n]
        for pre in _PREFIXES:
            if n.startswith(pre) and n[len(pre):] in self.rules:
                rep = self.rules[n[len(pre):]]
                return word[: len(pre)] + (rep[2:] if pre.endswith("ال") and rep.startswith("ال") else rep)
        return word

    def _apply_phrases(self, text: str) -> str:
        """Replace whole-word runs that spell a multi-word rule (longest first)."""
        for key in sorted(self.phrases, key=lambda k: -len(k.split())):
            want = key.split()
            toks = list(_WORD.finditer(text))
            out, last, i = [], 0, 0
            while i + len(want) <= len(toks):
                if all(normalize(toks[i + k].group(0)) == want[k] for k in range(len(want))):
                    out.append(text[last:toks[i].start()])
                    out.append(self.phrases[key])
                    last = toks[i + len(want) - 1].end()
                    i += len(want)
                else:
                    i += 1
            out.append(text[last:])
            text = "".join(out)
        return text

    def apply(self, text: str) -> str:
        if not text or not (self.rules or self.phrases):
            return text
        if self.phrases:
            text = self._apply_phrases(text)
        if not self.rules:
            return text
        return _WORD.sub(self._fix, text)
