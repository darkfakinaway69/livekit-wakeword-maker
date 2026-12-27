# LiveKit wake word maker (free)

Type a phrase, get a [LiveKit WakeWord 2](https://github.com/livekit/livekit-wakeword) model (`.onnx`).

It runs LiveKit's own trainer. LiveKit makes its training voices with paid services; this makes them on your computer with free voice engines instead, so there is no account, no key and nothing to pay: [Piper](https://github.com/OHF-Voice/piper1-gpl) (many different speakers), [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (fewer, but very natural) and [Chatterbox Turbo](https://huggingface.co/ResembleAI/chatterbox-turbo) with the voices of [228 volunteers](https://huggingface.co/kyutai/tts-voices) (many accents). English phrases only.

<img src="docs/app.png" width="380" alt="The app: boxes for the wake word, other ways to say it and words to ignore, how easily it wakes up, and switches for the voices"> <img src="docs/results.png" width="380" alt="The app with the test results of a finished hey jarvis">

## How good is it?
We made "hey jarvis" with all three voice engines and eight names to ignore, and compared it with LiveKit's own:

| Same recordings for both (computer voices) | LiveKit's own hey jarvis | Made with this |
|---|---|---|
| Heard "hey jarvis" | 674 of 738 | 692 of 738 |
| Woke up to other names it was never taught ("hey Garrett") | 196 of 1,152 | 41 of 1,152 |
| Woke up to names on its "Don't wake up for" list ("hey Travis") | 136 of 576 | 23 of 576 |
| Woke up to other similar words | 217 of 1,506 | 167 of 1,506 |
| Woke up to normal talk | 0 of 612 | 0 of 612 |

A third each was quiet, with noise and with loud noise. It was tested with voices it never trained on, but from the same voice engines plus Windows' own voices, so real people can give other results. In quiet, similar words woke it slightly more often (43 against 36 of 502).

Always try your wake word with your own voice.

## On your PC (Windows, NVIDIA graphics card recommended)
| What it needs | |
|---|---|
| **Free memory (RAM)** | **At least 14 GB free** when you start. A PC with 32 GB is best; with 16 GB there usually isn't enough free. |
| Free disk space | About 15 GB, and 10 GB more with Chatterbox |
| Graphics card | NVIDIA recommended; without one it takes many hours |

Close games, emulators and other big programs first. If too little memory is free, it says so and waits up to 15 minutes, then stops. The voice clips it already made are kept.

The first run downloads several GB. After that a wake word takes about 45 minutes on an RTX 3060, or 30 without Chatterbox.

### The easy way
Download this project (**Code › Download ZIP**), unpack it, and double-click **Wake Word Maker.cmd**. Type your phrase, press **Listen first** to hear it, then **Make it**. The first time it asks before it downloads anything.

Two boxes are optional, with commas between the words: **Other ways to say it** (one file that wakes up to all of them, for example "hey robot" and "robot") and **Don't wake up for** (words that sound like it). **How easily should it wake up?** is best left on Balanced (0.6); change it if the wake word misses you or wakes up by mistake, and make it again. **Custom** takes your own number, from 0.1 (very easily) to 0.9 (very strictly).

**Voices to train with** turns each voice engine on or off. More kinds of voices take longer. Chatterbox needs an NVIDIA graphics card, or it takes hours.

At the bottom, **How well do your wake words work?** shows how each file in `models` did in its test, and **Test it** tests one again.

### With commands
1. Install uv (once), then open a new PowerShell window:
   ```powershell
   winget install astral-sh.uv
   ```
2. In this folder, make a few voice samples and play them:
   ```powershell
   powershell -ExecutionPolicy Bypass -File make.ps1 listen "hey robot"
   ```
   Said wrong? Spell it the way it sounds: add `-Say "hey gladdos"`. Several spellings, or several ways to say it: put commas between them, for example `-Say "hey robot, robot"`. This replaces the phrase, so put that in there too.
3. Make the wake word:
   ```powershell
   powershell -ExecutionPolicy Bypass -File make.ps1 make "hey robot"
   ```
   You get `models\hey_robot.onnx`, and a quick check of how often it woke up when it should and shouldn't. The results are kept in `models\hey_robot.json`. To check a file again: `make.ps1 check "hey robot" -Model models\hey_robot.onnx`.

Something keeps waking it? Make it again with `-Ignore "rabbit, robert"`: at least a quarter of the "don't wake up" practice then goes to those words, also as "hey rabbit" and so on, and most of it to the ones that sound closest to the wake word.

It misses you too often, or wakes up too easily? `-Sensitivity` is 0.6; 0.5 (LiveKit's own) or 0.4 wakes up more easily, 0.7 less. More voice clips: `-Clips 3`. Only some of the voices: `-Voices "piper, kokoro"`.

## Use it in BYD Destroyer Assistant
Version 1.1.12.dev-1 or newer: copy the `.onnx` to the car, then **Settings › Wake word › Wake word model › Import file**.

## Updates
Every run gets LiveKit's newest trainer by itself, so there is nothing to keep in sync.

**If an update breaks it**, use the last version that worked, for example:
```powershell
powershell -ExecutionPolicy Bypass -File make.ps1 make "hey robot" -Version 2.2.0
```

## License
This repo's code: Apache 2.0. Downloaded when it runs: LiveKit WakeWord and its dataset tool (Apache 2.0), Piper (GPL 3.0) with voices trained on LibriTTS, LibriTTS-R, VCTK and ARU (CC BY 4.0), Kokoro (Apache 2.0) through kokoro-onnx (MIT), and Chatterbox Turbo (MIT) with donated voices from Kyutai's collection (CC0). LiveKit's tool also downloads noise, room and speech recordings that have their own licenses; check those before you sell anything made with this.
