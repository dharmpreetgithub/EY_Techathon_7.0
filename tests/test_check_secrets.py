import sys

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from check_secrets import problems  # noqa: E402

FAKE = "a1b2c3d4" * 5       # joined below, so that this file holds nothing that looks like a key


@pytest.mark.parametrize("path,text", [
    ("a.py", "sk-" + FAKE), ("a.txt", "ghp_" + FAKE), (".env.example", "SARVAM_API_KEY" + "=" + FAKE),
    ("a.yaml", "DB_PASSWORD" + ": " + FAKE), ("k.txt", "-----BEGIN RSA " + "PRIVATE KEY-----"),
    ("notes.md", "someone" + "@" + "mail.com"), (".env", ""), ("data/ledger.db", ""), ("site/joint.jpg", ""),
])
def test_blocks(path, text):
    assert problems(path, text.encode())


def test_allows_the_example_file_and_ordinary_code():
    assert not problems(".env.example", (ROOT / ".env.example").read_bytes())
    assert not problems("api.py", b"token = next_token(text)\nauthor 1+me@users.noreply.github.com")
