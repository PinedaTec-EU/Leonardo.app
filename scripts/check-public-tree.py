"""Reject accidental imports of the separately maintained Little Leonardo app."""
import json
import subprocess
import sys


LOCAL = {b"agents.md", b"claude.md", b"codex.md", b"copilot.md", b".skills",
         b".agents", b".codex", b".claude", b".wiki", b".worktrees", b".local"}


def private_path(path):
    parts = path.lower().split(b"/")
    return (parts[0] in LOCAL or parts[0] == b".env" or parts[0].startswith(b".env.") or
            parts[0] == b"mobile" or
            any(part in {b"littleleonardo", b"littleleonardotests",
                         b"littleleonardo.xcodeproj", b"littleleonardo.xcworkspace",
                         b"littleleonardoapp.swift"} for part in parts))


def check_tree():
    # The working tree may be sparse. Inspect all tracked entries, including gitlinks.
    tree = subprocess.check_output(["git", "ls-tree", "-rz", "--name-only", "HEAD"])
    for path in tree.split(b"\0"):
        if private_path(path):
            print("Private path in public tree: "
                  + json.dumps(path.decode("utf-8", "backslashreplace")), file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(check_tree())
