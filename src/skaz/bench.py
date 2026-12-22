"""Benchmark Speech models on the owner's voice Samples.

skaz-bench record  record the phrases, then free speech
skaz-bench run     transcribe every Sample with every Speech model

Samples live in ~/Skaz-samples, outside the repository (ADR 0002).
"""

import argparse
import os
import re
import time
import tomllib
import wave
from collections.abc import Callable
from importlib import resources
from pathlib import Path

import numpy as np
import numpy.typing as npt

SAMPLES_DIR = Path.home() / "Skaz-samples"
SAMPLE_RATE = 16_000
GROUPS = ("mix", "ru", "en", "free")
# Marks a free-speech text the owner has not checked yet.
DRAFT = "FIX: "

Audio = npt.NDArray[np.float32]
Transcribe = Callable[[Audio], str]


def load_phrases() -> dict[str, str]:
    text = resources.files("skaz").joinpath("phrases.toml").read_text("utf-8")
    return {p["id"]: p["text"] for p in tomllib.loads(text)["phrase"]}


def normalize(text: str) -> list[str]:
    text = text.lower().replace("ё", "е").replace("’", "'")
    # Models write these both ways: "I'll" == "I will".
    for short, full in (
        ("it's", "it is"),
        ("that's", "that is"),
        ("'ll", " will"),
        ("'re", " are"),
        ("'ve", " have"),
        ("'m", " am"),
    ):
        text = text.replace(short, full)
    # Drop punctuation without splitting words: "p.m." == "pm".
    return re.sub(r"[^\w\s]", "", text).split()


def word_errors(reference: str, hypothesis: str) -> tuple[int, int]:
    """Return (errors, reference words): word-level edit distance."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = (
                row[j],
                min(row[j] + 1, row[j - 1] + 1, prev + (r != h)),
            )
    return row[-1], len(ref)


def save_wav(path: Path, audio: npt.NDArray[np.int16]) -> None:
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes(audio.tobytes())


def read_wav(path: Path) -> Audio:
    with wave.open(str(path), "rb") as f:
        data = np.frombuffer(f.readframes(f.getnframes()), np.int16)
    return (data / 32768).astype(np.float32)


def record_clip() -> npt.NDArray[np.int16]:
    import sounddevice as sd

    chunks: list[npt.NDArray[np.int16]] = []
    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="int16",
        callback=lambda data, *_: chunks.append(data.copy()),
    ):
        input("  Recording... press Enter to stop.")
    return np.concatenate(chunks)[:, 0]


def record() -> None:
    import sounddevice as sd

    SAMPLES_DIR.mkdir(exist_ok=True)
    print(f"Microphone: {sd.query_devices(kind='input')['name']}")
    print(f"Samples go to {SAMPLES_DIR}. Delete a file to record it again.")
    for sample_id, text in load_phrases().items():
        path = SAMPLES_DIR / f"{sample_id}.wav"
        if path.exists():
            continue
        print(f"\n[{sample_id}] {text}")
        input("  Press Enter, then read the phrase.")
        save_wav(path, record_clip())
    print("\nNow free speech: say anything the way you write in chats.")
    n = len(list(SAMPLES_DIR.glob("free-*.wav")))
    while input(f"\n[free-{n + 1:02}] Enter to record, q to quit: ") != "q":
        n += 1
        save_wav(SAMPLES_DIR / f"free-{n:02}.wav", record_clip())
    print("\nDone. Next: uv run skaz-bench run")


def load_parakeet() -> Transcribe:
    import mlx.core as mx
    from parakeet_mlx import from_pretrained
    from parakeet_mlx.audio import get_logmel

    model = from_pretrained("mlx-community/parakeet-tdt-0.6b-v3")

    def transcribe(audio: Audio) -> str:
        mel = get_logmel(mx.array(audio), model.preprocessor_config)
        return str(model.generate(mel)[0].text)

    return transcribe


def load_whisper() -> Transcribe:
    import mlx_whisper

    def transcribe(audio: Audio) -> str:
        repo = "mlx-community/whisper-large-v3-turbo"
        result = mlx_whisper.transcribe(audio, path_or_hf_repo=repo)
        return str(result["text"])

    return transcribe


def load_gigaam() -> Transcribe:
    import onnx_asr

    model = onnx_asr.load_model("gigaam-v4-e2e-rnnt")

    def transcribe(audio: Audio) -> str:
        return model.recognize(audio)  # expects 16 kHz, like SAMPLE_RATE

    return transcribe


MODELS: dict[str, Callable[[], Transcribe]] = {
    "Parakeet v3": load_parakeet,
    "Whisper large-v3-turbo": load_whisper,
    "GigaAM v4": load_gigaam,
}


def references() -> dict[str, str | None]:
    """Map each recorded Sample to its correct text, None if not known."""
    phrases = load_phrases()
    refs: dict[str, str | None] = {}
    for wav in sorted(SAMPLES_DIR.glob("*.wav")):
        txt = wav.with_suffix(".txt")
        free_text = txt.read_text("utf-8").strip() if txt.exists() else ""
        if free_text.startswith(DRAFT):
            free_text = ""
        refs[wav.stem] = phrases.get(wav.stem) or free_text or None
    return refs


def run() -> None:
    # Network is used only to download the models (ADR 0002).
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    refs = references()
    if not refs:
        raise SystemExit("No Samples yet. Run: uv run skaz-bench record")
    audio = {
        sample_id: read_wav(SAMPLES_DIR / f"{sample_id}.wav")
        for sample_id in refs
    }
    speech_seconds = sum(len(a) for a in audio.values()) / SAMPLE_RATE
    texts: dict[str, dict[str, str]] = {}
    rows = []
    for name, load in MODELS.items():
        print(f"Loading {name} (the first run downloads it)...")
        start = time.perf_counter()
        transcribe = load()
        transcribe(np.zeros(SAMPLE_RATE, np.float32))  # warm-up
        load_seconds = time.perf_counter() - start
        start = time.perf_counter()
        texts[name] = {s: transcribe(a).strip() for s, a in audio.items()}
        work_seconds = time.perf_counter() - start
        errors = {g: [0, 0] for g in ("all", *GROUPS)}
        for sample_id, ref in refs.items():
            if ref is None:
                continue
            e, n = word_errors(ref, texts[name][sample_id])
            for g in ("all", sample_id.split("-")[0]):
                errors[g][0] += e
                errors[g][1] += n
        rows.append(
            (name, errors, work_seconds / speech_seconds * 60, load_seconds)
        )
    print_table(rows)
    write_texts(refs, texts, rows)


def print_table(
    rows: list[tuple[str, dict[str, list[int]], float, float]],
) -> None:
    head = ["Model", "all", *GROUPS, "s/min", "load s"]
    print("\nWord error rate, lower is better. s/min: seconds to transcribe")
    print("one minute of speech. load s: loading the model from disk.\n")
    print(f"{head[0]:<24}" + "".join(f"{h:>8}" for h in head[1:]))
    for name, errors, per_minute, load_seconds in rows:
        cells = [f"{e / n:.1%}" if n else "-" for e, n in errors.values()]
        cells += [f"{per_minute:.1f}", f"{load_seconds:.1f}"]
        print(f"{name:<24}" + "".join(f"{c:>8}" for c in cells))


def write_texts(
    refs: dict[str, str | None],
    texts: dict[str, dict[str, str]],
    rows: list[tuple[str, dict[str, list[int]], float, float]],
) -> None:
    best = min(rows, key=lambda r: r[1]["all"][0] / max(r[1]["all"][1], 1))[0]
    lines = ["# Benchmark texts\n"]
    for sample_id, ref in refs.items():
        lines.append(f"## {sample_id}\n\n- **Correct:** {ref or '(not set)'}")
        lines += [f"- {name}: {t[sample_id]}" for name, t in texts.items()]
        lines.append("")
        if ref is None:
            txt = SAMPLES_DIR / f"{sample_id}.txt"
            # Never overwrite a text the owner may have started fixing.
            if not txt.exists():
                draft = DRAFT + texts[best][sample_id] + "\n"
                txt.write_text(draft, "utf-8")
            print(f"\nCorrect {txt} and delete '{DRAFT}', then run again.")
    out = SAMPLES_DIR / "results.md"
    out.write_text("\n".join(lines), "utf-8")
    print(f"\nAll texts side by side: {out}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="skaz-bench", description=__doc__)
    parser.add_argument("command", choices=["record", "run"])
    {"record": record, "run": run}[parser.parse_args().command]()
