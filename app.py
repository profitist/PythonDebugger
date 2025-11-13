import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from typing import Dict, Any, List

from debugger_engine import Debugger


class DebuggerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Python Debugger (tkinter)")
        self.geometry("1100x700")

        self.debugger = Debugger()
        self.current_file: str | None = None
        self.breakpoints: List[int] = []
        self._current_line: int | None = None

        # UI state helpers
        self._y_scroll: ttk.Scrollbar | None = None
        self.gutter: tk.Canvas | None = None

        # Theme/colors
        self._init_theme()

        self._build_ui()
        self.after(50, self._poll_events)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- UI construction ----------
    def _build_ui(self) -> None:
        # Toolbar
        toolbar = ttk.Frame(self)
        toolbar.pack(side=tk.TOP, fill=tk.X)

        ttk.Button(toolbar, text="Open", command=self._open_file).pack(
            side=tk.LEFT, padx=2, pady=4
        )
        ttk.Button(toolbar, text="Run", command=self._run).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(toolbar, text="Continue", command=self._continue).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(toolbar, text="Step Into", command=self._step_into).pack(
            side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Step Over", command=self._step_over).pack(
            side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Step Out", command=self._step_out).pack(
            side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Stop", command=self._stop).pack(side=tk.LEFT,
                                                                  padx=2)

        # Outer vertical splitter: top (main) / bottom (log)
        outer = ttk.PanedWindow(self, orient=tk.VERTICAL)
        outer.pack(fill=tk.BOTH, expand=True)

        # Top container holds the horizontal split (code vs right panels)
        top_container = ttk.Frame(outer)
        outer.add(top_container, weight=4)

        paned = ttk.PanedWindow(top_container, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        # Left: Code view with gutter
        left = ttk.Frame(paned)
        paned.add(left, weight=3)

        # Gutter + Text + Scrollbars
        self.gutter = tk.Canvas(left, width=48, highlightthickness=0,
                                background=self.colors["gutter_bg"])

        self.code_text = tk.Text(left, wrap=tk.NONE, undo=False)
        self.code_text.configure(font=("Menlo", 12))
        self.code_text.configure(state=tk.DISABLED, bg=self.colors["code_bg"],
                                 fg=self.colors["code_fg"],
                                 insertbackground=self.colors["code_fg"])
        self.code_text.tag_configure("current_line",
                                     background=self.colors["cur_line_bg"])
        self.code_text.tag_configure("bp_line",
                                     background=self.colors["bp_line_bg"])

        y_scroll = ttk.Scrollbar(left, orient=tk.VERTICAL,
                                 command=self._on_vscrollbar)
        x_scroll = ttk.Scrollbar(left, orient=tk.HORIZONTAL,
                                 command=self.code_text.xview)
        self._y_scroll = y_scroll
        self.code_text.configure(yscrollcommand=self._on_text_yscroll,
                                 xscrollcommand=x_scroll.set)

        # Layout grid: gutter | text | vscroll
        self.gutter.grid(row=0, column=0, sticky="ns")
        self.code_text.grid(row=0, column=1, sticky="nsew")
        y_scroll.grid(row=0, column=2, sticky="ns")
        x_scroll.grid(row=1, column=1, sticky="ew")
        left.rowconfigure(0, weight=1)
        left.columnconfigure(1, weight=1)

        # Bind gutter click and redraw on resize
        self.gutter.bind("<Button-1>", self._on_gutter_click)
        self.code_text.bind("<Configure>", lambda e: self._redraw_gutter())

        # Right: Notebook
        right = ttk.Notebook(paned)
        paned.add(right, weight=2)

        # Variables tab
        vars_frame = ttk.Frame(right)
        right.add(vars_frame, text="Variables")
        self.vars_tree = ttk.Treeview(vars_frame, columns=("value",),
                                      show="headings")
        self.vars_tree.heading("value", text="Value")
        self.vars_tree.column("value", width=350, anchor=tk.W)
        self.vars_tree.grid(row=0, column=0, sticky="nsew")
        vars_scroll = ttk.Scrollbar(vars_frame, orient=tk.VERTICAL,
                                    command=self.vars_tree.yview)
        self.vars_tree.configure(yscrollcommand=vars_scroll.set)
        vars_scroll.grid(row=0, column=1, sticky="ns")
        vars_frame.rowconfigure(0, weight=1)
        vars_frame.columnconfigure(0, weight=1)

        # Stack tab
        stack_frame = ttk.Frame(right)
        right.add(stack_frame, text="Stack")
        self.stack_list = tk.Listbox(stack_frame)
        self.stack_list.grid(row=0, column=0, sticky="nsew")
        stack_scroll = ttk.Scrollbar(stack_frame, orient=tk.VERTICAL,
                                     command=self.stack_list.yview)
        self.stack_list.configure(yscrollcommand=stack_scroll.set)
        stack_scroll.grid(row=0, column=1, sticky="ns")
        stack_frame.rowconfigure(0, weight=1)
        stack_frame.columnconfigure(0, weight=1)

        # Breakpoints tab
        bp_frame = ttk.Frame(right)
        right.add(bp_frame, text="Breakpoints")
        entry_row = ttk.Frame(bp_frame)
        entry_row.pack(side=tk.TOP, fill=tk.X, padx=8, pady=8)
        ttk.Label(entry_row, text="Line:").pack(side=tk.LEFT)
        self.bp_entry = ttk.Entry(entry_row, width=8)
        self.bp_entry.pack(side=tk.LEFT, padx=4)
        ttk.Button(entry_row, text="Toggle BP", command=self._toggle_bp).pack(
            side=tk.LEFT, padx=2)
        ttk.Button(entry_row, text="Clear All",
                   command=self._clear_all_bps).pack(side=tk.LEFT, padx=2)

        self.bp_list = tk.Listbox(bp_frame)
        self.bp_list.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        # Bottom: Log inside outer splitter
        log_frame = ttk.LabelFrame(outer, text="Log")
        self.log_text = tk.Text(log_frame, height=6, state=tk.DISABLED,
                                bg=self.colors["code_bg"],
                                fg=self.colors["code_fg"],
                                insertbackground=self.colors["code_fg"])
        self.log_text.pack(fill=tk.BOTH, expand=True)

        outer.add(log_frame, weight=1)

        # Apply dark theme to Treeview/Listbox
        try:
            style = ttk.Style(self)
            style.configure("Treeview", background=self.colors["code_bg"],
                            fieldbackground=self.colors["code_bg"],
                            foreground=self.colors["code_fg"])
        except Exception:
            pass
        try:
            self.stack_list.configure(bg=self.colors["code_bg"],
                                      fg=self.colors["code_fg"])
            self.bp_list.configure(bg=self.colors["code_bg"],
                                   fg=self.colors["code_fg"])
        except Exception:
            pass

    # ---------- File handling ----------
    def _open_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Open Python file",
            filetypes=[("Python", "*.py"), ("All files", "*.*")],
        )
        if not path:
            return
        self._load_file(path)

    def _load_file(self, path: str) -> None:
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to open file:\n{e}")
            return

        self.current_file = os.path.abspath(path)
        self._set_code_text(content)
        self._log(f"Opened: {self.current_file}")
        self._refresh_bp_highlight()

    def _set_code_text(self, content: str) -> None:
        self.code_text.configure(state=tk.NORMAL)
        self.code_text.delete("1.0", tk.END)
        self.code_text.insert("1.0", content)
        self.code_text.configure(state=tk.DISABLED)
        self._redraw_gutter()

    # ---------- Debugger controls ----------
    def _run(self) -> None:
        if not self.current_file:
            messagebox.showwarning("No file", "Open a Python file first.")
            return
        try:
            # Apply breakpoints to engine
            self.debugger.clear_all_breakpoints(self.current_file)
            for ln in self.breakpoints:
                self.debugger.set_breakpoint(self.current_file, ln)

            self.debugger.run_script(self.current_file)
            self._log("Program started")
        except Exception as e:
            messagebox.showerror("Run error", str(e))

    def _continue(self) -> None:
        self.debugger.continue_()

    def _step_into(self) -> None:
        self.debugger.step_into()

    def _step_over(self) -> None:
        self.debugger.step_over()

    def _step_out(self) -> None:
        self.debugger.step_out()

    def _stop(self) -> None:
        self.debugger.stop()

    # ---------- Events processing ----------
    def _poll_events(self) -> None:
        try:
            while True:
                ev = self.debugger.event_queue.get_nowait()
                self._handle_event(ev)
        except Exception:
            pass
        finally:
            self.after(50, self._poll_events)

    def _handle_event(self, ev: Dict[str, Any]) -> None:
        et = ev.get("type")
        if et == "program_start":
            self._log("Program started")
        elif et == "program_end":
            reason = ev.get("reason", "normal exit")
            self._log(f"Program ended ({reason})")
        elif et == "exception":
            self._log("Exception occurred:")
            self._log(ev.get("exception", ""))
            self._log(ev.get("traceback", ""))
        elif et == "stopped":
            self._on_stopped(ev)

    def _on_stopped(self, ev: Dict[str, Any]) -> None:
        filename = ev.get("filename")
        lineno = ev.get("lineno")
        reason = ev.get("reason")

        # If stopped in another file, try to load it for context
        if filename and os.path.isfile(filename):
            if os.path.abspath(filename) != (self.current_file or ""):
                self._load_file(filename)

        if lineno:
            self._highlight_line(lineno)
            self._log(f"Stopped at {filename}:{lineno} ({reason})")

        # Update variables
        locals_map = ev.get("locals", {})
        self._update_vars(locals_map)

        # Update stack
        stack = ev.get("stack", [])
        self._update_stack(stack)

    # ---------- UI helpers ----------
    def _highlight_line(self, lineno: int) -> None:
        self.code_text.configure(state=tk.NORMAL)
        self.code_text.tag_remove("current_line", "1.0", tk.END)
        self.code_text.tag_add("current_line", f"{lineno}.0",
                               f"{lineno}.0 lineend")
        self.code_text.see(f"{lineno}.0")
        self.code_text.configure(state=tk.DISABLED)
        self._current_line = lineno
        self._redraw_gutter()

    def _update_vars(self, locals_map: Dict[str, Any]) -> None:
        self.vars_tree.delete(*self.vars_tree.get_children())
        for name in sorted(locals_map.keys()):
            self.vars_tree.insert("", tk.END,
                                  values=(f"{name} = {locals_map[name]}",))

    def _update_stack(self, stack: List[Dict[str, Any]]) -> None:
        self.stack_list.delete(0, tk.END)
        for fr in stack:
            fn = fr.get("filename", "?")
            ln = fr.get("lineno", "?")
            func = fr.get("function", "?")
            self.stack_list.insert(tk.END,
                                   f"{os.path.basename(fn)}:{ln} — {func}")

    def _toggle_bp(self) -> None:
        if not self.current_file:
            messagebox.showwarning("No file", "Open a Python file first.")
            return
        try:
            ln_text = self.bp_entry.get().strip()
            if not ln_text.isdigit():
                messagebox.showwarning("Line number",
                                       "Enter a valid line number")
                return
            ln = int(ln_text)
            if ln in self.breakpoints:
                self.breakpoints.remove(ln)
                self.debugger.clear_breakpoint(self.current_file, ln)
                self._log(f"Cleared breakpoint at {ln}")
            else:
                self.breakpoints.append(ln)
                self.debugger.set_breakpoint(self.current_file, ln)
                self._log(f"Set breakpoint at {ln}")
            self.breakpoints = sorted(set(self.breakpoints))
            self._refresh_bp_list()
            self._refresh_bp_highlight()
        except Exception as e:
            messagebox.showerror("Breakpoint error", str(e))

    def _clear_all_bps(self) -> None:
        if not self.current_file:
            return
        self.breakpoints.clear()
        self.debugger.clear_all_breakpoints(self.current_file)
        self._refresh_bp_list()
        self._refresh_bp_highlight()
        self._log("Cleared all breakpoints")

    def _refresh_bp_list(self) -> None:
        self.bp_list.delete(0, tk.END)
        for ln in self.breakpoints:
            self.bp_list.insert(tk.END, f"{ln}")

    def _refresh_bp_highlight(self) -> None:
        # Breakpoints: no code-line highlight — only gutter markers
        self.code_text.configure(state=tk.NORMAL)
        self.code_text.tag_remove("bp_line", "1.0", tk.END)
        self.code_text.configure(state=tk.DISABLED)
        self._redraw_gutter()

    def _log(self, msg: str) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, msg + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _on_close(self) -> None:
        try:
            self.debugger.stop()
        except Exception:
            pass
        self.destroy()

    # ---------- Theme and gutter helpers ----------
    def _init_theme(self) -> None:
        self.colors = {
            "code_bg": "#1e1e1e",
            "code_fg": "#d4d4d4",
            "cur_line_bg": "#2d2a1e",
            "bp_line_bg": "#3a1f1f",
            "gutter_bg": "#252526",
            "gutter_fg": "#858585",
            "gutter_cur_fg": "#ffd866",
            "gutter_bp_fg": "#ff5555",
        }
        try:
            style = ttk.Style(self)
            # Prefer a neutral ttk theme
            try:
                style.theme_use("clam")
            except Exception:
                pass
            self.configure(bg=self.colors[
                "code_bg"])  # window background for non-ttk areas
        except Exception:
            pass

    def _on_text_yscroll(self, first: str, last: str) -> None:
        # Update scrollbar and redraw gutter
        if self._y_scroll is not None:
            self._y_scroll.set(first, last)
        self._redraw_gutter()

    def _on_vscrollbar(self, *args) -> None:
        # Scroll the text and redraw gutter
        self.code_text.yview(*args)
        self._redraw_gutter()

    def _visible_first_last_line(self) -> tuple[int, int]:
        try:
            first_index = self.code_text.index("@0,0")
            last_index = self.code_text.index(
                f"@0,{self.code_text.winfo_height()}")
            fline = int(first_index.split(".")[0])
            lline = int(last_index.split(".")[0])
            return fline, max(fline, lline)
        except Exception:
            return 1, 1

    def _redraw_gutter(self) -> None:
        if not self.gutter:
            return
        self.gutter.delete("all")
        # Adjust width based on total lines
        try:
            total_lines = int(self.code_text.index("end-1c").split(".")[0])
        except Exception:
            total_lines = 1
        digits = max(2, len(str(total_lines)))
        width = max(40, 12 + digits * 8 + 14)
        self.gutter.configure(width=width, background=self.colors["gutter_bg"])

        first, last = self._visible_first_last_line()
        y = 0
        for line in range(first, last + 1):
            dli = self.code_text.dlineinfo(f"{line}.0")
            if not dli:
                continue
            y = dli[1]
            # Choose color for current line number
            ln_color = self.colors["gutter_cur_fg"] \
                if self._current_line == line else self.colors["gutter_fg"]
            self.gutter.create_text(width - 6, y, anchor="ne", fill=ln_color,
                                    text=str(line), font=("Menlo", 11))
            # Draw breakpoint marker
            if line in self.breakpoints:
                r = 5
                cx = 8
                cy = y + dli[3] // 2
                self.gutter.create_oval(
                    cx - r, cy - r, cx + r, cy + r,
                    fill=self.colors["gutter_bp_fg"],
                    width=0
                )

    def _on_gutter_click(self, event: tk.Event) -> None:
        # Toggle breakpoint at clicked line
        try:
            index = self.code_text.index(f"@0,{event.y}")
            line = int(index.split(".")[0])
        except Exception:
            return
        if not self.current_file:
            messagebox.showwarning("No file", "Open a Python file first.")
            return
        if line in self.breakpoints:
            self.breakpoints.remove(line)
            self.debugger.clear_breakpoint(self.current_file, line)
            self._log(f"Cleared breakpoint at {line}")
        else:
            self.breakpoints.append(line)
            self.debugger.set_breakpoint(self.current_file, line)
            self._log(f"Set breakpoint at {line}")
        self.breakpoints = sorted(set(self.breakpoints))
        self._refresh_bp_list()
        self._refresh_bp_highlight()


if __name__ == "__main__":
    app = DebuggerApp()
    app.mainloop()
