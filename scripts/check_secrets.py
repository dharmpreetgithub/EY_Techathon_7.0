"""Looks for secrets and personal data in what Git holds.

python scripts/check_secrets.py            every tracked file
python scripts/check_secrets.py --staged   only what the next commit would add (used by the Git hook)
python scripts/check_secrets.py --history  every version of every file in every commit

It prints the file and the kind of problem, never the value. It catches common mistakes, not every secret.
"""
import re
import subprocess
import sys

BAD_NAME = re.compile(
    r"(^|/)(\.env(\..+)?|id_rsa|id_ed25519|credentials[^/]*\.json|service-account[^/]*\.json|secrets\.toml)$"
    r"|\.(pem|key|p12|pfx|db|sqlite3?|jpe?g|heic)$", re.I)
KEY_NAME = r"[A-Z0-9_]*(?:API_?KEY|SECRET|TOKEN|PASSWORD|PRIVATE_KEY)[A-Z0-9_]*"
PATTERNS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "service key": re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|sk_[A-Za-z0-9_]{16,}|gh[pousr]_[A-Za-z0-9]{30,}"
                              r"|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,})"),
    "value set for a secret": re.compile(rf"^\s*(?:export\s+)?{KEY_NAME}[ \t]*[=:][ \t]*[\"']?[A-Za-z0-9_\-./+]{{8,}}", re.M),
}
EMAIL = re.compile(r"\b[\w.+-]+@([\w-]+\.)+[a-z]{2,}\b", re.I)
EMAIL_OK = re.compile(r"@(users\.noreply\.github\.com|anthropic\.com|example\.(com|org))$", re.I)


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def problems(path: str, data: bytes) -> list[str]:
    found = []
    if BAD_NAME.search(path) and not path.endswith(".env.example"):
        found.append("this kind of file must not be committed")
    if b"\0" in data[:8000]:
        return found
    text = data.decode("utf-8", "replace")
    found += [name for name, pattern in PATTERNS.items() if pattern.search(text)]
    if any(not EMAIL_OK.search(m[0]) for m in EMAIL.finditer(text)):
        found.append("email address")
    return found


def targets(mode: str) -> list[tuple[str, str]]:
    """Pairs of (path, Git object) to look at."""
    if mode == "--history":
        lines = git("rev-list", "--objects", "--all").decode().splitlines()
        named = [(x[1], x[0]) for x in (line.split(" ", 1) for line in lines) if len(x) == 2 and x[1]]
        return [(p, o) for p, o in named if git("cat-file", "-t", o).strip() == b"blob"]
    listing = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR") if mode == "--staged" else git("ls-files", "-z")
    return [(p, f":{p}") for p in listing.decode().split("\0") if p]


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("", "--staged", "--history"):
        print(__doc__)
        return 2
    bad = 0
    looked = targets(mode)
    for path, obj in looked:
        for problem in problems(path, git("cat-file", "blob", obj)):
            print(f"BLOCKED {path}: {problem}")
            bad += 1
    print(f"Checked {len(looked)} files: " + (f"{bad} problems. Remove them, then try again." if bad else "nothing found."))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
