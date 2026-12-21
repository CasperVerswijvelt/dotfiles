"""Shared by emulator-lease and orb-lease: state-dir lock, pid liveness, staleness, JSON lease files."""
import fcntl
import json
import os
import time


class StateLock:
    """Exclusive flock on <dir>/state.lock; the dir is created."""

    def __init__(self, dir):
        self.dir = dir

    def __enter__(self):
        os.makedirs(self.dir, exist_ok=True)
        self.f = open(os.path.join(self.dir, "state.lock"), "a+")
        fcntl.flock(self.f, fcntl.LOCK_EX)

    def __exit__(self, *_):
        self.f.close()


def alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (OSError, TypeError, ValueError):
        pass
    return True


def stale(lease, max_age):
    """Dead pid (when one is tracked) or last touched more than max_age seconds ago."""
    return (lease.get("pid") is not None and not alive(lease["pid"])) or time.time() - lease.get("time", 0) > max_age


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def drop_file(path):
    try:
        os.unlink(path)
    except OSError:
        pass
