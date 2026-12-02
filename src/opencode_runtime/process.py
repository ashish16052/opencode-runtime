"""
OS process primitives: spawning, identity, signaling, and liveness.

Kept separate from registry.py (which only persists JSON state) and
server.py (which orchestrates OpenCode-specific startup and health) so
that everything OS-process-specific lives in one place — and so a future
non-local backend (Docker, remote) could replace just this module.
"""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
from typing import Any

import psutil


async def spawn(
    *args: str, cwd: str, env: dict[str, str], output: Any
) -> asyncio.subprocess.Process:
    """Start a subprocess detached from the caller's process group.

    POSIX: start_new_session=True makes the child a process group leader,
    so kill_tree() reaches the processes it spawns too.

    Windows: CREATE_NEW_PROCESS_GROUP keeps the child out of the caller's
    console process group, so console control events raised around the
    child (Ctrl+C, Ctrl+Break) are not delivered to the caller as a
    KeyboardInterrupt.
    """
    if sys.platform == "win32":
        return await asyncio.create_subprocess_exec(
            *args,
            cwd=cwd,
            env=env,
            stdout=output,
            stderr=output,
            stdin=asyncio.subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    return await asyncio.create_subprocess_exec(
        *args,
        cwd=cwd,
        env=env,
        stdout=output,
        stderr=output,
        start_new_session=True,
    )


def is_alive(pid: int | None) -> bool:
    """Return True if pid is set and a non-zombie process with it is running.

    psutil.Process.is_running() returns False for zombie processes, unlike
    os.kill(pid, 0) which returns True for zombies on Linux.
    """
    if pid is None:
        return False
    try:
        proc = psutil.Process(pid)
        return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def start_time(pid: int | None) -> float | None:
    """Return pid's process creation time as a Unix timestamp, or None.

    Uses psutil for a portable, zombie-aware result on all platforms.
    """
    if pid is None:
        return None
    try:
        return psutil.Process(pid).create_time()
    except psutil.NoSuchProcess:
        return None


def is_same(pid: int | None, started_at: float | None) -> bool:
    """Return True if pid is alive and its creation time matches started_at.

    started_at is None for entries written before this field existed —
    those fall back to a plain liveness check.
    """
    if not is_alive(pid):
        return False
    if started_at is None:
        return True
    return start_time(pid) == started_at


def kill_tree(pid: int, *, force: bool = False) -> bool:
    """Stop pid and the processes it spawned. Returns False if it's already gone.

    force=False asks politely (SIGTERM); force=True does not (SIGKILL).

    POSIX signals the whole process group created by spawn(). Windows has
    no process groups or signals in that sense, so it walks the process
    tree with psutil and uses TerminateProcess, which never raises a
    console control event.
    """
    if sys.platform != "win32":
        sig = signal.SIGKILL if force else signal.SIGTERM
        try:
            os.killpg(os.getpgid(pid), sig)
            return True
        except (ProcessLookupError, PermissionError):
            return False

    try:
        root = psutil.Process(pid)
        procs = [*root.children(recursive=True), root]
    except psutil.NoSuchProcess:
        return False
    for proc in procs:
        try:
            if force:
                proc.kill()
            else:
                proc.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return True


async def terminate(process: asyncio.subprocess.Process) -> None:
    """Terminate a process group gracefully, kill if it doesn't exit within 5s."""
    if process.returncode is not None:
        return  # already exited
    if not kill_tree(process.pid):
        return  # already dead
    try:
        await asyncio.wait_for(process.wait(), timeout=5.0)
    except asyncio.TimeoutError:
        kill_tree(process.pid, force=True)


async def wait_until_dead(pid: int, started_at: float | None, timeout: float) -> bool:
    """Wait until pid is confirmed gone, or timeout elapses.

    Uses psutil.wait_procs() for efficient OS-level waiting instead of a
    polling loop. Returns True if the process is gone within timeout.
    """
    try:
        p = psutil.Process(pid)
        # Verify we have the right generation before waiting.
        if started_at is not None and p.create_time() != started_at:
            return True  # already a different process — original is gone
    except psutil.NoSuchProcess:
        return True  # already gone

    gone, _ = await asyncio.to_thread(psutil.wait_procs, [p], timeout=timeout)
    return len(gone) > 0
