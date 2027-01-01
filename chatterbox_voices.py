"""Says text with Chatterbox Turbo, for maker.py. It has its own folder of Python packages (.venv-chatterbox), because it
needs other versions than LiveKit's trainer. It says {"started"}, then {"voices", "rate"},
and before those what it's busy with: {"now"}. After that, one JSON line in: {"voice", "text", "seed"} (and "file": a recording of another voice),
and one out: {"audio"} or {"error"}."""

import base64
import json
import os
import sys
from pathlib import Path

VOICES = "kyutai/tts-voices"  # voice-donations: volunteers who gave their voice for speech software (CC0)
answers = os.fdopen(os.dup(1), "w", encoding="utf-8")  # only the answers go there; what the packages print goes to the log
os.dup2(2, 1)


def answer(**what) -> None:  # type: ignore[no-untyped-def]
    answers.write(json.dumps(what) + "\n")
    answers.flush()


def main() -> None:
    answer(now="Loading Chatterbox's program")
    import numpy as np
    import torch
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    from huggingface_hub import snapshot_download

    answer(started=True)
    answer(now="Checking the Chatterbox voices")
    folder = Path(snapshot_download(VOICES, allow_patterns=["voice-donations/*_enhanced.wav"])) / "voice-donations"
    files = {f.stem.removesuffix("_enhanced"): f for f in sorted(folder.glob("*_enhanced.wav"))}
    if torch.cuda.is_available():
        # It needs about 4 GB. With a limit it stops with an error if it ever needs far more, where Windows would fill up the
        # PC's own memory and make everything slow.
        torch.cuda.set_per_process_memory_fraction(min(1.0, max(0.5, 6 * 2**30 / torch.cuda.get_device_properties(0).total_memory)))
    answer(now="Loading the Chatterbox model")
    model = ChatterboxTurboTTS.from_pretrained(device="cuda" if torch.cuda.is_available() else "cpu")
    loud = model.norm_loudness
    model.norm_loudness = lambda wav, *more: loud(wav, *more).astype(np.float32)  # NumPy 2 makes it float64, which the model can't use
    known: dict[str, object] = {}
    answer(voices=list(files), rate=model.sr)
    for line in sys.stdin:
        try:
            ask = json.loads(line)
            with torch.inference_mode():  # for the voice too: without it, every voice keeps over 100 MB on the graphics card
                if ask["voice"] not in known:
                    model.prepare_conditionals(str(ask.get("file") or files[ask["voice"]]))
                    known[ask["voice"]] = model.conds
                model.conds = known[ask["voice"]]
                torch.manual_seed(ask["seed"])
                audio = model.generate(ask["text"]).squeeze(0).numpy().astype(np.float32)
            answer(audio=base64.b64encode(audio.tobytes()).decode())
        except Exception as e:  # noqa: BLE001 - the maker decides what to do
            answer(error=f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
