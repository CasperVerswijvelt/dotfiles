"""Shared by emulator-lease and orb-lease: state-dir lock, pid liveness, staleness, JSON lease files."""
import fcntl
import json
import os
import time


class Busy(Exception):
    """The state lock was not free within the wait limit."""


class StateLock:
    """Exclusive flock on <dir>/state.lock; the dir is created. wait=None blocks without limit,
    else raises Busy after wait seconds."""

    def __init__(self, dir, wait=None):
        self.dir = dir
        self.wait = wait

    def __enter__(self):
        os.makedirs(self.dir, exist_ok=True)
        self.f = open(os.path.join(self.dir, "state.lock"), "a+")
        if self.wait is None:
            fcntl.flock(self.f, fcntl.LOCK_EX)
            return
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    self.f.close()
                    raise Busy()
                time.sleep(0.05)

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
