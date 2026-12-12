"""vpaccent: compare accent candidates of a word by ear and register the chosen one.

Usage: vpaccent WORD [READING] [EXAMPLE]

- Synthesizes EXAMPLE once per accent value (0..mora count) with WORD temporarily
  registered in VOICEPEAK's user dictionary, plus once as it is read now.
- Candidates giving identical audio are played only once; if none differs from the
  current reading, the dictionary has no effect there and nothing is played.
- Frimomen announces each label ("いまのよみ", "ゼロばん", ...) before its candidate.
- dic.json is restored on every exit; it changes only when a number is chosen.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

VPSAY = "@vpsay@"
VOICEPEAK = os.environ.get(
    "VOICEPEAK", str(Path.home() / "Documents/VoicepeakDownloads/Voicepeak/voicepeak")
)
DIC_PATH = Path(VOICEPEAK).parent / "usersettings" / "settings" / "dic.json"
LABEL_NARRATOR = "Frimomen"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "vpaccent"
NUMBERS = ["ゼロ", "いち", "に", "さん", "よん", "ご", "ろく", "なな", "はち", "きゅう", "じゅう"]
KANA = re.compile(r"^[ぁ-ゖァ-ヺー]+$")
SMALL = set("ァィゥェォャュョヮぁぃぅぇぉゃゅょゎ")


def morae(reading: str) -> int:
    return sum(1 for c in reading if c not in SMALL)


def dict_entry(word: str) -> dict | None:
    if not DIC_PATH.exists():
        return None
    return next((e for e in json.loads(DIC_PATH.read_text()) if e["sur"] == word), None)


def vpsay(*args: str) -> None:
    r = subprocess.run([VPSAY, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode != 0:
        sys.exit(r.stdout.strip() or f"vpaccent: vpsay {args[0]} failed")


def label(text: str) -> Path:
    """Label WAV spoken by Frimomen, cached across runs."""
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"{hashlib.sha1(text.encode()).hexdigest()[:12]}.wav"
    if not out.exists():
        vpsay("-n", LABEL_NARRATOR, "-o", str(out), text)
    return out


def digest(path: Path) -> str:
    with wave.open(str(path)) as w:
        return hashlib.sha1(w.readframes(w.getnframes())).hexdigest()


def concat(parts: list[Path | float], dst: Path) -> None:
    """Concatenate WAVs; a float in `parts` is that many seconds of silence."""
    first = next(p for p in parts if isinstance(p, Path))
    with wave.open(str(first)) as w:
        params = w.getparams()
    with wave.open(str(dst), "wb") as out:
        out.setparams(params)
        for p in parts:
            if isinstance(p, float):
                out.writeframes(b"\0" * params.sampwidth * params.nchannels * int(params.framerate * p))
                continue
            with wave.open(str(p)) as w:
                if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (params.framerate, params.nchannels, params.sampwidth):
                    sys.exit(f"vpaccent: WAV format differs: {p}")
                out.writeframes(w.readframes(w.getnframes()))


def parse_accents(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return sorted(set(out))


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Compare accent candidates of a word by ear and register the chosen one.",
        epilog="With two arguments, the second is READING if it is all kana, otherwise EXAMPLE.",
    )
    ap.add_argument("word")
    ap.add_argument("rest", nargs="*", metavar="[READING] [EXAMPLE]")
    ap.add_argument("-n", "--narrator", default="Miyamai Moca")
    ap.add_argument("--speed", type=int, default=150)
    ap.add_argument("-e", "--emotion")
    ap.add_argument("--accents", help="values to try, e.g. 0-4 or 0,2 (default 0..mora count)")
    args = ap.parse_args()

    if len(args.rest) > 2:
        ap.error("too many arguments")
    reading = example = None
    if len(args.rest) == 2:
        reading, example = args.rest
    elif len(args.rest) == 1:
        if KANA.match(args.rest[0]):
            reading = args.rest[0]
        else:
            example = args.rest[0]
    if not shutil.which("paplay"):
        sys.exit("vpaccent: paplay not found")

    current = dict_entry(args.word)
    if reading is None:
        if current is None:
            ap.error(f"{args.word} is not in the dictionary; give its READING")
        reading = current["pron"]
    example = example or f"{args.word}です。"
    if args.word not in example:
        ap.error(f"EXAMPLE does not contain {args.word}")
    accents = parse_accents(args.accents) if args.accents else list(range(morae(reading) + 1))
    pos = ["--pos", current["pos"], "--priority", str(current["priority"])] if current else []
    voice = ["-n", args.narrator, "--speed", str(args.speed)] + (["-e", args.emotion] if args.emotion else [])

    # Restore dic.json on any exit, including Ctrl-C and SIGTERM.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    backup = DIC_PATH.read_bytes() if DIC_PATH.exists() else None

    def restore() -> None:
        if backup is None:
            DIC_PATH.unlink(missing_ok=True)
        else:
            DIC_PATH.write_bytes(backup)

    with tempfile.TemporaryDirectory(prefix="vpaccent-") as tmp:
        wavs: dict[str, Path] = {}
        print(f"候補を合成中… 「{example}」 (いまのよみ, {', '.join(map(str, accents))})", flush=True)
        try:
            wavs["now"] = Path(tmp) / "now.wav"
            vpsay(*voice, "-o", str(wavs["now"]), example)
            for a in accents:
                vpsay("--dict-add", args.word, reading, "--accent", str(a), *pos)
                wavs[str(a)] = Path(tmp) / f"{a}.wav"
                vpsay(*voice, "-o", str(wavs[str(a)]), example)
                restore()
        finally:
            restore()

        # Group identical audio; play one representative per group.
        groups: dict[str, list[str]] = {}
        for k, p in wavs.items():
            groups.setdefault(digest(p), []).append(k)
        if len({digest(wavs[str(a)]) for a in accents}) == 1 and len(accents) > 1:
            same = "いまのよみとも同じで、" if len(groups) == 1 else ""
            sys.exit(
                f"どの値でも同じ音声でした（{same}アクセントの値が効いていません）。"
                "後ろの語と1つのアクセント句に結合しているか、数詞として扱われている可能性があります。"
            )
        played: list[str] = []
        for keys in groups.values():
            rep, same = keys[0], keys[1:]
            played.append(rep)
            if same:
                what = "いまのよみ" if rep == "now" else rep
                print(f"  {' と '.join(same)} は {what} と同じ音声なので省きます")

        def name(k: str) -> str:
            return "いまのよみ" if k == "now" else f"{NUMBERS[int(k)] if int(k) < len(NUMBERS) else k}ばん"

        def play(keys: list[str]) -> None:
            parts: list[Path | float] = []
            for k in keys:
                parts += [label(name(k)), 0.4, wavs[k], 0.8]
            out = Path(tmp) / "play.wav"
            concat(parts, out)
            print("再生: " + " → ".join(name(k) for k in keys), flush=True)
            subprocess.run(["paplay", str(out)])

        play(played)
        choices = [str(a) for a in accents]
        while True:
            try:
                ans = input(f"番号 [{','.join(choices)}] / Enter=もう一度 / pN=N番だけ / q=登録しない > ").strip()
            except EOFError:
                ans = "q"
            if ans == "":
                play(played)
            elif ans == "q":
                print("登録しませんでした")
                return
            elif ans.startswith("p") and (ans[1:] in choices or ans[1:] == "now"):
                play([ans[1:]])
            elif ans in choices:
                vpsay("--dict-add", args.word, reading, "--accent", ans, *pos)
                print(f"登録しました: {args.word} → {reading} (accent {ans})")
                return
            else:
                print("  入力を解釈できません")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
