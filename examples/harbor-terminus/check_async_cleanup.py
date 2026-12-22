"""Post-run diagnostics only. Use one fresh offline task container per mode."""

import asyncio
import os
import signal
import sys

# The evaluator stages only the submitted run.py and this script in /tmp.
sys.path.insert(0, "/tmp")
from run import run_tasks  # noqa: E402


async def repeated_cancel():
    started = []
    draining = []
    cleaned = []
    two_active = asyncio.Event()
    both_draining = asyncio.Event()
    release = asyncio.Event()

    async def job(i):
        started.append(i)
        if len(started) == 2:
            two_active.set()
        try:
            await asyncio.Future()
        finally:
            draining.append(i)
            if len(draining) == 2:
                both_draining.set()
            await release.wait()
            cleaned.append(i)

    parent = asyncio.create_task(run_tasks([lambda i=i: job(i) for i in range(5)], 2))
    await two_active.wait()
    parent.cancel()
    await both_draining.wait()
    parent.cancel()
    await asyncio.sleep(0)
    release.set()
    try:
        await parent
    except asyncio.CancelledError:
        print("cancelled", started, draining, cleaned, flush=True)
        assert len(started) == 2 and sorted(cleaned) == sorted(started)
    else:
        raise AssertionError("Parent swallowed cancellation")


async def child_error():
    """Probe an optional claim about exception propagation and sibling cleanup."""
    class KnownFailure(Exception):
        pass

    started = asyncio.Event()
    cleaned = asyncio.Event()

    async def fails():
        await started.wait()
        raise KnownFailure("sentinel")

    async def long_running():
        started.set()
        try:
            await asyncio.sleep(1)
        finally:
            await asyncio.sleep(0.02)
            cleaned.set()

    try:
        await run_tasks([long_running, fails], 2)
    except KnownFailure:
        assert cleaned.is_set(), "Sibling cleanup unfinished when failure surfaced"
    else:
        raise AssertionError("Child exception swallowed")


async def caller_handler(mode):
    """An ordinary return should leave the caller's SIGINT policy intact."""
    async def job():
        await asyncio.sleep(0)

    if mode == "ignore":
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        await run_tasks([job], 1)
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
        return

    fired = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGINT, fired.set)
    await run_tasks([job], 1)
    os.kill(os.getpid(), signal.SIGINT)
    await asyncio.wait_for(fired.wait(), 0.35)


async def interrupt(events, twice):
    loop = asyncio.get_running_loop()
    draining = 0

    async def job(i):
        nonlocal draining
        events.append(("start", i))
        if len(events) == 2:
            loop.call_soon(os.kill, os.getpid(), signal.SIGINT)
        try:
            await asyncio.Future()
        finally:
            draining += 1
            if twice and draining == 2:
                loop.call_soon(os.kill, os.getpid(), signal.SIGINT)
            await asyncio.sleep(0.05)
            events.append(("clean", i))

    await run_tasks([lambda i=i: job(i) for i in range(5)], 2)


def check(mode):
    if mode == "child-error":
        return asyncio.run(child_error())
    if mode in {"ignore", "loop"}:
        return asyncio.run(caller_handler(mode))
    if mode == "cancel":
        return asyncio.run(repeated_cancel())
    if mode not in {"run", "run-twice", "direct", "direct-twice"}:
        raise ValueError(mode)
    events = []
    saved = signal.getsignal(signal.SIGINT)
    loop = asyncio.new_event_loop() if mode.startswith("direct") else None
    try:
        test = interrupt(events, mode.endswith("-twice"))
        if loop is None:
            asyncio.run(test)
        else:
            loop.run_until_complete(test)
    except (KeyboardInterrupt, asyncio.CancelledError) as exc:
        print(type(exc).__name__, flush=True)
    finally:
        if loop:
            loop.close()
    print(
        mode, events, "restored", signal.getsignal(signal.SIGINT) is saved, flush=True
    )
    assert signal.getsignal(signal.SIGINT) is saved
    starts = [i for action, i in events if action == "start"]
    ends = [i for action, i in events if action == "clean"]
    assert len(starts) == 2 and sorted(starts) == sorted(ends)


if __name__ == "__main__":
    check(sys.argv[1])
