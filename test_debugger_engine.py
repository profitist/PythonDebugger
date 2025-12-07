import pathlib
import time

from debugger_engine import Debugger


def test_run_program_start_and_end(make_script, wait_for_event):
    script = make_script("""
print('hello')
""", name="hello.py")
    dbg = Debugger()

    dbg.run_script(script)

    # program_start should appear
    ev_start = wait_for_event(dbg, lambda e: e.get("type") == "program_start")
    assert pathlib.Path(ev_start["filename"]).name == "hello.py"

    # and then program_end
    ev_end = wait_for_event(dbg, lambda e: e.get("type") == "program_end")
    assert pathlib.Path(ev_end["filename"]).name == "hello.py"

    # thread should terminate shortly
    deadline = time.time() + 2
    while dbg.is_running() and time.time() < deadline:
        time.sleep(0.01)
    assert not dbg.is_running()


def test_breakpoint_stop_and_continue(make_script, wait_for_event):
    # Line 3 contains the actual computation; we'll break on it
    script = make_script("""
val = 0
val = 1 + 2
print(val)
""", name="bp.py")
    dbg = Debugger()
    dbg.set_breakpoint(script, 3)

    dbg.run_script(script)

    ev_stop = wait_for_event(dbg, lambda e: e.get("type") == "stopped")
    assert ev_stop["lineno"] == 3
    assert ev_stop["reason"] in {"line", "call", "return", "exception"}

    # Resume and expect program_end
    dbg.continue_()
    ev_end = wait_for_event(dbg, lambda e: e.get("type") == "program_end")
    assert pathlib.Path(ev_end["filename"]).name == "bp.py"


def test_stepping_over_into_out(make_script, wait_for_event):
    # Break at call site then step into bar, over inside,
    # and out back to caller
    script = make_script("""

def bar(x):
    y = x + 10
    return y

val = bar(5)
val = val * 2
""", name="step.py")
    dbg = Debugger()

    # Break at the call site (line 7)
    dbg.set_breakpoint(script, 7)
    dbg.run_script(script)

    ev_at_call = wait_for_event(dbg, lambda e: e.get("type") == "stopped")
    assert ev_at_call["lineno"] == 7

    # Step into -> should land inside bar at its
    # first executable line (line 3)
    dbg.step_into()
    ev_inside = wait_for_event(dbg, lambda e: e.get("type") == "stopped")
    assert ev_inside["lineno"] == 3

    # Step over -> move to next line in bar (line 4)
    dbg.step_over()
    ev_over = wait_for_event(dbg, lambda e: e.get("type") == "stopped")
    assert ev_over["lineno"] == 4

    # Step out -> back to caller next line (line 8)
    dbg.step_out()
    ev_out = wait_for_event(dbg, lambda e: e.get("type") == "stopped")
    assert ev_out["lineno"] == 8

    # Continue to finish
    dbg.continue_()
    wait_for_event(dbg, lambda e: e.get("type") == "program_end")


def test_exception_event_and_trace(make_script, wait_for_event):
    script = make_script("""
print('before')
raise RuntimeError('boom')
# never reached
""", name="exc.py")
    dbg = Debugger()
    dbg.run_script(script)

    # First we should get a stopped event indicating exception in frame
    ev_stop_exc = wait_for_event(
        dbg,
        lambda e: e.get("type") == "stopped" and e.get("reason") == "exception"
    )
    assert ev_stop_exc["filename"].endswith("exc.py")

    # Let it continue so thread can propagate exception
    dbg.continue_()

    # Then an exception event with traceback
    ev_exc = wait_for_event(dbg, lambda e: e.get("type") == "exception")
    assert "RuntimeError" in ev_exc.get("exception", "")
    assert "boom" in ev_exc.get("traceback", "")
