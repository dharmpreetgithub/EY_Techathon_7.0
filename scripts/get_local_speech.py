"""Downloads a free speech model that runs on this computer, and sets .env to use it. Needed once.

pip install -e ".[local-speech]"
python scripts/get_local_speech.py                  faster-whisper turbo: about 1.6 GB, the better listener
python scripts/get_local_speech.py --model small    about 0.5 GB. Much worse at Hindi numbers, so a last resort
python scripts/get_local_speech.py --engine sherpa  the first local engine: about 540 MB, 1 GB on disk

The models are OpenAI's Whisper (MIT licence), converted by the projects named below.
"""
import argparse
import hashlib
import re
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
# Name on huggingface.co, the exact version that was tested, and the fingerprint of its model.bin
FASTER = {
    "turbo": ("dropbox-dash/faster-whisper-large-v3-turbo", "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
              "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"),
    "small": ("Systran/faster-whisper-small", "536b0662742c02347bc0e980a01041f333bce120",
              "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
}
SHERPA_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-turbo.tar.bz2"
SHERPA_FILES = {
    "turbo-encoder.int8.onnx": "b02dcdf54f348741e93fe732b67d933c8dcb6735655f710640143081db38878b",
    "turbo-decoder.int8.onnx": "20accd02388482eb3a46bd615631adfdc85e1eb2c7db9ea3f02a40ffe6b81547",
    "turbo-tokens.txt": "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
}


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def get_faster(name: str) -> bool:
    try:
        from huggingface_hub import snapshot_download
        import faster_whisper  # noqa: F401
    except ImportError:
        print('Run this first:  pip install -e ".[local-speech]"')
        return False
    folder, (source, version, fingerprint) = MODELS / f"faster-whisper-{name}", FASTER[name]
    print(f"Fetching {source} from huggingface.co. It continues where it stopped if you run this again.")
    try:
        snapshot_download(source, revision=version, local_dir=folder,
                          allow_patterns=["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"])
    except Exception as e:                    # the library raises many kinds; all mean the files did not all arrive
        print(f"The download did not finish ({type(e).__name__}). Check the connection and run this again.")
        return False
    if sha256(folder / "model.bin") != fingerprint:
        (folder / "model.bin").unlink()
        print("The model is not the file that was expected, so it was deleted. Run this again.")
        return False
    return True


def get_sherpa() -> bool:
    folder = MODELS / "whisper-turbo"
    folder.mkdir(parents=True, exist_ok=True)
    if all((folder / n).exists() and sha256(folder / n) == h for n, h in SHERPA_FILES.items()):
        return True
    print("Downloading about 540 MB. This can take several minutes.")
    with urllib.request.urlopen(SHERPA_URL) as web, tarfile.open(fileobj=web, mode="r|bz2") as tar:
        for item in tar:
            name = Path(item.name).name
            if name in SHERPA_FILES and item.isfile():        # only the three known files, under names chosen here
                part = folder / (name + ".part")
                with part.open("wb") as out:
                    shutil.copyfileobj(tar.extractfile(item), out)
                if sha256(part) != SHERPA_FILES[name]:
                    part.unlink()
                    print(f"{name} is not the file that was expected, so it was deleted. Try again.")
                    return False
                part.replace(folder / name)
    return True


def set_env(path: Path, wanted: dict[str, str]) -> None:
    """Changes only the named settings. Every other line, keys included, stays as it is and is never printed."""
    source = path if path.exists() else ROOT / ".env.example"
    text = source.read_text(encoding="utf-8")
    for name, value in wanted.items():
        line = f"{name}={value}"
        text, n = re.subn(rf"^{name}=.*$", line, text, flags=re.M)
        if not n:
            text = text.rstrip("\n") + f"\n{line}\n"
    path.write_text(text, encoding="utf-8")


def main() -> int:
    ask = argparse.ArgumentParser()
    ask.add_argument("--engine", choices=["faster-whisper", "sherpa"], default="faster-whisper")
    ask.add_argument("--model", choices=list(FASTER), default="turbo")
    a = ask.parse_args()
    sherpa = a.engine == "sherpa"
    if not (get_sherpa() if sherpa else get_faster(a.model)):
        return 1
    set_env(ROOT / ".env", {"SPEECH_TO_TEXT": "sherpa" if sherpa else "local", "TEXT_TO_SPEECH": "browser",
                            "LOCAL_SPEECH_MODEL": a.model})
    print("The model is ready, and .env now uses speech on this computer. Your other settings were not changed.")
    print("Check it:  python scripts/check_speech.py --record   (or give it a recording)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
