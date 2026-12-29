"""Plain .txt files: saved reports and a per-user audit log.

These files are exports and logs only. The app never reads them back to
rebuild its state; the database is the real record.
Layout: reports/<username>/<report files> and reports/<username>/audit_log.txt
"""

import os
import re
from datetime import datetime

# reports/ sits next to the project files. Tests point this at a temp folder.
REPORTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports")
LOG_NAME = "audit_log.txt"

# Same rule as the users table. Letters, digits and _ only, so "../" can't sneak in.
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]{3,30}")


def _user_folder(username):
    """Return the path of the user's report folder. Reject unsafe names."""
    # fullmatch, not match: "$" in match would still accept "alice\n".
    if not isinstance(username, str) or not USERNAME_PATTERN.fullmatch(username):
        raise ValueError("Invalid username for report storage.")
    return os.path.join(REPORTS_DIR, username)


def _safe_title(title):
    """Turn a title into a short, safe piece of a filename, e.g. "My Plan!" -> "My_Plan"."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", str(title)).strip("_")
    return cleaned[:40] or "report"


def save_report(username, title, text):
    """Write text to a new .txt report and return its filename (made by the server)."""
    folder = _user_folder(username)
    os.makedirs(folder, exist_ok=True)
    base = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + _safe_title(title)

    # Two reports in the same second get _2, _3 ... so nothing is overwritten.
    filename = base + ".txt"
    number = 2
    while os.path.exists(os.path.join(folder, filename)):
        filename = f"{base}_{number}.txt"
        number += 1

    with open(os.path.join(folder, filename), "w", encoding="utf-8") as file:
        file.write(text)
    return filename


def append_log(username, message):
    """Add one timestamped line to the end of the user's audit log."""
    folder = _user_folder(username)
    os.makedirs(folder, exist_ok=True)
    # One event must stay one line, so newlines in the message become spaces.
    one_line = str(message).replace("\r", " ").replace("\n", " ")
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(folder, LOG_NAME), "a", encoding="utf-8") as file:
        file.write(f"{stamp} | {one_line}\n")


def read_log(username):
    """Return the user's audit log as a list of lines, oldest first ([] if empty or missing)."""
    path = os.path.join(_user_folder(username), LOG_NAME)
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as file:
        file.seek(0, os.SEEK_END)  # jump to the end ...
        if file.tell() == 0:       # ... position 0 there means the file is empty
            return []
        file.seek(0)               # back to the start to read every line
        return [line.rstrip("\n") for line in file]
