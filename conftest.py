# Ensure project root is importable
import os
import sys
import time
import queue
import pathlib
import pytest

# Add project root to sys.path (tests/ is inside project root)
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture
def make_script(tmp_path):
    """Factory to create a temporary Python script and
    return its path as str."""
    def _make(content: str, name: str = "target.py") -> str:
        p = tmp_path / name
        p.write_text(content, encoding="utf-8")
        return str(p)
    return _make


@pytest.fixture
def wait_for_event():
    """Return a function that waits for a matching event
    from the debugger queue."""
    def _wait(debugger, predicate, timeout: float = 3.0):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            try:
                ev = debugger.event_queue.get(timeout=0.05)
            except queue.Empty:
                continue
            last = ev
            if predicate(ev):
                return ev
        raise TimeoutError(f"Timed out waiting for event. Last seen: {last}")
    return _wait


@pytest.fixture
def app_instance():
    """Create a DebuggerApp instance for GUI tests or
     skip if Tk not available."""
    try:
        from app import DebuggerApp
        app = DebuggerApp()
        app.update_idletasks()
        yield app
    except Exception as e:
        pytest.skip(f"Skipping GUI tests "
                    f"(Tk not available or failed to init): {e}")
    finally:
        try:
            app.destroy()
        except Exception:
            pass
