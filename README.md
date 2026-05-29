# Whisper Key

Voice-to-text tool using [whisper.cpp](https://github.com/ggerganov/whisper.cpp). Press a hotkey to start recording, press it again to stop — the transcribed text is copied to your clipboard, ready to paste.

Tested on **Ubuntu 24.04** with **Wayland** and **X11** sessions.

> **Note:** The paths `~/p/whisper.cpp` and `~/p/whisper_key` used throughout this document are just examples. You can place both projects anywhere you like — just update `config.json` accordingly.

## Prerequisites

### whisper.cpp

This program expects whisper.cpp to be already cloned and compiled. Before running, make sure you have:

1. Cloned whisper.cpp:
   ```bash
   git clone https://github.com/ggerganov/whisper.cpp.git ~/p/whisper.cpp
   ```

2. Compiled it for your hardware:
   - **NVIDIA GPU:**
     ```bash
     cd ~/p/whisper.cpp
     cmake -B build -DGGML_CUDA=ON
     cmake --build build -j$(nproc)
     ```
   - **AMD GPU:**
     ```bash
     cd ~/p/whisper.cpp
     cmake -B build -DGGML_HIPBLAS=ON
     cmake --build build -j$(nproc)
     ```
   - **CPU only:**
     ```bash
     cd ~/p/whisper.cpp
     cmake -B build
     cmake --build build -j$(nproc)
     ```

3. Downloaded a model. You can get one with:
   ```bash
   bash ~/p/whisper.cpp/models/download-ggml-model.sh large-v3-turbo
   ```
   This downloads the model to `~/p/whisper.cpp/models/`. See [whisper.cpp models](https://github.com/ggerganov/whisper.cpp#running-inference) for other available models.

### System Dependencies

```bash
sudo apt install alsa-utils wl-clipboard xclip
```

- `alsa-utils` — provides `arecord` for microphone recording
- `wl-clipboard` — provides `wl-copy` for Wayland clipboard
- `xclip` — clipboard support for X11 sessions

## Installation

Run the setup script:

```bash
cd ~/p/whisper_key
./install.sh
```

This creates a Python virtual environment and installs the required Python package (`keyboard`).

## Configuration

Edit `config.json`:

```json
{
    "whisper_cpp_path": "/home/username/p/whisper.cpp",
    "model": "models/ggml-large-v3-turbo-q8_0.bin",
    "language": "auto",
    "hotkey": "f9",
    "threads": 4,
    "use_gpu": true,
    "transcription_complete_sound": "/usr/share/sounds/freedesktop/stereo/complete.oga",
    "sample_rate": 16000,
    "channels": 1
}
```

| Setting | Description |
|---|---|
| `whisper_cpp_path` | Absolute path to your whisper.cpp directory |
| `model` | Model filename, relative to `whisper_cpp_path` |
| `language` | Speech language: `"auto"` for auto-detect, or a code like `"en"`, `"ru"`, `"az"`, etc. |
| `hotkey` | Key or key combination to toggle recording (see below) |
| `threads` | Number of CPU threads for whisper decoding |
| `use_gpu` | Use GPU acceleration. If `true` and GPU fails for any reason, falls back to CPU automatically |
| `transcription_complete_sound` | Path to a sound file played after transcription. Falls back to terminal bell if `paplay` or the file is missing |
| `sample_rate` | Audio sample rate (16000 is standard for whisper) |
| `channels` | Audio channels (1 = mono) |

### Hotkey Configuration

The `hotkey` field supports single keys and key combinations:

| Value | What you press |
|---|---|
| `"f9"` | F9 key |
| `"ctrl+q"` | Ctrl + Q |
| `"ctrl+shift+s"` | Ctrl + Shift + S |
| `"alt+enter"` | Alt + Enter |
| `"ctrl+alt+q"` | Ctrl + Alt + Q |

Keys are joined with `+`. Use key names like `ctrl`, `shift`, `alt`, `meta`, `space`, `enter`, `tab`, function keys (`f1`–`f12`), or letter keys (`a`–`z`).

> **Tip:** Choose a hotkey you don't use in your daily workflow. `f9` or `ctrl+shift+q` are good choices.

## Word Correction Dictionary

Whisper sometimes misrecognizes technical words. Fix them by editing `dictionary.txt`:

```
# Wrong word -> Correct word
wayland -> Wayland
whispers -> Whisper
compos -> compositor
```

- One mapping per line
- Case-insensitive matching
- Punctuation around words is preserved
- Lines starting with `#` are comments

## Usage

Start the program:

```bash
./run.sh
```

You'll be prompted for your sudo password (needed for global hotkey detection). Then:

1. **Press the hotkey** (default F9) — recording starts
2. **Speak** into your microphone
3. **Press the hotkey again** — recording stops, transcription begins
4. The result is copied to your clipboard — **press Ctrl+V** (GUI apps) or **Ctrl+Shift+V** (terminals) to paste

Press **Ctrl+C** to exit. The daemon is automatically cleaned up.

## How It Works

- A root daemon (`hotkey_daemon.py`) listens for the hotkey globally
- The main process (`whisper_key.py`) runs as your user and handles recording, transcription, and clipboard
- They communicate via a trigger file
- On Wayland, text is copied using `wl-copy`. On X11, `xclip` is used
- Word replacements from `dictionary.txt` are applied after transcription

### GPU/CPU Failsafe

When `use_gpu` is set to `true` in `config.json`, Whisper Key uses a two-stage transcription strategy:

1. **GPU attempt** — whisper.cpp runs with GPU acceleration for fast transcription
2. **CPU fallback** — if the GPU run fails for any reason (segfault, out-of-memory, assertion failure, etc.), it automatically retries with the `-ng` flag (CPU-only mode)

This means you can keep `use_gpu: true` even on systems where the GPU build occasionally fails — the program will silently fall back to CPU without you needing to reconfigure anything. The trade-off is that CPU transcription takes longer (30-40 seconds vs. instant on GPU).

A beep sound plays when transcription finishes, so you know it's ready to paste even during long CPU fallback runs. The sound file is configured via `transcription_complete_sound` in `config.json`. If `paplay` is available and the file exists, it plays the sound; otherwise a terminal bell is used.

## Troubleshooting

**"Daemon failed to start"** — make sure your sudo credentials are valid. Run `sudo -v` first, then retry.

**"No speech detected"** — check that your microphone is working (`arecord -l` lists available devices). If you have multiple microphones, set the default with `pactl set-default-source <device>`.

**"Whisper error: failed to process audio"** — the WAV file may be corrupted. Make sure `arecord` can access your microphone.

**"wl-copy: error: missing WAYLAND_DISPLAY"** — you're running in an X11 session. The script auto-detects this and falls back to `xclip`. If it still fails, set `XDG_SESSION_TYPE=x11` before running.
