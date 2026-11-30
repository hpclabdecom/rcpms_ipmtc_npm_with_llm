"""Stopping criteria added around the campaign solvers without editing them.

The solvers stop when their wall-clock budget runs out: every loop compares
time.time() or time.perf_counter() with a deadline. This module adds two earlier
criteria and records when the best value was found:

* target: stop as soon as the shared incumbent reaches a given value (a lower bound
  of the instance, so that a run that reaches it holds an optimal schedule);
* stagnation: stop after a given wall-clock time without improvement of the shared
  incumbent.

Observation. The cooperative solvers publish their incumbent through a
multiprocessing Manager dictionary: BS-EO, BS-EO+CEM and PR-EO v2 under the key
"best_mk" (a number), PX-EO under the key "best" (a pair whose first item is the
value). install() wraps DictProxy.__setitem__ so that each such write is appended,
with its wall-clock time, to a log file of the writing process. PR-EO v2 publishes
only improvements found after its three seed solutions, so for IPMTC the solution that
each worker offers to the shared pool after every round is recorded as well (watch()).
Stagnation is counted from the first recorded value, never during the start of the
workers.

Stop. When a criterion is met, a flag file is created in the run folder. The clock
functions time.time() and time.perf_counter() are replaced in every process of the
run by versions that return the real time until the flag exists and the real time
plus a large offset afterwards. Every deadline of the solver then lies in the past,
each loop ends through its own budget check, and the solver returns, verifies and
reports its best schedule exactly as at the end of a full budget. time.monotonic(),
used by multiprocessing and threading for their timeouts, is left unchanged.

The parent process passes the run folder, the target and the offset to its children
through environment variables, so the same code works with the fork start method
(Linux) and with the spawn start method (Windows), where each child imports the main
script again and calls install_from_env() at import time.
"""
from __future__ import annotations

import glob
import json
import math
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

ENV_DIR = "SSP_TRIGGERS_DIR"
ENV_TARGET = "SSP_TRIGGERS_TARGET"
ENV_OFFSET = "SSP_TRIGGERS_OFFSET"

FLAG = "stop.json"
POLL_SECONDS = 0.02

_real_time = time.time
_real_perf_counter = time.perf_counter
_real_monotonic = time.monotonic


class _State:
    """Per-process state of the clock and of the incumbent log."""
    run_dir: Optional[str] = None
    target: Optional[float] = None
    offset: float = 0.0
    jump: float = 0.0
    next_poll: float = 0.0
    log = None
    best: float = math.inf
    installed: bool = False


def _flag_path() -> str:
    """Return the path of the stop flag of the current run."""
    return os.path.join(_State.run_dir, FLAG)


def _poll() -> None:
    """Check for the stop flag at most once per POLL_SECONDS of real time and arm the clock offset."""
    now = _real_monotonic()
    if now < _State.next_poll:
        return
    _State.next_poll = now + POLL_SECONDS
    if os.path.exists(_flag_path()):
        _State.offset = _State.jump


def _time() -> float:
    """Replacement of time.time(): real time, plus the offset once the run must stop."""
    if not _State.offset:
        _poll()
    return _real_time() + _State.offset


def _perf_counter() -> float:
    """Replacement of time.perf_counter(): real counter, plus the offset once the run must stop."""
    if not _State.offset:
        _poll()
    return _real_perf_counter() + _State.offset


def request_stop(reason: str, value: Optional[float] = None) -> bool:
    """Create the stop flag with its reason and real time; return False if another process created it
    first.
    """
    try:
        fd = os.open(_flag_path(), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as fh:
        json.dump({"reason": reason, "time": _real_time(), "value": value,
                   "pid": os.getpid()}, fh)
    return True


def record_value(value: float) -> None:
    """Append a value that improves on this process's records to its log and check the target."""
    if _State.run_dir is None or not value < _State.best:
        return
    _State.best = value
    if _State.log is None:
        path = os.path.join(_State.run_dir, f"incumbent_{os.getpid()}.log")
        _State.log = open(path, "a", buffering=1)
    _State.log.write(f"{_real_time():.6f} {value!r}\n")
    if _State.target is not None and value <= _State.target:
        request_stop("target", value)


def _published_value(key, value) -> Optional[float]:
    """Return the incumbent value carried by a write to the shared dictionary, or None."""
    if key == "best_mk" and isinstance(value, (int, float)):
        return None if math.isinf(value) else float(value)
    if (key == "best" and isinstance(value, tuple) and len(value) == 2
            and isinstance(value[0], (int, float))):
        return float(value[0])
    return None


def install(run_dir: str, target: Optional[float], offset: float) -> None:
    """Install the replacement clock and the incumbent recorder in the current process."""
    if _State.installed:
        return
    from multiprocessing.managers import DictProxy
    _State.run_dir = run_dir
    _State.target = target
    _State.jump = float(offset)
    original = DictProxy.__setitem__

    def setitem(self, key, value):
        """DictProxy.__setitem__ followed by the record of a published incumbent."""
        original(self, key, value)
        v = _published_value(key, value)
        if v is not None:
            record_value(v)

    DictProxy.__setitem__ = setitem
    time.time = _time
    time.perf_counter = _perf_counter
    _State.installed = True


def watch(owner, name: str, value_of) -> None:
    """Wrap the method owner.name so that value_of(*args) is recorded after each call."""
    original = getattr(owner, name)
    if getattr(original, "_watched", False):
        return

    def wrapper(*args, **kwargs):
        """Call the original method, then record the value it handled."""
        out = original(*args, **kwargs)
        record_value(float(value_of(*args, **kwargs)))
        return out

    wrapper._watched = True
    setattr(owner, name, wrapper)


def install_from_env() -> bool:
    """Install the triggers in a child process when the parent has set the environment variables."""
    run_dir = os.environ.get(ENV_DIR)
    if not run_dir:
        return False
    target = os.environ.get(ENV_TARGET, "")
    install(run_dir, float(target) if target else None,
            float(os.environ.get(ENV_OFFSET, "0")))
    return True


def prepare(run_dir: str, target: Optional[float], offset: float) -> None:
    """Set the environment variables for the children and install the triggers in this process."""
    os.makedirs(run_dir, exist_ok=True)
    for old in glob.glob(os.path.join(run_dir, "incumbent_*.log")) + [os.path.join(run_dir, FLAG)]:
        if os.path.exists(old):
            os.remove(old)
    os.environ[ENV_DIR] = run_dir
    os.environ[ENV_TARGET] = "" if target is None else repr(float(target))
    os.environ[ENV_OFFSET] = repr(float(offset))
    install(run_dir, target, offset)


def read_incumbents(run_dir: str) -> List[Tuple[float, float]]:
    """Return all (real time, value) records of the run, sorted by time."""
    rows = []
    for path in glob.glob(os.path.join(run_dir, "incumbent_*.log")):
        with open(path) as fh:
            for line in fh:
                parts = line.split()
                if len(parts) == 2:
                    rows.append((float(parts[0]), float(parts[1])))
    rows.sort()
    return rows


def trajectory(rows: List[Tuple[float, float]], start: float) -> List[Tuple[float, float]]:
    """Return the improvements of the shared incumbent as (seconds since start, value)."""
    out, best = [], math.inf
    for t, v in rows:
        if v < best:
            best = v
            out.append((round(t - start, 3), v))
    return out


class Monitor(threading.Thread):
    """Thread of the parent process that applies the stagnation criterion to the recorded values."""
    def __init__(self, run_dir: str, start: float, stall_seconds: Optional[float],
                 period: float = 0.2) -> None:
        """Watch the incumbent logs of run_dir from the real time start."""
        super().__init__(daemon=True)
        self.run_dir, self.start_time = run_dir, start
        self.stall = stall_seconds
        self.period = period
        self._halt = threading.Event()

    def run(self) -> None:
        """Poll the logs and create the stop flag when no value has improved for stall seconds."""
        while not self._halt.wait(self.period):
            if os.path.exists(os.path.join(self.run_dir, FLAG)):
                return
            if self.stall is None:
                continue
            traj = trajectory(read_incumbents(self.run_dir), self.start_time)
            if not traj:
                continue
            if _real_time() - (self.start_time + traj[-1][0]) >= self.stall:
                request_stop("stagnation", traj[-1][1])
                return

    def stop(self) -> None:
        """End the polling loop."""
        self._halt.set()
        self.join(5)


def summarize(run_dir: str, start: float, end: float, value: float,
              target: Optional[float], lower_bound: Optional[float]) -> Dict[str, object]:
    """Return the stop reason, the stop time, the time of the best value and the improvement trajectory."""
    flag = os.path.join(run_dir, FLAG)
    stop = None
    if os.path.exists(flag):
        with open(flag) as fh:
            stop = json.load(fh)
    traj = trajectory(read_incumbents(run_dir), start)
    hit = [t for t, v in traj if v <= value]
    if hit:
        time_to_best, published = hit[0], True
    else:
        time_to_best, published = round(end - start, 3), False
    return {
        "stop_reason": stop["reason"] if stop else "time",
        "stop_seconds": round(stop["time"] - start, 3) if stop else None,
        "wall_seconds": round(end - start, 3),
        "time_to_best_seconds": time_to_best,
        "best_published_during_search": published,
        "target": target,
        "lower_bound": lower_bound,
        "optimal_certified": lower_bound is not None and value <= lower_bound,
        "trajectory": traj,
    }


def real_time() -> float:
    """Real wall-clock time, unaffected by the replacement clock."""
    return _real_time()
