# LiveKit wake word maker (free)

Type a phrase, get a [LiveKit WakeWord 2](https://github.com/livekit/livekit-wakeword) model (`.onnx`).

It runs LiveKit's own trainer. LiveKit makes its training voices with paid services; this makes them on your computer with free voice engines instead, so there is no account, no key and nothing to pay: [Piper](https://github.com/OHF-Voice/piper1-gpl) (many different speakers), [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (fewer, but very natural) and [Chatterbox Turbo](https://huggingface.co/ResembleAI/chatterbox-turbo) with the voices of [228 volunteers](https://huggingface.co/kyutai/tts-voices) (many accents). English phrases only.

The free voices are less varied than LiveKit's paid ones, so a model may be a bit less accurate. Always try it with your own voice.

## On your PC (Windows, NVIDIA graphics card recommended)
Needs about 15 GB of free space, and 10 GB more with Chatterbox. The first run downloads several GB; after that a wake word takes about 30 minutes on an RTX 3060.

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
