import fcntl
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENV_FILE = os.path.join(BASE_DIR, ".env")
_held_locks = []


def get_visual_crossing_key():
    """Reads the Visual Crossing key from VISUAL_CROSSING_KEY or the gitignored repo-root .env file."""
    key = os.environ.get("VISUAL_CROSSING_KEY")
    if key:
        return key
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, encoding="utf-8") as f:
            for line in f:
                name, sep, value = line.strip().partition("=")
                if sep and name.strip() == "VISUAL_CROSSING_KEY":
                    return value.strip().strip("'\"")
    raise RuntimeError(f"VISUAL_CROSSING_KEY is not set in the environment or {ENV_FILE}")


def acquire_single_run_lock(name):
    """Returns True if this process got the named lock; False if another run already holds it."""
    lock_dir = os.path.join(BASE_DIR, "processed_files")
    os.makedirs(lock_dir, exist_ok=True)
    lock_path = os.path.join(lock_dir, f".{name}.lock")
    lock_file = open(lock_path, "a")
    try:
        os.chmod(lock_path, 0o666)
    except OSError:
        pass
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock_file.close()
        return False
    _held_locks.append(lock_file)
    return True
