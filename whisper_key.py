#!/usr/bin/env python3
import json
import os
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time

CONFIG_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
TRIGGER_PATH = os.path.join(CONFIG_DIR, ".trigger")
DAEMON_PID_FILE = os.path.join(CONFIG_DIR, ".daemon_pid")
DICTIONARY_PATH = os.path.join(CONFIG_DIR, "dictionary.txt")


def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)


def load_dictionary():
    mapping = {}
    if not os.path.exists(DICTIONARY_PATH):
        return mapping
    with open(DICTIONARY_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "->" not in line:
                continue
            wrong, correct = line.split("->", 1)
            mapping[wrong.strip().lower()] = correct.strip()
    return mapping


def fix_words(text, dictionary):
    if not dictionary:
        return text
    result = []
    for word in text.split():
        stripped = word.strip(".,!?;:'\"()[]{}-")
        lower = stripped.lower()
        if lower in dictionary:
            replacement = dictionary[lower]
            # Preserve leading/trailing punctuation
            prefix = word[:len(word) - len(stripped)] if word.startswith(stripped) else ""
            suffix = word[len(prefix) + len(stripped):]
            result.append(prefix + replacement + suffix)
        else:
            result.append(word)
    return " ".join(result)


def check_trigger():
    try:
        with open(TRIGGER_PATH, "r") as f:
            content = f.read().strip()
        if content:
            with open(TRIGGER_PATH, "w") as f:
                f.write("")
            return True
    except (OSError, IOError):
        pass
    return False


def detect_session():
    return os.environ.get("XDG_SESSION_TYPE", "x11")


def record_audio(output_path, sample_rate, channels, stop_event):
    pcm_path = output_path + ".pcm"
    cmd = [
        "arecord",
        "-t", "raw",
        "-f", "S16_LE",
        "-r", str(sample_rate),
        "-c", str(channels),
        pcm_path,
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while not stop_event.is_set():
        stop_event.wait(0.05)
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()

    # Build a proper WAV file from the raw PCM data
    with open(pcm_path, "rb") as f:
        pcm_data = f.read()
    os.remove(pcm_path)

    if len(pcm_data) < 44:
        return

    num_frames = len(pcm_data) // (channels * 2)
    byte_rate = sample_rate * channels * 2
    block_align = channels * 2
    data_size = num_frames * block_align

    wav = b""
    wav += struct.pack("<4sI4s", b"RIFF", 32 + data_size, b"WAVE")
    wav += struct.pack("<4sIHHIIHH", b"fmt ", 16, 1, channels, sample_rate,
                         byte_rate, block_align, 16)
    wav += struct.pack("<4sI", b"data", data_size)
    wav += pcm_data[:data_size]

    with open(output_path, "wb") as f:
        f.write(wav)


def transcribe(whisper_cli, model_path, audio_path, language, threads, use_gpu=True):
    output_base = audio_path.rsplit(".", 1)[0]

    cmd_base = [
        whisper_cli,
        "-m", model_path,
        "-l", language,
        "-t", str(threads),
        "-f", audio_path,
        "-otxt",
        "-of", output_base,
        "-np",
        "-nt",
    ]

    if use_gpu:
        result = subprocess.run(cmd_base, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            first_err = result.stderr.strip().split("\n")[0]
            print(f"  [GPU failed: {first_err}]")
            print("  [Falling back to CPU mode]")
            cmd_base = [whisper_cli, "-ng"] + cmd_base[1:]
            result = subprocess.run(cmd_base, capture_output=True, text=True, timeout=120)
            if result.returncode != 0:
                print(f"Whisper error: {result.stderr.strip()}")
                return ""
    else:
        cmd_base = [whisper_cli, "-ng"] + cmd_base[1:]
        result = subprocess.run(cmd_base, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            print(f"Whisper error: {result.stderr.strip()}")
            return ""

    output_txt = output_base + ".txt"
    if os.path.exists(output_txt):
        with open(output_txt) as f:
            text = f.read().strip()
        os.remove(output_txt)
        return text
    return ""


def play_beep(sound_path):
    if subprocess.run(["which", "paplay"], capture_output=True).returncode == 0:
        if os.path.exists(sound_path):
            subprocess.run(["paplay", sound_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    sys.stdout.write("\a")
    sys.stdout.flush()


def paste_text(text):
    if not text:
        return
    session = detect_session()

    if session == "wayland":
        subprocess.run(["wl-copy"], input=text, text=True)
    else:
        subprocess.run(
            ["xclip", "-selection", "clipboard"], input=text, text=True
        )
    print("  -> Copied. Press Ctrl+V (GUI) or Ctrl+Shift+V (terminal) to paste.")


def check_tools(session):
    if session == "wayland":
        tools = ("wl-copy", "arecord")
    else:
        tools = ("xclip", "arecord")
    for tool in tools:
        if subprocess.run(["which", tool], capture_output=True).returncode != 0:
            print(f"Error: '{tool}' not found. Install it first.")
            sys.exit(1)


def main():
    config = load_config()
    dictionary = load_dictionary()

    whisper_cpp_path = config["whisper_cpp_path"]
    model_name = config["model"]
    language = config.get("language", "auto")
    hotkey = config.get("hotkey", "f9")
    threads = config.get("threads", 4)
    use_gpu = config.get("use_gpu", True)
    sound_path = config.get("transcription_complete_sound", "/usr/share/sounds/freedesktop/stereo/complete.oga")
    sample_rate = config.get("sample_rate", 16000)
    channels = config.get("channels", 1)

    whisper_cli = os.path.join(whisper_cpp_path, "build", "bin", "whisper-cli")
    model_path = os.path.join(whisper_cpp_path, model_name)

    if not os.path.exists(whisper_cli):
        print(f"Error: whisper-cli not found at {whisper_cli}")
        sys.exit(1)
    if not os.path.exists(model_path):
        print(f"Error: Model not found at {model_path}")
        sys.exit(1)

    session = detect_session()
    print(f"Detected session: {session}")
    check_tools(session)

    # Create empty trigger file
    if os.path.exists(TRIGGER_PATH):
        os.remove(TRIGGER_PATH)
    with open(TRIGGER_PATH, "w") as f:
        f.write("")

    # Read daemon PID from file
    if not os.path.exists(DAEMON_PID_FILE):
        print("Error: Daemon not running. Run via ./run.sh")
        sys.exit(1)
    with open(DAEMON_PID_FILE) as f:
        daemon_pid = f.read().strip()

    print(f"Whisper Key activated. Press {hotkey} to start/stop recording.")
    print(f"Model: {model_path}")
    print(f"Language: {language}")
    print("Press Ctrl+C to exit.")

    recording = False
    stop_event = threading.Event()
    record_thread = None
    audio_path = None

    def signal_handler(signum, frame):
        print("\nShutting down...")
        cleanup()
        sys.exit(0)

    def cleanup():
        if daemon_pid:
            try:
                os.kill(int(daemon_pid), signal.SIGTERM)
            except OSError:
                pass
        for path in (TRIGGER_PATH, DAEMON_PID_FILE):
            if os.path.exists(path):
                os.remove(path)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        while True:
            if check_trigger():
                if not recording:
                    recording = True
                    stop_event.clear()
                    fd, audio_path = tempfile.mkstemp(suffix=".wav")
                    os.close(fd)
                    print(f"\n[Recording started] (press {hotkey} to stop)")
                    record_thread = threading.Thread(
                        target=record_audio,
                        args=(audio_path, sample_rate, channels, stop_event),
                        daemon=True,
                    )
                    record_thread.start()
                else:
                    recording = False
                    print("[Recording stopped]")
                    stop_event.set()
                    if record_thread:
                        record_thread.join(timeout=10)

                    print("[Transcribing...]")
                    text = transcribe(whisper_cli, model_path, audio_path, language, threads, use_gpu)
                    text = fix_words(text, dictionary)

                    if audio_path and os.path.exists(audio_path):
                        os.remove(audio_path)
                    audio_path = None

                    if text:
                        print(f"[Result]: {text}")
                        paste_text(text)
                        play_beep(sound_path)
                        print("[Text pasted]")
                    else:
                        print("[No speech detected]")
            time.sleep(0.02)
    except Exception as e:
        print(f"Error: {e}")
    finally:
        cleanup()


if __name__ == "__main__":
    main()
