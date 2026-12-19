"""Reject commit messages that credit a co-author or an AI assistant."""

import re
import sys
from pathlib import Path

FORBIDDEN = re.compile(
    r"^\s*(co-authored-by|claude-session):|generated with \[?claude",
    re.IGNORECASE | re.MULTILINE,
)


def main() -> int:
    """Check the commit message file passed by git.

    Returns:
        0 when the message is clean, 1 otherwise.
    """
    message = Path(sys.argv[1]).read_text(encoding="utf-8")
    if FORBIDDEN.search(message):
        print("Commit refused: the message credits a co-author or an AI.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
