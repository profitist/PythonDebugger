import bdb
import os
import sys
import threading
import queue
import traceback
from types import FrameType
from typing import Any, Dict, List, Optional


def safe_repr(obj: Any, maxlen: int = 200) -> str:
    try:
        r = repr(obj)
    except Exception as e:
        r = f"<repr_error {e}>"
    if len(r) > maxlen:
        r = r[: maxlen - 3] + "..."
    return r


def snapshot_locals(frame: FrameType) -> Dict[str, str]:
    result: Dict[str, str] = {}
    try:
        for k, v in frame.f_locals.items():
            if k.startswith("__") and k.endswith("__"):
                continue
            result[k] = safe_repr(v)
    except Exception as e:
        result["<error>"] = f"locals_error: {e}"
    return result


def snapshot_stack(frame: Optional[FrameType]) -> List[Dict[str, Any]]:
    stack: List[Dict[str, Any]] = []
    seen = set()
    while frame is not None and id(frame) not in seen:
        seen.add(id(frame))
        code = frame.f_code
        stack.append(
            {
                "filename": code.co_filename,
                "lineno": frame.f_lineno,
                "function": code.co_name,
            }
        )
        frame = frame.f_back
    stack.reverse()
    return stack


class Debugger(bdb.Bdb):
    def __init__(self) -> None:
        super().__init__()
        self.event_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._resume_event = threading.Event()
        self._running_thread: Optional[threading.Thread] = None
        self._current_frame: Optional[FrameType] = None
        self._lock = threading.Lock()
        self.botframe: Optional[FrameType] = None
        self.stopframe: Optional[FrameType] = None
        self.returnframe: Optional[FrameType] = None
        self._step_mode: Optional[str] = None

    def _post(self, event: Dict[str, Any]) -> None:
        try:
            self.event_queue.put_nowait(event)
        except Exception:
            pass

    def _post_program_start(self, filename: str) -> None:
        self._post({"type": "program_start", "filename": filename})

    def _post_program_end(self, filename: str, reason: Optional[str] = None) \
            -> None:
        ev = {"type": "program_end", "filename": filename}
        if reason:
            ev["reason"] = reason
        self._post(ev)

    def _post_exception(self, exc: Exception) -> None:
        self._post(
            {
                "type": "exception",
                "exception": repr(exc),
                "traceback": traceback.format_exc(),
            }
        )

    def _post_stopped(self, reason: str, frame: FrameType) -> None:
        self._post(
            {
                "type": "stopped",
                "reason": reason,
                "filename": self.canonic(frame.f_code.co_filename),
                "lineno": frame.f_lineno,
                "locals": snapshot_locals(frame),
                "stack": snapshot_stack(frame),
            }
        )

    def _has_breakpoint(self, frame: FrameType) -> bool:
        try:
            return self.break_here(frame)
        except Exception:
            return False

    def user_line(self, frame: FrameType) -> None:
        self._current_frame = frame
        if self._step_mode is not None or self._has_breakpoint(frame):
            self._post_stopped("line", frame)
            self._wait_for_resume()
        else:
            return

    def user_call(self, frame: FrameType, argument_list) -> None:
        self._current_frame = frame
        if self._step_mode is not None:
            self._post_stopped("call", frame)
            self._wait_for_resume()

    def user_return(self, frame: FrameType, return_value) -> None:
        self._current_frame = frame
        if self._step_mode is not None:
            if self._step_mode == "return":
                caller = frame.f_back
                if caller is not None:
                    self.set_next(caller)
                    self._step_mode = "next"
                return
            self._post_stopped("return", frame)
            self._wait_for_resume()

    def user_exception(self, frame: FrameType, exc_info) -> None:
        self._current_frame = frame
        self._post(
            {
                "type": "stopped",
                "reason": "exception",
                "filename": self.canonic(frame.f_code.co_filename),
                "lineno": frame.f_lineno,
                "locals": snapshot_locals(frame),
                "stack": snapshot_stack(frame),
                "exception": safe_repr(exc_info[1]),
            }
        )
        if self._step_mode is not None or self._has_breakpoint(frame):
            self._wait_for_resume()

    def _wait_for_resume(self) -> None:
        self._resume_event.clear()
        self._resume_event.wait()

    def set_variable(self, name: str, expr: str) -> None:
        frame = self._current_frame
        if frame is None:
            raise RuntimeError("No current frame to modify")
        try:
            value = eval(expr, frame.f_globals, frame.f_locals)
        except Exception as e:
            raise ValueError(f"Failed to evaluate expression: {e}") from e
        try:
            frame.f_locals[name] = value
        except Exception as e:
            raise RuntimeError(f"Failed to set variable: {e}") from e
        self._post_stopped("modify_variable", frame)

    def continue_(self) -> None:
        self._step_mode = None
        self.set_continue()
        self._resume_event.set()

    def step_into(self) -> None:
        self._step_mode = "step"
        self.set_step()
        self._resume_event.set()

    def step_over(self) -> None:
        self._step_mode = "next"
        if self._current_frame is not None:
            self.set_next(self._current_frame)
        else:
            self.set_step()
        self._resume_event.set()

    def step_out(self) -> None:
        self._step_mode = "return"
        if self._current_frame is not None:
            self.set_return(self._current_frame)
        else:
            self.set_continue()
        self._resume_event.set()

    def stop(self) -> None:
        self._step_mode = None
        self.set_quit()
        self._resume_event.set()

    def set_breakpoint(
        self, filename: str, lineno: int, condition: Optional[str] = None
    ) -> None:
        fn = self.canonic(os.path.abspath(filename))
        self.set_break(fn, lineno, cond=condition)

    def clear_breakpoint(self, filename: str, lineno: int) -> None:
        fn = self.canonic(os.path.abspath(filename))
        try:
            self.clear_break(fn, lineno)
        except Exception:
            pass

    def clear_all_breakpoints(self, filename: Optional[str] = None) -> None:
        if filename is None:
            super().clear_all_breaks()
            return
        fn = self.canonic(os.path.abspath(filename))
        if hasattr(self, "breaks") and fn in self.breaks:
            for ln in list(self.breaks[fn]):
                try:
                    self.clear_break(fn, ln)
                except Exception:
                    pass

    def get_breakpoints(self, filename: str) -> List[int]:
        fn = self.canonic(os.path.abspath(filename))
        try:
            lines = self.breaks.get(fn, [])
            return sorted(lines)
        except Exception:
            return []

    def is_running(self) -> bool:
        t = self._running_thread
        return t is not None and t.is_alive()

    def run_script(self, file_path: str, argv: Optional[List[str]] = None) -> None:
        with self._lock:
            if self.is_running():
                raise RuntimeError("Program is already running")

            file_path = os.path.abspath(file_path)

            def _target() -> None:
                old_argv = sys.argv[:]
                try:
                    sys.argv = [file_path] + (list(argv) if argv else [])
                    self.reset()
                    g = {
                        "__name__": "__main__",
                        "__file__": file_path,
                        "__package__": None,
                        "__spec__": None,
                    }
                    self._post_program_start(file_path)
                    with open(file_path, "r", encoding="utf-8") as fh:
                        src = fh.read()
                    code = compile(src, file_path, "exec")
                    self.set_continue()
                    self.runctx(code, g, g)
                    self._post_program_end(file_path)
                except SystemExit:
                    self._post_program_end(file_path, reason="SystemExit")
                except Exception as e:
                    self._post_exception(e)
                finally:
                    try:
                        sys.argv = old_argv
                    except Exception:
                        pass
                    self._step_mode = None
                    self._resume_event.set()
                    self._running_thread = None
            self._running_thread = threading.Thread(
                target=_target, name="PyDebuggerThread", daemon=True
            )
            self._running_thread.start()
