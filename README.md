# LiveKit wake word maker

Type a phrase and get a [LiveKit WakeWord 2](https://github.com/livekit/livekit-wakeword) model (`.onnx`), free and on your own Windows PC. English phrases only.

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/darkfakinaway69)

<img src="docs/app.png" width="380" alt="The app: the wake word on the left, words it should ignore on the right"> <img src="docs/results.png" width="380" alt="An example of the test results of a finished wake word">

## What you need

| | |
|---|---|
| Free memory (RAM) | **At least 11 GB free.** A PC with 32 GB is best. |
| Free disk space | About 15 GB, and 10 GB more with Chatterbox |
| Graphics card | NVIDIA recommended. Without one it takes many hours. |

A wake word takes about 50 minutes on an RTX 3060. The first run also downloads several GB.

## Make a wake word

1. Download **Wake-Word-Maker.zip** from the [newest release](https://github.com/darkfakinaway69/livekit-wakeword-maker/releases/latest), then unpack it.
2. Close games and other big programs.
3. Open **Wake Word Maker.exe** and type your phrase. If Windows warns about it (it isn't signed), choose **More info → Run anyway**.
4. Press **Listen first**, then the numbers to hear it. Sounds wrong? Spell it the way it sounds.
5. Fill in **Don't wake up for** with names that sound like it, and untick similar words you don't want in the list.
6. Do people say it slowly, or does it have letters, like "hey B Y D"? Turn on **Also learn it said slowly, with pauses**. It then also learns "hey ... B ... Y ... D". (Chatterbox sometimes says a wrong letter, so the other voices say those.) Many ways to say it? Pick more **Voice clips**. Both take longer.
7. Want it to know your voice? Record yourself saying it 10 times or more, with a second of quiet after each, then press **Add your own voice**. Any phone recording works, and it all stays on your PC. With Chatterbox on, a copy of your voice also says some of the other words, so your voice alone doesn't wake it.
8. Press **Make it**. Your wake word is in the `models` folder, and **My wake words** shows how it did.

**Tip:** similar names make the biggest difference. For "hey jarvis" that's "hey travis, hey charles, hey james". Still wakes up by mistake? Add those words and make it again. Always try it with your own voice.

**In [BYD Destroyer Assistant](https://github.com/darkfakinaway69/BYD-Destroyer-Assistant):** copy the `.onnx` to the car, then **Settings → Wake word → Wake word model → Import file**.

<details>
<summary><b>With commands</b></summary>

```powershell
winget install astral-sh.uv
```

Open a new PowerShell window in this folder, then:

```powershell
powershell -ExecutionPolicy Bypass -File make.ps1 listen "hey robot"
powershell -ExecutionPolicy Bypass -File make.ps1 make "hey robot"
powershell -ExecutionPolicy Bypass -File make.ps1 check "hey robot" -Model models\hey_robot.onnx
```

| Option | What it does |
|---|---|
| `-Say "hey robot, robot"` | Other spellings or ways to say it. Replaces the phrase, so include it too. |
| `-Ignore "rabbit, robert"` | Words that shouldn't wake it. |
| `-Skip "hey rabbit"` | Similar words from `listen` that it shouldn't learn to ignore. `-Skip all` leaves out all of them. |
| `-Sensitivity 0.6` | Lower wakes up more easily, higher less. |
| `-Clips 3` | More voice clips: 2 is normal (8,600). |
| `-Pauses` | Also learns it said slowly, with pauses ("hey... robot"). |
| `-Mine "C:\me.m4a"` | Also learns from your own recordings. Put a \| between files. |
| `-Voices "piper, kokoro"` | Only some of the voices. |

To build the window yourself, install [Rust](https://rustup.rs), run `cargo build --release` in the `app` folder, and put the `.exe` next to `make.ps1`.

</details>

<details>
<summary><b>How good is it?</b></summary>

"Hey jarvis" made with this and eight names in **Don't wake up for**, against LiveKit's own, on the same computer voices:

| | LiveKit's own | Made with this |
|---|---|---|
| Heard "hey jarvis" | 674 of 738 | 692 of 738 |
| Woke up to other names it was never taught | 196 of 1,152 | 41 of 1,152 |
| Woke up to names on its "Don't wake up for" list | 136 of 576 | 23 of 576 |
| Woke up to other similar words | 217 of 1,506 | 167 of 1,506 |
| Woke up to normal talk | 0 of 612 | 0 of 612 |

Without those names it woke up to 219 of the other names and 231 of the listed ones, more than LiveKit's own. In quiet, similar words woke it slightly more often (43 against 36 of 502). Real people can give other results.

</details>

## If an update breaks it

Every run gets LiveKit's newest trainer. To use an older one that worked:

```powershell
powershell -ExecutionPolicy Bypass -File make.ps1 make "hey robot" -Version 2.2.0
```

## Credits

This repo's code: Apache 2.0. The window is made with [Slint](https://slint.dev) (Royalty-free License 2.0). Downloaded when it runs: LiveKit WakeWord and its dataset tool (Apache 2.0), [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL 3.0) with voices trained on LibriTTS, LibriTTS-R, VCTK and ARU (CC BY 4.0), [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0) through kokoro-onnx (MIT), and [Chatterbox Turbo](https://huggingface.co/ResembleAI/chatterbox-turbo) (MIT) with [donated voices](https://huggingface.co/kyutai/tts-voices) from Kyutai's collection (CC0). LiveKit's tool also downloads recordings with their own licenses: check those before you sell anything made with this.

[![Made with Slint](https://raw.githubusercontent.com/slint-ui/slint/master/logo/MadeWithSlint-logo-light.svg)](https://slint.dev)

More apps and patches: [darkfakinaway69](https://github.com/darkfakinaway69).
