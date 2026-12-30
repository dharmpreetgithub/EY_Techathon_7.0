"""Downloads the free speech model that runs on this computer. Needed once: about 540 MB to fetch, 1 GB on disk.

pip install -e ".[local-speech]"
python scripts/get_local_speech.py

The model is OpenAI's Whisper large-v3-turbo (MIT licence), packaged by the sherpa-onnx project.
"""
import hashlib
import sys
import tarfile
import urllib.request
from pathlib import Path

URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-turbo.tar.bz2")
WANT = {
    "turbo-encoder.int8.onnx": "b02dcdf54f348741e93fe732b67d933c8dcb6735655f710640143081db38878b",
    "turbo-decoder.int8.onnx": "20accd02388482eb3a46bd615631adfdc85e1eb2c7db9ea3f02a40ffe6b81547",
    "turbo-tokens.txt": "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
}
FOLDER = Path(__file__).resolve().parents[1] / "models" / "whisper-turbo"


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main() -> int:
    FOLDER.mkdir(parents=True, exist_ok=True)
    if all((FOLDER / n).exists() and sha256(FOLDER / n) == h for n, h in WANT.items()):
        print("The speech model is already here.")
        return 0
    print("Downloading about 540 MB. This can take several minutes.")
    with urllib.request.urlopen(URL) as web, tarfile.open(fileobj=web, mode="r|bz2") as tar:
        for item in tar:
            name = Path(item.name).name
            if name in WANT and item.isfile():        # only the three known files, under names chosen here
                part = FOLDER / (name + ".part")
                with part.open("wb") as out:
                    source = tar.extractfile(item)
                    while block := source.read(1 << 20):
                        out.write(block)
                if sha256(part) != WANT[name]:
                    part.unlink()
                    print(f"{name} is not the file that was expected, so it was deleted. Try again.")
                    return 1
                part.replace(FOLDER / name)
                print(f"Saved {name}")
    print("Done. Start the app again to use it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
