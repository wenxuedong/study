#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows GUI for download_douyin_fixed_v3.py (Tkinter; no extra GUI package)."""
from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_DIR = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
           else Path(__file__).resolve().parent)
DOWNLOADER = APP_DIR / "download_douyin_fixed_v4.py"


class DouyinDownloaderGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("抖音视频高清下载器")
        # Custom application icon for the title bar and Windows taskbar.
        self._app_icon_image = tk.PhotoImage(file=str(APP_DIR / "douyin_downloader_icon.png"))
        self.root.iconphoto(True, self._app_icon_image)
        icon_file = APP_DIR / "douyin_downloader_icon.ico"
        if icon_file.is_file():
            try:
                self.root.iconbitmap(str(icon_file))
            except tk.TclError:
                pass
        # Use most of the available screen, leaving a small margin at the
        # top and bottom. Cap the size so very large monitors do not create
        # an unnecessarily huge window.
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        win_w = min(1200, max(900, int(screen_w * 0.92)))
        win_h = min(850, max(600, int(screen_h * 0.90)))
        win_w = min(win_w, screen_w - 20)
        win_h = min(win_h, screen_h - 40)
        pos_x = max(10, (screen_w - win_w) // 2)
        pos_y = max(10, (screen_h - win_h) // 2)
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.root.minsize(min(900, win_w), min(580, win_h))
        self.root.configure(bg="#f3f5f7")

        self.events: queue.Queue = queue.Queue()
        self.process: subprocess.Popen | None = None
        self.worker: threading.Thread | None = None
        self.busy = False
        self.stop_requested = False

        self.url_var = tk.StringVar()
        self.output_var = tk.StringVar(value=str(APP_DIR / "douyin_downloads"))
        self.status_var = tk.StringVar(value="就绪：默认使用 PR #17826 修复版")
        self.progress_var = tk.DoubleVar(value=0)
        self.quality_var = tk.StringVar(value="尚未获取视频画质")
        self.selected_format_id: str | None = None
        self.format_rows: dict[str, tuple] = {}
        self.last_checked_url = ""

        self._style()
        self._build()
        self.root.after(100, self._poll_events)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#f3f5f7")
        style.configure("Panel.TFrame", background="#ffffff")
        style.configure("TLabel", background="#f3f5f7", foreground="#263238",
                        font=("Microsoft YaHei UI", 10))
        style.configure("Panel.TLabel", background="#ffffff", foreground="#263238",
                        font=("Microsoft YaHei UI", 10))
        style.configure("Title.TLabel", background="#f3f5f7", foreground="#17212b",
                        font=("Microsoft YaHei UI", 19, "bold"))
        style.configure("Hint.TLabel", background="#ffffff", foreground="#687782",
                        font=("Microsoft YaHei UI", 9))
        style.configure("TButton", font=("Microsoft YaHei UI", 9), padding=(7, 4))
        style.configure("Accent.TButton", font=("Microsoft YaHei UI", 9, "bold"),
                        padding=(10, 5))
        style.configure(
            "Horizontal.TProgressbar", thickness=14,
            background="#1685e5", troughcolor="#dce6f1",
            bordercolor="#c5d3e0", lightcolor="#1685e5", darkcolor="#1685e5"
        )

    def _build(self):
        # Main page scroll area: keep every section reachable on smaller screens.
        page = ttk.Frame(self.root)
        page.pack(fill="both", expand=True)

        self.page_canvas = tk.Canvas(
            page, highlightthickness=0, bd=0, bg="#f3f5f7"
        )
        page_scroll = ttk.Scrollbar(
            page, orient="vertical", command=self.page_canvas.yview
        )
        self.page_canvas.configure(yscrollcommand=page_scroll.set)
        self.page_canvas.pack(side="left", fill="both", expand=True)
        page_scroll.pack(side="right", fill="y")

        outer = ttk.Frame(self.page_canvas, padding=18)
        self.page_window = self.page_canvas.create_window(
            (0, 0), window=outer, anchor="nw"
        )

        def update_scroll_region(_event=None):
            self.page_canvas.configure(
                scrollregion=self.page_canvas.bbox("all")
            )

        def fit_content_size(event):
            # Stretch the page to at least the visible canvas height. This
            # gives expandable sections (especially the log) the extra room
            # when the window is maximized, while retaining page scrolling
            # whenever the content is taller than the viewport.
            requested_height = outer.winfo_reqheight()
            content_height = max(requested_height, event.height)
            self.page_canvas.itemconfigure(
                self.page_window, width=event.width, height=content_height
            )
            self.page_canvas.configure(
                scrollregion=(0, 0, event.width, content_height)
            )

        outer.bind("<Configure>", update_scroll_region)
        self.page_canvas.bind("<Configure>", fit_content_size)

        # Mouse wheel scrolling (Windows and Linux); Shift+wheel remains native.
        def over_inner_scroll_area(widget):
            # Walk up the widget hierarchy; don't hijack wheel events over
            # the format Treeview or the log Text widget.
            while widget is not None:
                if widget is self.format_tree or widget is self.log:
                    return True
                parent_name = widget.winfo_parent()
                if not parent_name:
                    break
                try:
                    widget = widget.nametowidget(parent_name)
                except KeyError:
                    break
            return False

        def on_mousewheel(event):
            if over_inner_scroll_area(event.widget):
                return
            if getattr(event, "delta", 0):
                self.page_canvas.yview_scroll(
                    int(-1 * (event.delta / 120)), "units"
                )
                return "break"

        self.page_canvas.bind_all("<MouseWheel>", on_mousewheel)

        title_row = ttk.Frame(outer)
        title_row.pack(fill="x", pady=(0, 16))
        ttk.Label(
            title_row, text="抖音视频高清下载器", style="Title.TLabel"
        ).pack(side="left")
        ttk.Label(
            title_row,
            text="粘贴分享链接，选择保存位置，自动获取当前可访问的最高画质。",
            style="Hint.TLabel",
        ).pack(side="left", padx=(14, 0), pady=(7, 0))

        panel = ttk.Frame(outer, style="Panel.TFrame", padding=16)
        panel.pack(fill="x")
        ttk.Label(panel, text="视频分享链接", style="Panel.TLabel").pack(anchor="w")
        self.url_text = tk.Text(
            panel, height=2, wrap="word", font=("Microsoft YaHei UI", 10),
            relief="solid", bd=1, padx=9, pady=8
        )
        self.url_text.pack(fill="x", pady=(5, 8))
        self.url_text.insert("1.0", "")

        # Save path and actions share one compact row to avoid wasting
        # vertical space; the URL input remains the only full-width field.
        path_row = ttk.Frame(panel, style="Panel.TFrame")
        path_row.pack(fill="x", pady=(7, 0))
        ttk.Label(path_row, text="保存目录", style="Panel.TLabel").pack(
            side="left", padx=(0, 8)
        )
        self.path_entry = ttk.Entry(path_row, textvariable=self.output_var)
        self.path_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(path_row, text="选择文件夹…", command=self._choose_folder).pack(
            side="left", padx=(8, 8)
        )
        self.check_btn = ttk.Button(
            path_row, text="检测可用清晰度", command=self._check_formats
        )
        self.check_btn.pack(side="left", padx=(0, 8))
        self.download_btn = ttk.Button(
            path_row, text="开始下载", style="Accent.TButton", command=self._download
        )
        self.download_btn.pack(side="left")

        info = ttk.Frame(outer, style="Panel.TFrame", padding=14)
        info.pack(fill="x", pady=(10, 0))
        ttk.Label(info, text="下载进度", style="Panel.TLabel").pack(anchor="w")
        self.progress = ttk.Progressbar(
            info, variable=self.progress_var, maximum=100, mode="determinate"
        )
        self.progress.pack(fill="x", pady=(9, 5))
        self.progress_label = ttk.Label(info, text="0%", style="Hint.TLabel")
        self.progress_label.pack(anchor="e")
        self.quality_label = ttk.Label(
            info, textvariable=self.quality_var, style="Panel.TLabel",
            font=("Microsoft YaHei UI", 10, "bold")
        )
        self.quality_label.pack(anchor="w", pady=(4, 0))
        format_panel = ttk.Frame(outer, style="Panel.TFrame", padding=12)
        format_panel.pack(fill="x", pady=(10, 0))
        format_header = ttk.Frame(format_panel, style="Panel.TFrame")
        format_header.pack(fill="x")
        ttk.Label(format_header, text="可选下载清晰度（检测后选择一项）",
                  style="Panel.TLabel").pack(side="left")
        self.format_hint_var = tk.StringVar(value="尚未检测格式；不选择时自动下载推荐的最高画质。")
        ttk.Label(format_header, textvariable=self.format_hint_var,
                  style="Hint.TLabel").pack(side="right")

        columns = ("format_id", "resolution", "fps", "size", "bitrate", "codec", "description")
        tree_wrap = ttk.Frame(format_panel, style="Panel.TFrame")
        tree_wrap.pack(fill="both", expand=True, pady=(8, 4))
        self.format_tree = ttk.Treeview(tree_wrap, columns=columns, show="headings",
                                        height=7, selectmode="browse")
        headings = {
            "format_id": ("格式 ID", 190),
            "resolution": ("分辨率", 105),
            "fps": ("帧率", 65),
            "size": ("大小", 85),
            "bitrate": ("码率", 85),
            "codec": ("编码", 75),
            "description": ("说明", 260),
        }
        for col, (label, width) in headings.items():
            self.format_tree.heading(col, text=label)
            self.format_tree.column(col, width=width, minwidth=55,
                                    anchor="w", stretch=(col == "description"))
        self.format_tree.pack(side="left", fill="both", expand=True)
        format_scroll = ttk.Scrollbar(
            tree_wrap, orient="vertical", command=self.format_tree.yview
        )
        self.format_tree.configure(yscrollcommand=format_scroll.set)
        format_scroll.pack(side="right", fill="y")
        self.format_tree.bind("<<TreeviewSelect>>", self._on_format_selected)
        ttk.Label(
            format_panel,
            text="点击列表中的格式即可选择，随后点击「开始下载」。",
            style="Hint.TLabel",
        ).pack(anchor="e", pady=(3, 0))

        log_panel = ttk.Frame(outer, style="Panel.TFrame", padding=14)
        log_panel.pack(fill="both", expand=True, pady=(10, 0))
        header = ttk.Frame(log_panel, style="Panel.TFrame")
        header.pack(fill="x")
        ttk.Label(header, text="运行日志", style="Panel.TLabel").pack(side="left")
        ttk.Button(header, text="清空日志", command=self._clear_log).pack(side="right")
        log_wrap = ttk.Frame(log_panel, style="Panel.TFrame")
        log_wrap.pack(fill="both", expand=True, pady=(8, 0))
        self.log = tk.Text(
            log_wrap, height=10, wrap="word", font=("Consolas", 9),
            bg="#101820", fg="#d9e2ec", insertbackground="#ffffff",
            relief="flat", padx=10, pady=9, state="disabled"
        )
        scroll = ttk.Scrollbar(log_wrap, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(10, 0))
        ttk.Label(bottom, textvariable=self.status_var).pack(side="left")
        self.stop_btn = ttk.Button(bottom, text="停止任务", command=self._stop, state="disabled")
        self.stop_btn.pack(side="right")

    def _append_log(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", text.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _choose_folder(self):
        chosen = filedialog.askdirectory(
            title="选择视频保存目录",
            initialdir=self.output_var.get() or str(APP_DIR),
            mustexist=False,
        )
        if chosen:
            self.output_var.set(chosen)

    def _get_url(self) -> str:
        return self.url_text.get("1.0", "end").strip()

    def _validate(self) -> bool:
        if not DOWNLOADER.is_file():
            messagebox.showerror(
                "找不到下载脚本",
                "请把 download_douyin_fixed_v4.py 和本 GUI 放在同一个文件夹。",
            )
            return False
        if not self._get_url():
            messagebox.showwarning("缺少链接", "请先粘贴抖音分享链接或完整分享文案。")
            return False
        if not self.output_var.get().strip():
            messagebox.showwarning("缺少目录", "请选择视频保存目录。")
            return False
        return True

    def _start_task(self, list_formats: bool):
        if self.busy or not self._validate():
            return
        output_dir = Path(self.output_var.get()).expanduser()
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("目录不可用", str(exc))
            return

        # GUI may run under pythonw.exe; use the sibling python.exe for the
        # worker so stdout/stderr are reliably available through the pipe.
        if getattr(sys, "frozen", False):
            # Packaged mode: use the private Python runtime copied by build.bat.
            python_exe = APP_DIR / "_runtime" / "python.exe"
            if not python_exe.is_file():
                messagebox.showerror(
                    "运行环境缺失",
                    "没有找到程序自带的 Python 运行环境：\\n" + str(python_exe)
                )
                return
        else:
            python_exe = Path(sys.executable)
            if python_exe.name.lower() in ("pythonw.exe", "pythonw"):
                console_python = python_exe.with_name("python.exe")
                if console_python.is_file():
                    python_exe = console_python
        args = [
            str(python_exe), "-u", str(DOWNLOADER),
            "--output", str(output_dir),
        ]
        if list_formats:
            args.append("--list-formats")
        elif self.selected_format_id:
            args.extend(["--format-id", self.selected_format_id])
        args.append(self._get_url())

        if list_formats:
            self.last_checked_url = self._get_url()
            self.selected_format_id = None
            self.format_rows.clear()
            for item in self.format_tree.get_children():
                self.format_tree.delete(item)
            self.format_hint_var.set("正在读取可用格式……")

        self.busy = True
        self.stop_requested = False
        self.progress_var.set(0)
        self.quality_var.set("正在读取视频画质……")
        self.progress_label.configure(text="检测中…" if list_formats else "准备下载…")
        self.status_var.set("正在检测可用格式…" if list_formats else "正在下载…")
        self.download_btn.configure(state="disabled")
        self.check_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._append_log("=" * 58)
        self._append_log("执行命令：" + subprocess.list2cmdline(args))
        self._append_log("已启动任务，正在解析视频信息……")
        self._append_log("提示：画质以“最终视频画质”一行为准；进度显示当前下载流的进度。")

        self.worker = threading.Thread(
            target=self._run_process, args=(args, list_formats), daemon=True
        )
        self.worker.start()

    def _download(self):
        self._start_task(list_formats=False)

    def _check_formats(self):
        self._start_task(list_formats=True)

    def _run_process(self, args: list[str], list_formats: bool):
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONUTF8"] = "1"
            self.process = subprocess.Popen(
                args,
                cwd=str(APP_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
                env=env,
            )
            assert self.process.stdout is not None
            for line in self.process.stdout:
                self.events.put(("line", line.rstrip("\r\n"), list_formats))
            code = self.process.wait()
            self.events.put(("done", code, list_formats))
        except Exception as exc:
            self.events.put(("fatal", str(exc), list_formats))

    def _probe_media(self, filepath: str) -> dict | None:
        """Read actual output-file streams with ffprobe; never re-encode media."""
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            return None
        media_path = Path(filepath.strip().strip('"'))
        if not media_path.is_file():
            return None
        command = [
            ffprobe, "-v", "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,avg_frame_rate,bit_rate:"
            "format=bit_rate",
            "-of", "json", str(media_path),
        ]
        try:
            result = subprocess.run(
                command, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=20, check=False
            )
            if result.returncode != 0:
                return None
            import json
            data = json.loads(result.stdout or "{}")
            streams = data.get("streams", [])
            video = next((x for x in streams if x.get("codec_type") == "video"), None)
            audio = next((x for x in streams if x.get("codec_type") == "audio"), None)
            if not video:
                return None

            width, height = video.get("width"), video.get("height")
            resolution = f"{width}x{height}" if width and height else "未知分辨率"

            fps = "帧率未知"
            rate = video.get("avg_frame_rate")
            if rate and rate not in ("0/0", "N/A"):
                try:
                    numerator, denominator = rate.split("/", 1)
                    value = float(numerator) / float(denominator)
                    if value > 0:
                        fps = f"{value:.3g} fps"
                except (ValueError, ZeroDivisionError):
                    pass

            bitrate_value = video.get("bit_rate") or data.get("format", {}).get("bit_rate")
            bitrate = f"{int(bitrate_value) / 1000:.0f} kbps" if bitrate_value else "码率未知"
            return {
                "resolution": resolution,
                "fps": fps,
                "codec": video.get("codec_name", "编码未知"),
                "bitrate": bitrate,
                "audio_codec": audio.get("codec_name", "无音频") if audio else "无音频",
            }
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
            return None

    def _parse_format_line(self, line: str) -> tuple | None:
        """Parse yt-dlp's format table; tolerate Unicode or ASCII separators."""
        raw = line.strip()
        if not raw:
            return None
        raw = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", raw)
        parts = re.split(r"\s*[│|]\s*", raw, maxsplit=2)
        if len(parts) != 3:
            return None
        left, middle, right = (part.split() for part in parts)
        if len(left) < 3 or len(middle) < 2 or len(right) < 2:
            return None
        format_id = left[0]
        if format_id.lower() in ("id", "format"):
            return None
        ext = left[1]
        resolution = next(
            (v for v in left[2:] if re.fullmatch(r"\d{2,5}x\d{2,5}", v)),
            "未知"
        )
        fps = next(
            (v for v in left[2:] if re.fullmatch(r"\d+(?:\.\d+)?", v)),
            "未知"
        )
        size = middle[0]
        bitrate = middle[1]
        video_codec = right[0]
        audio_codec = right[1]
        more_info = " ".join(right[2:])
        description = f"{ext} | {more_info}".strip(" |")
        if audio_codec:
            description = f"{description} / 音频 {audio_codec}"
        return (format_id, resolution, fps, size, bitrate,
                video_codec, description, audio_codec)

    @staticmethod
    def _format_sort_key(row: tuple) -> tuple:
        """Sort by displayed file size (largest first), then resolution/FPS/bitrate."""
        size_text = str(row[3]).strip().lower()
        size_match = re.search(
            r"([0-9]+(?:\.[0-9]+)?)\s*(b|kb|kib|mb|mib|gb|gib)",
            size_text
        )
        size_bytes = -1.0
        if size_match:
            amount = float(size_match.group(1))
            unit = size_match.group(2)
            multipliers = {
                "b": 1,
                "kb": 1000,
                "kib": 1024,
                "mb": 1000 ** 2,
                "mib": 1024 ** 2,
                "gb": 1000 ** 3,
                "gib": 1024 ** 3,
            }
            size_bytes = amount * multipliers[unit]

        resolution = str(row[1])
        match = re.fullmatch(r"(\d{2,5})x(\d{2,5})", resolution)
        if match:
            width, height = int(match.group(1)), int(match.group(2))
            resolution_key = width * height
        else:
            resolution_key = -1

        def number(value):
            text = str(value).strip().lower()
            found = re.search(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", text)
            return float(found.group(0)) if found else -1.0

        # Tree rows: (format_id, resolution, fps, size, bitrate, codec, description)
        return (size_bytes, resolution_key, number(row[2]), number(row[4]))

    def _sort_format_tree(self):
        """Reorder the visible table after all format rows have been collected."""
        rows = list(self.format_rows.values())
        rows.sort(key=self._format_sort_key, reverse=True)
        for item in self.format_tree.get_children():
            self.format_tree.delete(item)
        for row in rows:
            format_id = str(row[0])
            self.format_tree.insert("", "end", iid=format_id, values=row)

    def _on_format_selected(self, _event=None):
        selection = self.format_tree.selection()
        if not selection:
            self.selected_format_id = None
            return
        values = self.format_tree.item(selection[0], "values")
        if not values:
            return
        self.selected_format_id = str(values[0])
        self.format_hint_var.set(f"已选择：{self.selected_format_id}（下载时使用此格式）")

    def _clear_format_selection(self):
        self.format_tree.selection_remove(self.format_tree.selection())
        self.selected_format_id = None
        self.format_hint_var.set("已清除选择；下载时自动选择推荐的最高画质。")

    def _handle_download_line(self, line: str):
        line = line.strip()
        if not line:
            return

        if line.startswith("GUI_PROGRESS|"):
            if self.stop_requested:
                return
            parts = line.split("|")
            if len(parts) >= 2:
                try:
                    value = max(0.0, min(100.0, float(parts[1])))
                    self.progress_var.set(value)
                    self.progress_label.configure(text=f"{value:.1f}%")
                    self.status_var.set(f"正在下载当前文件：{value:.1f}%")
                except (TypeError, ValueError):
                    pass
            return

        if line.startswith("GUI_QUALITY|"):
            parts = line.split("|", 6)
            resolution = parts[1] if len(parts) > 1 else "未知"
            fps = parts[2] if len(parts) > 2 else "NA"
            codec = parts[3] if len(parts) > 3 else "NA"
            vbr = parts[4] if len(parts) > 4 else "NA"
            tbr = parts[5] if len(parts) > 5 else "NA"
            format_id = parts[6] if len(parts) > 6 else "NA"
            fps_text = f"{fps} fps" if fps not in ("NA", "None", "null", "") else "帧率未知"
            codec_text = codec if codec not in ("NA", "None", "null", "") else "编码未知"
            bitrate = vbr if vbr not in ("NA", "None", "null", "", "0") else tbr
            bitrate_text = f"{bitrate} kbps" if bitrate not in ("NA", "None", "null", "", "0") else "码率未知"
            self.quality_var.set(f"已选流：{resolution} | {fps_text} | {codec_text} | {bitrate_text}")
            self._append_log(f"已选中：{resolution}，{fps_text}，编码 {codec_text}，码率 {bitrate_text}，格式 {format_id}")
            self.status_var.set(f"已选中画质：{resolution}")
            return

        if line.startswith("GUI_FINAL|"):
            # GUI_FINAL|resolution|fps|vcodec|vbr|tbr|filepath
            parts = line.split("|", 6)
            resolution = parts[1] if len(parts) > 1 else "未知"
            fps = parts[2] if len(parts) > 2 else "NA"
            codec = parts[3] if len(parts) > 3 else "NA"
            vbr = parts[4] if len(parts) > 4 else "NA"
            tbr = parts[5] if len(parts) > 5 else "NA"
            filepath = parts[6] if len(parts) > 6 else ""

            # Prefer probing the actual file on disk over yt-dlp's format metadata.
            probe = self._probe_media(filepath) if filepath else None
            if probe:
                resolution = probe.get("resolution", resolution)
                fps = probe.get("fps", fps)
                codec = probe.get("codec", codec)
                bitrate = probe.get("bitrate", "未知")
                audio_codec = probe.get("audio_codec", "未知")
                quality_text = (
                    f"最终文件：{resolution} | {fps} | {codec} | "
                    f"{bitrate} | 音频 {audio_codec}"
                )
                self.quality_var.set(quality_text)
                self._append_log(quality_text)
                self._append_log("最终文件参数由 FFprobe 实际检测。")
            else:
                fps_text = f"{fps} fps" if fps not in ("NA", "None", "null", "") else "帧率未知"
                codec_text = codec if codec not in ("NA", "None", "null", "") else "编码未知"
                bitrate = vbr if vbr not in ("NA", "None", "null", "", "0") else tbr
                bitrate_text = f"{bitrate} kbps" if bitrate not in ("NA", "None", "null", "", "0") else "码率未知"
                quality_text = f"最终视频画质：{resolution} | {fps_text} | {codec_text} | {bitrate_text}"
                self.quality_var.set(quality_text)
                self._append_log(quality_text)
                self._append_log("提示：未找到 FFprobe 或检测失败，以上为 yt-dlp 格式元数据。")

            if filepath:
                self._append_log(f"保存位置：{filepath}")
            return

        # 只显示对用户有用的提示/错误，过滤签名、调试和内部请求细节。
        important = (
            "ERROR", "WARNING", "错误", "失败", "下载完成", "已合并",
            "已修复", "正在获取", "识别到", "yt-dlp：", "yt-dlp:",
            "模式：", "执行失败", "完成"
        )
        if any(token.lower() in line.lower() for token in important):
            self._append_log(line)

    def _poll_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "line":
                    _, line, is_formats = event
                    if is_formats:
                        # 保留原始日志，同时把可选格式放入可点击的表格。
                        if line.strip():
                            self._append_log(line)
                        parsed = self._parse_format_line(line)
                        if parsed:
                            row = parsed[:7]
                            self.format_rows[parsed[0]] = row
                            # Avoid duplicate Treeview IDs for API/default variants.
                            if not self.format_tree.exists(parsed[0]):
                                self.format_tree.insert("", "end", iid=parsed[0],
                                                        values=row)
                            self.format_hint_var.set(
                                f"已读取 {len(self.format_rows)} 种格式；点击一行选择下载版本。"
                            )
                    else:
                        self._handle_download_line(line)
                elif kind == "done":
                    _, code, is_formats = event
                    was_stopped = self.stop_requested
                    self.busy = False
                    self.stop_requested = False
                    self.process = None
                    self.download_btn.configure(state="normal")
                    self.check_btn.configure(state="normal")
                    self.stop_btn.configure(state="disabled")
                    if was_stopped:
                        self.status_var.set("任务已停止。")
                        self.progress_label.configure(text="已停止")
                        self._append_log("任务已停止，下载进程及其子进程已退出。")
                    elif code == 0:
                        if is_formats:
                            self._sort_format_tree()
                            self.status_var.set("格式检测完成：已按分辨率从高到低排列，可选择后下载。")
                        else:
                            self.progress_var.set(100)
                            self.progress_label.configure(text="100%")
                            self.status_var.set("下载完成。")
                            messagebox.showinfo("完成", "任务已完成，请到选择的目录查看视频。")
                    else:
                        self.status_var.set(f"任务结束，退出代码：{code}（请查看日志）")
                elif kind == "fatal":
                    _, message, _ = event
                    self.busy = False
                    self.download_btn.configure(state="normal")
                    self.check_btn.configure(state="normal")
                    self.stop_btn.configure(state="disabled")
                    self.status_var.set("启动失败")
                    self._append_log("启动失败：" + message)
                    messagebox.showerror("启动失败", message)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_events)

    def _stop(self):
        process = self.process
        if not process or process.poll() is not None:
            self.status_var.set("当前没有正在运行的任务。")
            return

        if self.stop_requested:
            return

        self.stop_requested = True
        self.stop_btn.configure(state="disabled")
        self.status_var.set("正在停止任务及其下载子进程……")
        self.progress_label.configure(text="正在停止…")
        self._append_log("收到停止请求，正在结束下载进程树……")

        try:
            if os.name == "nt":
                # The downloader starts yt-dlp as a child process.
                # /T terminates the whole process tree, not just the wrapper.
                result = subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    text=True,
                    encoding="mbcs",
                    errors="replace",
                    timeout=10,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    check=False,
                )
                if result.returncode != 0 and process.poll() is None:
                    self._append_log(
                        "taskkill 未能结束全部进程，尝试终止主进程：" +
                        (result.stderr or result.stdout or "").strip()
                    )
                    process.kill()
            else:
                process.terminate()
        except (OSError, subprocess.SubprocessError) as exc:
            self._append_log(f"停止进程时出现异常，尝试强制终止：{exc}")
            try:
                process.kill()
            except OSError as kill_exc:
                self._append_log(f"强制终止失败：{kill_exc}")

    def _on_close(self):
        if self.busy:
            if not messagebox.askyesno("退出确认", "下载任务仍在运行，确定停止并退出吗？"):
                return
            self._stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    DouyinDownloaderGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
