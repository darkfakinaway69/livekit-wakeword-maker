"""Makes LiveKit WakeWord 2 models for free: LiveKit's own trainer, with free voices (Piper and Kokoro) made on this
computer instead of LiveKit's paid ones. No account, no keys.

  python maker.py listen "hey robot"                 a few voice samples, to check how the phrase is said
  python maker.py make   "hey robot"                 voices, training, a quick check -> models/hey_robot.onnx
  python maker.py check  "hey robot" --model X.onnx  only the quick check, with any LiveKit WakeWord 2 model

Everything except the voices is LiveKit's code, used as installed (always the latest, see make.ps1). The few places
this file changes are listed in `use_free_voices`; if an update renames one, it stops and says which.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
from contextlib import contextmanager
from itertools import zip_longest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATE = 16000
STEP = 1280  # 80 ms

# Found with "Hey Glados" (2026-12-25: fewer misses and far fewer mistakes than LiveKit's own settings)
CLIPS = 2.0  # times LiveKit's number of voice clips
IGNORE_SHARE = 0.25  # of the "must not wake it" practice goes to the phrases in --ignore, at least; LiveKit gives them only a few percent
PRACTICE = f"3, {IGNORE_SHARE}"  # change the number when TextSampler, practice() or a voice engine changes, so old clips are not used again
# Found with "Hey Jarvis" (2026-12-26: about as many heard as LiveKit's own Hey Jarvis, with 25% fewer mistakes)
ALIKE_CLIPS = 2.0  # times that again for the clips of words that sound like it
ALIKE_ROWS = 48  # of each training batch are such clips; LiveKit has 16 of 256
SENSITIVITY = 0.6  # what scored this much with LiveKit's setting now scores 0.5, which wakes it. Lower = more sensitive

# Voices, all free to use for any purpose. Clips are shared out evenly over the groups, then over the speakers in each.
# Piper: huggingface.co/rhasspy/piper-voices (CC BY 4.0, CC0 and public domain ones only)
GROUPS = {
    "piper/us": ["en_US-libritts_r-medium"],  # 904 speakers
    "piper/us-high": ["en_US-libritts-high"],  # 904 speakers, another model
    "piper/uk": ["en_GB-vctk-medium", "en_GB-aru-medium"],  # 121 speakers with many British and other accents
}
# Kokoro: another kind of voice engine, very natural (Apache 2.0). a/b = American/British, f/m = female/male
KOKORO_GROUP = "kokoro/en"
KOKORO_FILES = {  # name: SHA-256
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
# Chatterbox Turbo: a third kind, that copies a voice from a short recording (MIT). Its voices: 228 volunteers who gave theirs
# for this (huggingface.co/kyutai/tts-voices, voice-donations, CC0). See chatterbox_voices.py
CHATTERBOX_GROUP = "chatterbox/en"
ENGINES = ["piper", "kokoro", "chatterbox"]  # --voices picks from these
MINE_SHARE = 0.1  # --mine: of the clips with the wake word are your own recordings...
MINE_CLONE = 0.5  # ...and of Chatterbox's other clips are in your voice, so it doesn't learn that your voice alone is enough
MINE_CHECK = 5  # every fifth of your recordings is kept for the check
# never used for training, so the check at the end is fair
CHECK_VOICES = ["en_US-joe-medium#0", "en_US-ljspeech-high#0", "kokoro:am_michael", "kokoro:bf_emma"]


def words(text: str) -> list[str]:
    return [t.strip() for t in (text or "").split(",") if t.strip()]


doing = ""  # what now() said last


def now(text: str) -> None:
    """Says what it's busy with, for steps without a count. The window (app) shows it below the step."""
    global doing
    doing = text
    print(f"Now: {text}", flush=True)


@contextmanager
def downloads(*folders: Path):  # type: ignore[no-untyped-def]
    """While files arrive in these folders, now() also says how much was downloaded."""

    def size() -> int:
        total = 0
        for folder in folders:
            for f in folder.rglob("*"):
                try:
                    total += f.stat().st_size if f.is_file() and not f.is_symlink() else 0
                except OSError:  # just renamed
                    pass
        return total

    def watch() -> None:
        last = before
        while not done.wait(3):
            if (new := size()) > last and new - before > 1e6:
                last, got = new, (new - before) / 1e6
                print(f"Now: {doing}: {f'{got / 1000:.1f} GB' if got >= 1000 else f'{got:.0f} MB'} downloaded", flush=True)

    before, done = size(), threading.Event()
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        yield
    finally:
        done.set()
        watcher.join()  # so it never says this after the next step has started


def hub(name: str) -> Path:
    """Where Hugging Face's downloads of this one go."""
    from huggingface_hub.constants import HF_HUB_CACHE

    return Path(HF_HUB_CACHE) / f"models--{name.replace('/', '--')}"


def free_memory() -> float:
    """GB that programs can still get from Windows (the PC's memory plus the page file); a lot if that can't be told."""
    if os.name != "nt":
        return 999.0
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("ram", "free_ram", "total", "free", "virtual", "free_virtual", "extended")]

    now = Status(size=ctypes.sizeof(Status))
    return now.free / 1e9 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(now)) else 999.0


def wait_for_memory(need: float, minutes: float = 15) -> float:
    """Waits until `need` GB is free: another program may have started since. Gives up with a clear message."""
    until, said = time.time() + minutes * 60, False
    while (free := free_memory()) < need:
        if time.time() > until:
            raise RuntimeError(f"only {free:.1f} GB of memory is free and it needs {need:.0f}. Close other programs (games, emulators, "
                               "browsers) and try again. Clips that are done are kept, so the next try is faster.")
        if not said:
            print(f"Waiting: only {free:.1f} GB of memory is free and it needs {need:.0f}. Close other programs (games, emulators, browsers).", flush=True)
            said = True
        time.sleep(5)
    return free


def spellings(a: argparse.Namespace) -> list[str]:
    """How the voices read the wake word: every way in --say, or else the phrase itself."""
    return list({s.lower(): s for s in words(a.say)}.values()) or [a.phrase]


def ignored(text: str, wake: list[str]) -> list[str]:
    """The phrases in --ignore. A single word also the way people call someone: "gladys" -> "hey gladys", "gladys please"...
    `wake`: the wake word in all its ways, which can't be ignored."""
    from livekit.wakeword_train.config import says_phrase

    found = [p.lower() for p in words(text)]
    for p in found:
        if clash := next((w for w in wake if says_phrase(p, w)), None):
            raise RuntimeError(f'"{p}" can\'t be ignored, because it has the wake word "{clash}" in it.')
    more = [m for p in found if " " not in p for m in (f"hey {p}", f"hi {p}", f"okay {p}", f"{p} please")]
    return list(dict.fromkeys(found + [m for m in more if not any(says_phrase(m, w) for w in wake)]))


def similar(phrase: str, ways: list[str], ignore: list[str]) -> list[str]:
    """The words that sound like the wake word, which LiveKit's tool finds by itself. First the ones that change its end:
    "hey rabbit" says more than "they robot". Not in it: ways to say the wake word, and what is in --ignore already."""
    from livekit_wakeword_bench.text import adversarial_phrases

    mine = {p.lower() for p in ignore}
    found = [p for p, _ in adversarial_phrases(phrase) if p.lower() not in mine and not says_any(p, ways)]
    same = sound_same(found, ways)
    found = [p for p in found if p not in same]
    return sorted(found, key=lambda p: p.split()[0] != phrase.lower().split()[0])


def says_any(text: str, ways: list[str]) -> bool:
    """Whether `text` has one of these ways to say the wake word in it, going by sound."""
    from livekit_wakeword_bench.text import phonetic_distance

    return any(phonetic_distance(text, w) == 0 for w in ways)


def sound_same(texts: list[str], ways: list[str]) -> set[str]:
    """Which of `texts` the voices say just like a way to say the wake word. says_any doesn't know this for words that are
    not in its dictionary: "ey" is said like "eye"."""
    said = sounds([*texts, *ways])
    wake = set(said[len(texts) :])
    return {t for t, sound in zip(texts, said) if sound in wake}


def other_ways(text: str, phrase: str, ways: list[str]) -> list[str]:
    """A similar word of `phrase`, with the start of the other ways to say it: for "hi robot" with the way "hello robot",
    "hi robert" gives "hello robert". Without these nearly all similar words start with "hi" and none with "hello", so it
    learns that "hi" means don't wake up (2026-12-30: a phrase with 6 other ways scored 0.54, the other ways up to 0.9)."""
    said, start, found = text.lower().split(), phrase.lower().split(), []
    for way in (w.lower().split() for w in ways):
        end = 0
        while end < min(len(way), len(start)) and way[-1 - end] == start[-1 - end]:
            end += 1
        mine = start[: len(start) - end]
        if end and way != start and said[: len(mine)] == mine:
            found.append(" ".join(way[: len(way) - end] + said[len(mine) :]))
    return [f for f in dict.fromkeys(found) if f]


PAUSE_WINDOW = 61440  # --pauses: the training looks at 3.84 seconds instead of 2.56; a word said slowly takes longer than that
PAUSED_MAX = 3.1  # seconds: that, less the up to 0.6 after the word. A start that falls out would teach it that the end is enough


def longer_window() -> None:
    from livekit.wakeword_train import loop

    replace(loop, "W", PAUSE_WINDOW)


def with_pauses(text: str) -> list[str]:
    """The same words said slowly, for --pauses: a pause after the first word, or after every word. Every word on its own
    twice, as that is what it misses most."""
    said = text.split()
    if len(said) < 2:
        return []
    first, each = f"{said[0]}. {' '.join(said[1:])}", ". ".join(said)
    return [first] if first == each else [first, each, each + "!"]


def plain(text: str) -> str:
    """To find a text of with_pauses again after LiveKit changed its capitals or its end."""
    return text.lower().strip(" .,!?")


def has_letters(text: str) -> bool:
    """"hey B Y D": Chatterbox now and then says another letter ("hey bee bee dee"). The other voices get the sounds, so they can't."""
    return any(len(w) == 1 and w not in "ai" for w in re.findall(r"[a-z']+", text.lower()))


def only_speech(audio, rate: int):  # type: ignore[no-untyped-def]
    """Without the quiet before and after it, and with soft ends, so nothing clicks where clips meet."""
    import numpy as np

    step = rate // 100
    loud = np.sqrt((audio[: len(audio) // step * step].reshape(-1, step) ** 2).mean(1))
    quiet = min(max(0.03, 2.5 * np.percentile(loud, 10) / loud.max()), 0.12)  # some voices breathe in their pauses
    on = np.where(loud > quiet * loud.max())[0]
    cut = audio[max(0, on[0] - 6) * step : (on[-1] + 5) * step].copy()
    fade = min(step, len(cut) // 2)
    cut[:fade] *= np.linspace(0, 1, fade)
    cut[-fade:] *= np.linspace(1, 0, fade)
    return cut


def say_slowly(voice: str, text: str, speed: float, rate: int, seed: str = ""):  # type: ignore[no-untyped-def]
    """A text of with_pauses: every part said on its own, with pauses of 0.05 to 0.6 seconds between them, about the same
    in one clip. At a full stop alone, many voices hardly pause. PAUSED_MAX at most."""
    import numpy as np

    parts = plain(text).split(". ")
    r = np.random.default_rng(int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16))
    for _ in range(3):
        said = [only_speech(say(voice, p[:1].upper() + p[1:] + ".", speed, rate, seed=f"{seed}{i}"), rate) for i, p in enumerate(parts)]
        speech = sum(map(len, said)) / rate
        if speech <= PAUSED_MAX - 0.05 * len(parts):
            break
        speed *= min(1.5, 1.1 * speech / PAUSED_MAX)  # a slow speaker: once more, faster
    pause = min(r.uniform(0.05, 0.6), max(0.03, (PAUSED_MAX - speech) / (len(parts) - 1) / 1.25))
    # as loud as each other, more or less
    top = [float(np.abs(a).max()) or 1.0 for a in said]
    out = []
    for i, a in enumerate(said):
        out += [a / top[i] * 0.5 * r.uniform(0.7, 1), np.zeros(int(pause * r.uniform(0.75, 1.25) * rate), np.float32)]
    return np.concatenate(out[:-1]).astype(np.float32)


# --- your own voice --------------------------------------------------------------------------------------------------


def load_recording(file: Path, rate: int):  # type: ignore[no-untyped-def]
    """float32 mono, from any sound file (also a phone's .m4a)."""
    import av
    import numpy as np

    try:
        with av.open(str(file)) as box:
            to = av.AudioResampler(format="flt", layout="mono", rate=rate)
            parts = [f.to_ndarray().ravel() for frame in box.decode(audio=0) for f in to.resample(frame)]
            parts += [f.to_ndarray().ravel() for f in to.resample(None)]
    except (OSError, av.FFmpegError, IndexError, ValueError) as e:
        raise RuntimeError(f"couldn't read the recording {file.name}: {e}") from None
    return np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)


def cut_phrases(audio, rate: int) -> list:  # type: ignore[no-untyped-def,type-arg]
    """A recording of the phrase said many times, with a pause after each: one clip for each time."""
    import numpy as np
    from scipy.signal import butter, sosfilt

    step = rate // 100
    if len(audio) < 30 * step:
        return []
    voice = sosfilt(butter(4, [200, 4000], "band", fs=rate, output="sos"), audio)  # without hum and hiss
    power = voice[: len(audio) // step * step].reshape(-1, step) ** 2
    level = 10 * np.log10(np.convolve(power.mean(1), np.ones(3) / 3, "same") + 1e-10)
    low, high = np.percentile(level, 10), np.percentile(level, 97)
    if high - low < 8:  # one clip without quiet around it, or nothing but noise
        return [audio] if len(audio) < PAUSED_MAX * rate else []
    runs: list[list[int]] = []
    for i in np.where(level > low + 0.35 * (high - low))[0]:
        if runs and i - runs[-1][1] <= 12:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    runs = [r for r in runs if r[1] - r[0] >= 5]  # shorter is a click
    # The pauses inside a phrase ("hey... robot") are shorter than those after it. Which length parts the two? The one that
    # makes the phrases about equally long
    said: list[list[int]] = []
    even = 9.0
    for split in range(35, 91, 5):
        parts: list[list[int]] = []
        for r in runs:
            if parts and r[0] - parts[-1][1] < split:
                parts[-1][1] = r[1]
            else:
                parts.append(list(r))
        spread = float(np.std(np.log([b - a + 1 for a, b in parts]))) if len(parts) > 2 else 8.0
        if spread < even - 0.02:
            said, even = parts, spread
    usual = np.median([b - a for a, b in said]) if said else 0
    clips = []
    for a, b in said:
        if 0.6 * usual <= b - a <= min(2 * usual, PAUSED_MAX * 100) and b - a >= 25:
            clip = audio[max(0, a - 6) * step : (b + 8) * step].copy()
            fade = 3 * step
            clip[:fade] *= np.linspace(0, 1, fade)
            clip[-fade:] *= np.linspace(1, 0, fade)
            clips.append((clip / np.abs(clip).max() * 0.5).astype(np.float32))
    return clips


class Mine:
    """Your own recordings of the wake word, cut into phrases. They are kept in data, so the check can use them later too."""

    RATE = 24000

    def __init__(self) -> None:
        self.folder = Path()
        self.train: list[Path] = []
        self.test: list[Path] = []

    def open(self, folder: Path) -> None:
        self.folder = folder
        files = sorted(folder.glob("[0-9]*.flac"))
        self.test = files[MINE_CHECK // 2 :: MINE_CHECK]
        self.train = [f for f in files if f not in self.test]

    def add(self, recordings: list[Path], folder: Path) -> None:
        import numpy as np
        import soundfile as sf

        if recordings:
            now("Cutting your recordings into phrases")
        clips = []
        for file in recordings:
            found = cut_phrases(load_recording(file, self.RATE), self.RATE)
            print(f"Your recording {file.name}: {len(found)} times the wake word", flush=True)
            clips += found
        if recordings and len(clips) < 3:
            raise RuntimeError("it found the wake word less than 3 times in your recordings. Say it at least 10 times, with a second of quiet after each.")
        if folder.exists():
            shutil.rmtree(folder)
        if clips:
            folder.mkdir(parents=True)
            for i, clip in enumerate(clips):
                sf.write(folder / f"{i:03}.flac", clip, self.RATE)
        self.open(folder)
        if clips:  # what Chatterbox copies the voice from
            long = np.concatenate([sf.read(f, dtype="float32")[0] for f in self.train])
            sf.write(folder / "voice.wav", np.resize(long, max(len(long), 6 * self.RATE))[: 15 * self.RATE], self.RATE)

    def mark(self) -> str:
        """Changes when the recordings do."""
        return hashlib.sha1(b"".join(f.read_bytes() for f in self.train)).hexdigest()[:12] if self.train else ""

    def say(self, name: str, speed: float, rate: int):  # type: ignore[no-untyped-def]
        """A bit faster or slower each time, so a few recordings go further."""
        import soundfile as sf
        import soxr

        audio, had = sf.read(self.folder / name, dtype="float32")
        return soxr.resample(audio, had * min(1.1, max(0.9, speed)), rate)


# --- Piper -----------------------------------------------------------------------------------------------------------


class Piper:
    """Loads Piper voice files once, and says text with them."""

    def __init__(self) -> None:
        self._voices: dict[str, object] = {}
        self._load = threading.Lock()
        self._spell = threading.Lock()  # espeak, which turns text into sounds, does one text at a time

    def forget(self) -> None:
        """Gives back the memory. The next clip loads them again."""
        with self._load:
            self._voices.clear()

    @staticmethod
    def files(name: str) -> tuple[str, str]:
        from huggingface_hub import hf_hub_download

        lang, speaker, quality = name.split("-")
        base = f"{lang.split('_')[0]}/{lang}/{speaker}/{quality}/{name}.onnx"
        model, config = (hf_hub_download("rhasspy/piper-voices", base + end) for end in ("", ".json"))
        return model, config

    @classmethod
    def speakers(cls, name: str) -> int:
        return int(json.loads(Path(cls.files(name)[1]).read_text(encoding="utf-8")).get("num_speakers") or 1)

    def voice(self, name: str):  # type: ignore[no-untyped-def]
        with self._load:
            if name not in self._voices:
                from piper_tts import PiperVoice

                model, config = self.files(name)
                self._voices[name] = PiperVoice.load(model, config_path=config)
            return self._voices[name]

    def say(self, name: str, speaker: int, text: str, speed: float, rate: int, seed: str = ""):  # type: ignore[no-untyped-def]
        """float32 mono at `rate`. `seed` picks how lively this clip is, so one speaker doesn't always sound the same."""
        import numpy as np
        import soxr
        from piper_tts import SynthesisConfig

        voice = self.voice(name)
        r = np.random.default_rng(int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16))
        how = SynthesisConfig(
            speaker_id=speaker if voice.config.num_speakers > 1 else None,
            length_scale=float(voice.config.length_scale / speed),
            noise_scale=float(r.uniform(0.5, 0.9)),
            noise_w_scale=float(r.uniform(0.6, 1.0)),
        )
        with self._spell:
            sentences = voice.phonemize(text)
        parts = [voice.phoneme_ids_to_audio(voice.phonemes_to_ids(s), how) for s in sentences if s]
        if not parts:
            raise ValueError(f"nothing to say in {text!r}")
        parts = [p[0] if isinstance(p, tuple) else p for p in parts]
        return soxr.resample(np.concatenate(parts).astype(np.float32), voice.config.sample_rate, rate)


# --- Kokoro ----------------------------------------------------------------------------------------------------------


def download(name: str) -> str:
    """One of KOKORO_FILES, downloaded once into voices/ and checked."""
    import urllib.request

    path = HERE / "voices" / name
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        part = path.with_name(name + ".part")
        part.unlink(missing_ok=True)
        with downloads(path.parent), urllib.request.urlopen(KOKORO_URL + name, timeout=60) as web, open(part, "wb") as f:  # it never waits forever
            shutil.copyfileobj(web, f)
        with open(part, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != KOKORO_FILES[name]:
                part.unlink()
                raise RuntimeError(f"{name} didn't download properly. Run it again.")
        os.replace(part, path)
    return str(path)


class KokoroVoices:
    def __init__(self) -> None:
        self._kokoro = None
        self._load = threading.Lock()

    def engine(self):  # type: ignore[no-untyped-def]
        with self._load:
            if self._kokoro is None:
                now("Loading the Kokoro voices")
                from kokoro_onnx import Kokoro

                self._kokoro = Kokoro(*(download(name) for name in KOKORO_FILES))
            return self._kokoro

    def forget(self) -> None:
        with self._load:
            self._kokoro = None

    def names(self) -> list[str]:
        """The English voices to train with."""
        return [v for v in self.engine().get_voices() if v[0] in "ab" and f"kokoro:{v}" not in CHECK_VOICES]

    def say(self, name: str, text: str, speed: float, rate: int, seed: str = "", mix: bool = True):  # type: ignore[no-untyped-def]
        """float32 mono at `rate`. Kokoro says the same thing the same way every time, so `mix` blends in a bit of another
        voice, picked by `seed`: that makes many more speakers out of its few."""
        import numpy as np
        import soxr

        engine = self.engine()
        style = engine.get_voice_style(name)
        if mix:
            r = np.random.default_rng(int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16))
            part = float(r.uniform(0, 0.45))
            style = (1 - part) * style + part * engine.get_voice_style(str(r.choice(self.names())))
        audio, made = engine.create(text, voice=style.astype(np.float32), speed=speed, lang="en-us" if name[0] == "a" else "en-gb")
        return soxr.resample(np.asarray(audio, np.float32), made, rate)


# --- Chatterbox ------------------------------------------------------------------------------------------------------


class Chatterbox:
    """Talks to chatterbox_voices.py, which runs in its own .venv-chatterbox (make.ps1 installs it). If that stops, hangs or
    fills the graphics card, it is started again, so one bad clip doesn't cost the whole run."""

    PATIENCE = 180  # seconds for one clip; normally it takes half a second
    START = 300  # seconds to start; normally half a minute
    DOWNLOAD = 3 * 3600  # seconds to get its voices ready: the first time it downloads several GB
    TRIES = 3
    STARTS = 20  # in one run; more means something is really wrong

    def __init__(self) -> None:
        self._job = None
        self._turn = threading.RLock()  # one clip at a time
        self._voices: list[str] = []
        self._rate = 0
        self._starts = 0
        self._broken = ""  # why it was given up, so the clips that still wait don't all try again

    def _start(self) -> None:
        import subprocess

        python = HERE / ".venv-chatterbox" / "Scripts" / "python.exe"
        if not python.exists():
            raise RuntimeError("Chatterbox isn't installed. make.ps1 installs it, or leave it out: -Voices \"piper, kokoro\"")
        self._starts += 1
        now("Starting Chatterbox")
        (HERE / "data").mkdir(exist_ok=True)
        with open(HERE / "data" / "chatterbox.log", "a" if self._voices else "w", encoding="utf-8") as log:
            self._job = subprocess.Popen([str(python), str(HERE / "chatterbox_voices.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=log, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1", "NUMBA_CACHE_DIR": str(HERE / "data" / "numba")})
            # NUMBA_CACHE_DIR: a package keeps files next to itself, and where Windows doesn't allow that it tries forever
        self._read(self.START)
        with downloads(hub("kyutai/tts-voices"), hub("ResembleAI/chatterbox-turbo")):
            ready = self._read(self.DOWNLOAD)
        self._voices, self._rate = ready["voices"], ready["rate"]

    def _read(self, patience: float | None = None) -> dict:
        watch = threading.Timer(patience, self._kill, [self._job]) if patience else None
        if watch:
            watch.daemon = True
            watch.start()
        try:
            while line := self._job.stdout.readline():
                got = json.loads(line)
                if "now" not in got:
                    break
                now(got["now"])
        finally:
            if watch:
                watch.cancel()
        if not line:
            raise RuntimeError("it stopped (details: data\\chatterbox.log)")
        if "error" in got:
            raise RuntimeError(got["error"])
        return got

    @staticmethod
    def _kill(job) -> None:  # type: ignore[no-untyped-def]
        """The .venv's python.exe starts the real one, so both have to go."""
        import subprocess

        subprocess.run(["taskkill", "/T", "/F", "/PID", str(job.pid)], capture_output=True)

    def _ask(self, **what) -> dict:  # type: ignore[no-untyped-def]
        with self._turn:
            for left in reversed(range(self.TRIES)):
                if self._broken:
                    raise RuntimeError(self._broken)
                try:
                    if self._job is None:
                        self._start()
                    self._job.stdin.write(json.dumps(what) + "\n")
                    self._job.stdin.flush()
                    return self._read(self.PATIENCE)
                except (RuntimeError, OSError, ValueError) as e:
                    if self._job is None:  # not installed
                        raise
                    self.stop(now=True)
                    if not left or self._starts >= self.STARTS:
                        full = "out of memory" in str(e).lower()
                        self._broken = ("Chatterbox: " + ("the graphics card is full. Close games and other programs that use it, or turn Chatterbox off"
                                           if full else str(e)) + ". Clips that are done are kept, so the next try is faster.")
                        raise RuntimeError(self._broken) from None
                    print(f"Chatterbox: {str(e)[:200]}. Starting it again...", flush=True)
            raise AssertionError

    def names(self) -> list[str]:
        with self._turn:
            if not self._voices:
                try:
                    self._start()
                except RuntimeError as e:
                    self.stop(now=True)
                    raise RuntimeError(f"Chatterbox didn't start: {e}") from None
            return self._voices

    def say(self, name: str, text: str, rate: int, seed: str = ""):  # type: ignore[no-untyped-def]
        """float32 mono at `rate`. It picks its own speed; the trainer makes clips faster and slower anyway."""
        import base64

        import numpy as np
        import soxr

        number = int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16) % 2**31
        clips = []
        for more in range(4):  # now and then it adds sounds or says nothing: then the clip is too long or too short
            own = {"file": str((MINE.folder / "voice.wav").resolve())} if name.startswith("mine-") else {}
            got = self._ask(voice=name, text=text, seed=(number + more) % 2**31, **own)
            clips.append(np.frombuffer(base64.b64decode(got["audio"]), np.float32))
            if 0.3 < len(clips[-1]) / self._rate < 0.9 + 0.1 * len(text):
                break
        else:
            clips.append(min((c for c in clips if len(c) > 0.3 * self._rate), key=len, default=clips[-1]))
        return soxr.resample(clips[-1], self._rate, rate)

    def stop(self, now: bool = False) -> None:
        """Gives back its memory on the graphics card, which the training needs."""
        import subprocess

        with self._turn:
            job, self._job = self._job, None
            if job is None:
                return
            try:
                job.stdin.close()  # then it ends by itself
            except OSError:
                pass
            try:
                job.wait(timeout=0.1 if now else 30)
            except subprocess.TimeoutExpired:
                self._kill(job)
                job.wait(timeout=30)
            job.stdout.close()


PIPER = Piper()
KOKORO = KokoroVoices()
CHATTERBOX = Chatterbox()
MINE = Mine()


def say(voice: str, text: str, speed: float, rate: int, seed: str = ""):  # type: ignore[no-untyped-def]
    """`voice`: "kokoro:<name>", "chatterbox:<name>", "mine:<mark>:<file>" or "<Piper file>#<speaker>"."""
    if voice.startswith("mine:"):
        return MINE.say(voice.split(":")[2], speed, rate)
    if voice.startswith("kokoro:"):
        return KOKORO.say(voice.split(":")[1], text, speed, rate, seed, mix=voice not in CHECK_VOICES)
    if voice.startswith("chatterbox:"):
        return CHATTERBOX.say(voice.split(":")[1], text, rate, seed)
    name, speaker = voice.split("#")
    return PIPER.say(name, int(speaker), text, speed, rate, seed)


# --- How much two phrases sound alike -------------------------------------------------------------------------------

VOWELS = set("aeiouyæɐɑɒɔəɚɛɜɝɪʊʌᵻ")
PAIRS = {frozenset(p) for p in ("kɡ", "pb", "td", "ɾt", "ɾd", "fv", "sz", "ʃʒ", "θð")}  # made the same way, with and without voice


def sounds(texts: list[str]) -> list[str]:
    """The sounds in each text, one letter per sound, the way the voices say it. Knows made-up words too."""
    from piper.phonemize_espeak import EspeakPhonemizer

    espeak = EspeakPhonemizer()
    return ["".join(c for s in espeak.phonemize("en-us", t) for part in s for c in part if c.isalpha() and c not in "ˈˌː") for t in texts]


def sound_distance(text: str, wake: str) -> float:
    """How many sounds differ between `wake` and the part of `text` closest to it. Sounds that are much alike count half."""

    def cost(a: str, b: str) -> float:
        return 0.0 if a == b else 0.5 if frozenset((a, b)) in PAIRS or (a in VOWELS and b in VOWELS) else 1.0

    row = [float(j) for j in range(len(wake) + 1)]
    best = row[-1]
    for t in text:
        new = [0.0]
        for j, w in enumerate(wake, 1):
            new.append(min(row[j] + 1, new[j - 1] + 1, row[j - 1] + cost(t, w)))
        row, best = new, min(best, new[-1])
    return best


def practice(phrases: list[str], ways: list[str]) -> list[float]:
    """How much of the practice each phrase in --ignore gets: the closer it sounds to the wake word, the more."""
    said = sounds([*phrases, *ways])
    wake = said[len(phrases) :]
    return [1 / max(0.5, min(sound_distance(t, w) for w in wake)) ** 2 for t in said[: len(phrases)]]


# --- LiveKit's tools, with the free voices ---------------------------------------------------------------------------


def replace(where, name: str, new) -> None:  # type: ignore[no-untyped-def]
    if not hasattr(where, name):
        raise SystemExit(
            f"LiveKit changed its trainer: {where.__name__}.{name} is gone, so this maker needs an update.\n"
            "Until then, use the last version that worked (README: 'If an update breaks it')."
        )
    setattr(where, name, new)


def engines(text: str) -> list[str]:
    """The voice engines in --voices."""
    picked = [w.lower() for w in words(text)]
    if wrong := [w for w in picked if w not in ENGINES]:
        raise RuntimeError(f"there are no voices called {', '.join(wrong)}. There are: {', '.join(ENGINES)}")
    return [e for e in ENGINES if e in picked] or ENGINES


def use_free_voices(ways: list[str], use: list[str] = ENGINES, skip: str = "", pauses: bool = False) -> None:
    """Swaps LiveKit's paid voices for free ones. `ways`: how the voices read the phrase. `use`: which engines.
    `skip`: which of the similar words that were found it doesn't practise with, or "all". `pauses`: also practise it said slowly."""
    from importlib import import_module

    import numpy as np
    import soundfile as sf
    from livekit_wakeword_bench.scaffold import positive_texts
    from livekit_wakeword_bench.voices import Voice

    from livekit.wakeword_train import loop, pipeline

    # import_module: the package also has functions called generate and preview, which hide the files of that name
    generate, preview, tts = (import_module(f"livekit_wakeword_bench.{m}") for m in ("generate", "preview", "tts"))

    def load_voices(path=None, models=None):  # type: ignore[no-untyped-def]
        voices = []
        if "piper" in use:
            now("Checking the Piper voices")
            with downloads(hub("rhasspy/piper-voices")):
                voices += [
                    Voice(model=group, id=f"{name}#{i}", name=f"{name}-{i}", gender="unknown",
                          accent="UK" if name.startswith("en_GB") else "US", accent_detail="")
                    for group, names in GROUPS.items() if not models or group in models
                    for name in names for i in range(Piper.speakers(name))
                ]
        if "kokoro" in use and (not models or KOKORO_GROUP in models):
            voices += [
                Voice(model=KOKORO_GROUP, id=f"kokoro:{v}", name=v, gender="female" if v[1] == "f" else "male",
                      accent="UK" if v[0] == "b" else "US", accent_detail="")
                for v in KOKORO.names()
            ]
        if "chatterbox" in use and (not models or CHATTERBOX_GROUP in models):
            voices += [
                Voice(model=CHATTERBOX_GROUP, id=f"chatterbox:{v}", name=v, gender="unknown", accent="many", accent_detail="")
                for v in CHATTERBOX.names()
            ]
        return voices

    slow = {plain(v) for w in ways for v in with_pauses(w)} if pauses else set()  # the texts that get pauses

    class Synthesizer(tts.Synthesizer):
        def cache_path(self, req):  # type: ignore[no-untyped-def]
            path = super().cache_path(req)  # the slow clip of a text is not its clip without --pauses
            return path.with_stem(path.stem + "-slow2") if plain(req.text) in slow else path

        async def synthesize(self, req, load=True):  # type: ignore[no-untyped-def]
            paused = plain(req.text) in slow
            path = self.cache_path(req)
            if path.exists():
                return sf.read(path, dtype="float32")[0] if load else np.zeros(0, np.float32)

            def make():  # type: ignore[no-untyped-def]
                for more in range(3):  # a clip without sound would teach it nothing
                    one = say_slowly if paused and not req.voice.startswith(("chatterbox:", "mine:")) else say
                    audio = one(req.voice, req.text, req.speed, self.sample_rate, seed=req.key() + "+" * more)
                    if len(audio) > 0.15 * self.sample_rate and np.isfinite(audio).all() and np.abs(audio).max() > 1e-3:
                        break
                else:
                    raise RuntimeError(f"the voice {req.voice} can't say {req.text!r}")
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_name(path.stem + ".part.flac")
                sf.write(part, audio, self.sample_rate)
                os.replace(part, path)
                return audio

            async with self._sem:
                return await asyncio.to_thread(make)

    class Samples(Synthesizer):
        def __init__(self, *more, **named):  # type: ignore[no-untyped-def]
            now("Making the samples")
            super().__init__(*more, **named)

    replace(generate, "Synthesizer", Synthesizer)
    replace(preview, "Synthesizer", Samples)
    replace(generate, "load_voices", load_voices)

    skipped = {p.lower() for p in words(skip)}
    synth_all = generate.Generator._synth_all

    async def _synth_all(self, plans, progress=None):  # type: ignore[no-untyped-def]
        """Never has all voice engines in memory: first Chatterbox (slow, on the graphics card) with Kokoro, then Piper.
        Only the order changes, not the clips."""
        plans = [p for p in plans if p.utt is not None]
        first = [p for p in plans if p.voice.id.startswith(("chatterbox:", "kokoro:"))]
        last = [p for p in plans if not p.voice.id.startswith(("chatterbox:", "kokoro:"))]

        def after(before):  # type: ignore[no-untyped-def]
            return progress and (lambda stage, done, total: progress(stage, before + done, len(plans)))

        failed = await synth_all(self, first, after(0))
        CHATTERBOX.stop()
        KOKORO.forget()
        return failed | await synth_all(self, last, after(len(first)))

    replace(generate.Generator, "_synth_all", _synth_all)
    plan = generate.Generator.plan

    def _plan(self, split, spec):  # type: ignore[no-untyped-def]
        import random

        plans = plan(self, split, spec)
        others = [v for v in self._voices_for(split) if v.model != CHATTERBOX_GROUP]
        if others:
            r = random.Random(f"letters:{split}")
            for p in plans:
                if p.category == "positive" and p.voice.model == CHATTERBOX_GROUP and has_letters(p.utt.text):
                    p.voice = self._pick_voice(r, others)
        if not MINE.train:
            return plans
        r, mark = random.Random(f"mine:{split}"), MINE.mark()
        clone = Voice(model=CHATTERBOX_GROUP, id=f"chatterbox:mine-{mark}", name="mine", gender="unknown", accent="mine", accent_detail="")
        for p in plans:
            if p.category == "positive":
                if r.random() < MINE_SHARE:
                    name = r.choice(MINE.train).name
                    p.voice = Voice(model="mine/recordings", id=f"mine:{mark}:{name}", name=name, gender="unknown", accent="mine", accent_detail="")
                    p.utt = generate.Utterance([ways[0]], 0, "isolated", ways[0])
            elif p.utt is not None and p.voice.model == CHATTERBOX_GROUP and r.random() < MINE_CLONE:
                p.voice = clone
        return plans

    replace(generate.Generator, "plan", _plan)

    class TextSampler(generate.TextSampler):
        """Gives the phrases in --ignore their IGNORE_SHARE, and never teaches a way to say the wake word as a mistake:
        for "hey robot", LiveKit makes "robot" one, but it can be another way to say it."""

        def __init__(self, wake_word, positive_texts, hard_negatives, *more):  # type: ignore[no-untyped-def]
            now("Choosing what the voices will say")
            super().__init__(wake_word, positive_texts, hard_negatives, *more)
            mine = set(hard_negatives)
            same = sound_same([p for p, _ in self.adv], ways)
            keep = [i for i, (p, _) in enumerate(self.adv)
                    if p in mine or not (skip == "all" or p.lower() in skipped or p in same or says_any(p, ways))]
            self.adv, self.adv_weights = [self.adv[i] for i in keep], [self.adv_weights[i] for i in keep]
            for name in ("filler", "carrier_after", "carrier_before"):
                setattr(self, name, [t for t in getattr(self, name) if not says_any(t, ways)])
            count = sum(p in mine for p, _ in self.adv)
            rest = sum(w for w, (p, _) in zip(self.adv_weights, self.adv) if p not in mine)
            if count and rest:
                # LiveKit may find only a few phrases itself (one for a word that's not in its dictionary): they get no more than their part
                share = max(IGNORE_SHARE, count / len(self.adv))
                close = practice([p for p, _ in self.adv], ways)
                each = rest * share / (1 - share) / sum(c for c, (p, _) in zip(close, self.adv) if p in mine)
                self.adv_weights = [each * c if p in mine else w for c, w, (p, _) in zip(close, self.adv_weights, self.adv)]
            # Each similar word shares its part with the same word after the other ways to start
            more = {p: other_ways(p, wake_word, ways) for p, _ in self.adv if p not in mine}
            every = [v for found in more.values() for v in found]
            same = sound_same(every, ways) if every else set()
            adv = []
            for (p, d), w in zip(self.adv, self.adv_weights):
                all_ways = [p] + [v for v in more.get(p, []) if v not in mine and v not in same and not says_any(v, ways)]
                adv += [((v, d), w / len(all_ways)) for v in all_ways]
            if pauses:  # as often as the wake word itself, so a pause never says which of the two it is
                adv = [((v, d), w * part) for (p, d), w in adv for v, part in
                       [(p, 1 - len(with_pauses(p)) / 8)] + [(v, 1 / 8) for v in with_pauses(p)]]
                slow.update(plain(v) for (p, _), _ in adv for v in [p] if ". " in p)
            self.adv, self.adv_weights = [a for a, _ in adv], [w for _, w in adv]

    replace(generate, "TextSampler", TextSampler)
    # LiveKit uses the clips of the last time again if the words are the same, also when they were shared out in another way or have other voices
    stale, clips, recipe = pipeline._stale, pipeline._generate, f"{PRACTICE}, {'+'.join(use)}"
    if skip:
        recipe += f", without {', '.join(sorted(skipped))}"
    if pauses:
        recipe += ", with pauses 2"
    if any(map(has_letters, ways)):
        recipe += ", letters 1"
    if MINE.train:
        recipe += f", my voice 2 {MINE.mark()}"

    def _stale(out, *more):  # type: ignore[no-untyped-def]
        made = out / "practice.txt"
        same = made.exists() and made.read_text() == recipe
        return stale(out, *more) or (None if same else "the practice changed")

    def _generate(config, out, *more, **counts):  # type: ignore[no-untyped-def]
        (out / "practice.txt").unlink(missing_ok=True)  # so clips of a run that was stopped halfway never count as done
        clips(config, out, *more, **counts)
        (out / "practice.txt").write_text(recipe)

    replace(pipeline, "_stale", _stale)
    replace(pipeline, "_generate", _generate)
    replace(generate, "speed_kwargs", lambda model, speed: {"speed": speed})  # all of them can speak faster or slower
    # they read plain text (espeak knows how to say made-up words too), and need no LiveKit account
    replace(pipeline, "phoneme_steered", lambda config: False)
    replace(pipeline, "phrase_problems", lambda config: [])
    replace(pipeline, "_check_tts_access", lambda config: None)
    for name in ("n_adv", "workers"):
        if not hasattr(loop.TrainConfig, name):
            replace(loop.TrainConfig, name, None)  # stops, and says so
    if pauses:
        longer_window()
        os.environ["WAKEWORD_LONGER"] = "1"  # for the helper that prepares the clips: it is a new process, see the end of this file
    train = loop.train

    def _train(det, data, cfg, **more):  # type: ignore[no-untyped-def]
        wait_for_memory(9)
        now("Loading the clips")
        if len(data) == 1:
            data = data[0]  # from a list, the training and each of its helpers load all clips; like this they share them from the disk
        # LiveKit uses 6 helpers to prepare the clips, about 2 GB each; with one, training took 24 minutes instead of 20
        return train(det, data, dataclasses.replace(cfg, n_adv=ALIKE_ROWS, workers=1), **more)

    replace(loop, "train", _train)
    # all ways take turns ("Hey Robot", "Robot", "Hey Robot!", "Robot!"...), so the few samples of `listen` have each of them
    forms = [positive_texts(w) + (with_pauses(w) if pauses else []) for w in ways]
    texts = [t for turn in zip_longest(*forms) for t in turn if t]
    replace(pipeline, "_positive_texts", lambda config, steered: texts)
    for key in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        os.environ[key] = "not-used"


def config_for(a: argparse.Namespace):  # type: ignore[no-untyped-def]
    from livekit.wakeword_train.config import WakeWordConfig, slug

    # A relative folder on purpose: with a full Windows path, LiveKit's clip cache replaces the folder with the voices.
    os.chdir(HERE)
    return WakeWordConfig(
        wakeword=a.phrase, hard_negatives=ignored(a.ignore, [a.phrase, *spellings(a)]), output_dir=Path("models"), data_dir=Path("data") / slug(a.phrase),
        concurrency=max(2, (os.cpu_count() or 4) // 2), steps=a.steps,
        n_positive=round(1000 * a.clips), n_confusable=round(1000 * a.clips * ALIKE_CLIPS), n_sentence=round(300 * a.clips),
    )


def listen(a: argparse.Namespace) -> None:
    from livekit.wakeword_train.pipeline import preview_speech

    clips = preview_speech(config_for(a), n=a.samples)
    folder = {c.path.parent for c in clips if c.path}
    print(f"\n{sum(c.path is not None for c in clips)} samples in {', '.join(str(f.resolve()) for f in folder)}")
    print("Play them. Said wrong? Spell it the way it sounds, for example: -Say \"hey gladdos\"  (maker.py: --say)")
    now("Looking for similar words")
    if a.skip != "all" and (found := similar(a.phrase, spellings(a), ignored(a.ignore, [a.phrase, *spellings(a)]))):
        print(f"Similar words: {', '.join(found)}")
        print("It learns not to wake up for these. Leave some out with -Skip \"hey rabbit, hey robert\", or all with -Skip all  (maker.py: --skip)")


def more_sensitive(path: Path, score: float) -> None:
    """Moves the model's scores so that `score` becomes 0.5. Apps wake up at 0.5, and most have no setting for it."""
    import math

    import onnx
    from onnx import numpy_helper

    model = onnx.load(str(path))
    bias = [i for i in model.graph.initializer if i.name == "head.out.bias"]
    if len(bias) != 1:
        print("LiveKit changed its model files, so this one keeps LiveKit's own sensitivity.")
        return
    old = numpy_helper.to_array(bias[0])
    bias[0].CopyFrom(numpy_helper.from_array((old + math.log((1 - score) / score)).astype(old.dtype), bias[0].name))
    # BYD Destroyer Assistant reads this, so its own strictness setting can start from it instead of adding to it
    for old_note in [p for p in model.metadata_props if p.key == "strictness"]:
        model.metadata_props.remove(old_note)
    model.metadata_props.add(key="strictness", value=f"{score:g}")
    onnx.checker.check_model(model)
    part = path.with_suffix(".part")
    onnx.save(model, str(part))
    os.replace(part, path)


def make(a: argparse.Namespace) -> None:
    import logging
    import time

    import torch

    from livekit.wakeword_train.loop import default_device
    from livekit.wakeword_train.pipeline import run_setup, run_train

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for noisy in ("httpx", "httpcore", "huggingface_hub", "fsspec"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    device = default_device()
    print(f"Training on: {torch.cuda.get_device_name(0) if device == 'cuda' else device}"
          + ("  (no graphics card found: this will be very slow)" if device == "cpu" else ""), flush=True)
    last = {"at": 0.0, "stage": ""}

    def progress(stage: str, done: int, total: int) -> None:
        at = time.time()
        if stage != last["stage"] or at - last["at"] > 15 or (total and done == total):
            last.update(at=at, stage=stage)
            print(f"  {stage}: {f'{done}/{total}' if total else '...'}", flush=True)
            if stage in ("calibrate", "export"):
                now({"calibrate": "Measuring how often it wakes up by mistake", "export": "Saving the file"}[stage])

    config = config_for(a)
    if (free := shutil.disk_usage(HERE).free / 1e9) < 5:
        raise RuntimeError(f"there is only {free:.1f} GB of free space on this disk. It needs at least 5 GB.")
    wait_for_memory(11)
    if os.name == "nt":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # the PC stays awake until this is done
    now("Checking LiveKit's base model and noise recordings")
    t = time.time()
    run_setup(config, progress=progress)
    CHATTERBOX.stop()
    PIPER.forget()
    KOKORO.forget()
    print(f"Voices ready ({(time.time() - t) / 60:.1f} min)", flush=True)
    now("Loading LiveKit's base model")
    t = time.time()
    model = run_train(config, progress=progress)
    more_sensitive(Path(model), a.sensitivity)
    print(f"\nTrained in {(time.time() - t) / 60:.1f} min: {Path(model).resolve()}", flush=True)
    a.model = str(model)
    save_results(a)  # already now, so results of an older file with this name are never shown for the new one
    try:
        check(a)
    except Exception as e:  # noqa: BLE001 - the wake word is made and works without a test
        print(f"\nIt's made, but the test didn't work: {type(e).__name__}: {e}", flush=True)


# --- the quick check -------------------------------------------------------------------------------------------------


def save_results(a: argparse.Namespace, results: dict[str, dict[str, list[int]]] | None = None) -> None:
    """models/hey_robot.json, next to the model: what it was tested with and how it did, for the window (app)."""
    from datetime import datetime

    path = Path(a.model).with_suffix(".json")
    data = {"phrase": a.phrase, "say": a.say, "ignore": a.ignore}
    if a.command == "make":
        data |= {"sensitivity": a.sensitivity, "voices": ", ".join(engines(a.voices)), "clips": a.clips, "pauses": a.pauses, "mine": len(MINE.train)} | ({"skip": a.skip} if a.skip else {})
    else:  # a check doesn't know how the model was made, but an earlier make wrote it down
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            data |= {k: old[k] for k in ("sensitivity", "voices", "clips", "pauses", "mine", "skip") if k in old}
        except (OSError, ValueError, TypeError):
            pass
    if results:
        data |= {"tested": datetime.now().strftime("%Y-%m-%d %H:%M"), "results": results}
    try:
        path.write_text(json.dumps(data, indent=1), encoding="ascii")
    except OSError as e:
        print(f"Couldn't save the results: {e}")


def check(a: argparse.Namespace) -> None:
    """Voices that were not used for training say the phrase, sound-alikes and everyday sentences, clean and with noise."""
    import numpy as np
    from livekit_wakeword_bench.text import FILLER_SPEECH, adversarial_phrases

    from livekit.wakeword import WakeWordModel
    from livekit.wakeword_train.data import noise_pool

    os.chdir(HERE)
    now("Loading the wake word and the noise recordings")
    model = WakeWordModel(models=[a.model])
    noise = noise_pool()
    r = np.random.default_rng(7)

    def score(audio, snr) -> float:  # type: ignore[no-untyped-def]
        x = np.concatenate([np.zeros(RATE * 2, np.float32), audio, np.zeros(RATE, np.float32)])
        x = x / (np.abs(x).max() + 1e-9) * 0.4
        if snr is not None:
            at = int(r.integers(0, len(noise) - len(x)))
            n = np.asarray(noise[at : at + len(x)], np.float32)
            x = x + n * np.sqrt((audio**2).mean() * (0.4 / (np.abs(audio).max() + 1e-9)) ** 2 / ((n**2).mean() + 1e-9) / 10 ** (snr / 10))
        model.reset()
        return max(list(model.predict(x[i : i + STEP].astype(np.float32)).values())[0] for i in range(0, len(x), STEP))

    said = [t for s in spellings(a) for t in (s, s + "!", s + "?")]
    alike = [p for p, _ in adversarial_phrases(a.phrase) if not says_any(p, spellings(a))][:40] + words(a.ignore)
    sets = {"the wake word": said * 4, "words that sound like it": alike, "everyday sentences": FILLER_SPEECH[:40]}
    todo = [(what, v, t, i) for what, texts in sets.items() for v in CHECK_VOICES for i, t in enumerate(texts)]
    results = {what: {"quiet": [0, 0], "noisy": [0, 0]} for what in sets}  # [woke up, times]
    for done, (what, v, t, i) in enumerate(todo):
        if done % 20 == 0:
            print(f"  check: {done}/{len(todo)}", flush=True)
        audio = say(v, t, float(r.uniform(0.85, 1.2)), RATE, seed=f"{v}{t}{i}")
        for where, snr in (("quiet", None), ("noisy", 5.0)):
            results[what][where][0] += int(score(audio, snr) >= 0.5)
            results[what][where][1] += 1
    if MINE.test:
        mine = results["your own voice"] = {"quiet": [0, 0], "noisy": [0, 0]}
        for f in MINE.test:
            audio = MINE.say(f.name, 1.0, RATE)
            for where, snr in (("quiet", None), ("noisy", 5.0)):
                mine[where][0] += int(score(audio, snr) >= 0.5)
                mine[where][1] += 1
    save_results(a, results)
    print(f"\nQuick check of {Path(a.model).name}, with {len(CHECK_VOICES)} voices it never heard (a score of 0.5 wakes it):")
    for what, places in results.items():
        for where, (n, total) in places.items():
            print(f"  {what}, {where}: woke up {n} of {total} times")
    print("How well it hears you in your room or car, only a real try can tell.")


def main() -> None:
    p = argparse.ArgumentParser(description="Free LiveKit WakeWord 2 models with free voices")
    p.add_argument("command", choices=["listen", "make", "check"])
    p.add_argument("phrase", help='the wake word, e.g. "hey robot"')
    p.add_argument("--say", default="", help='how the voices should read it, if they say it wrong or there are several ways; commas between')
    p.add_argument("--ignore", default="", help='phrases that must not wake it, commas between, e.g. "hey rabbit, robert"')
    p.add_argument("--skip", default="", help='similar words it found by itself (listen shows them) that it should not practise with, commas between; or all')
    p.add_argument("--voices", default="", help=f"which voices to train with, commas between; all if left out: {', '.join(ENGINES)}")
    p.add_argument("--mine", default="", help="your own recordings of the phrase, said at least 10 times with a pause after each; | between files")
    p.add_argument("--pauses", action="store_true", help="also practise the phrase said slowly, with pauses between the words")
    p.add_argument("--clips", type=float, default=CLIPS, help="more (3) or fewer (1) voice clips")
    p.add_argument("--sensitivity", type=float, default=SENSITIVITY, help="0.5 = LiveKit's own; lower wakes up more easily")
    p.add_argument("--steps", type=int, default=5000, help="training steps")
    p.add_argument("--samples", type=int, default=8, help="listen: how many samples")
    p.add_argument("--model", default="", help="check: the .onnx to check")
    a = p.parse_args()
    a.phrase = " ".join(a.phrase.split())
    a.skip = " ".join(a.skip.lower().split())
    if not any(c.isalpha() for c in a.phrase):
        p.error("type a phrase made of letters")
    if not 0.1 <= a.sensitivity <= 0.9:
        p.error("--sensitivity goes from 0.1 (very sensitive) to 0.9")
    if a.command == "check" and not a.model:
        p.error("check needs --model")
    now("Loading LiveKit's trainer")
    try:
        from livekit.wakeword_train.config import slug

        folder = HERE / "data" / "my-voice" / slug(a.phrase)
        if a.command == "make":
            MINE.add([Path(f.strip()) for f in a.mine.split("|") if f.strip()], folder)
        elif a.command == "check":
            MINE.open(folder)
        use_free_voices(spellings(a), engines(a.voices), a.skip, a.pauses)
        {"listen": listen, "make": make, "check": check}[a.command](a)
    except RuntimeError as e:  # LiveKit's own messages say what to fix
        sys.exit(f"\nStopped: {e}")
    finally:
        CHATTERBOX.stop()


if __name__ == "__main__":
    main()
elif __name__ == "__mp_main__" and os.environ.get("WAKEWORD_LONGER"):
    longer_window()
