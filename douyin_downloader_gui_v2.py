#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows GUI for download_douyin_fixed_v3.py (Tkinter; no extra GUI package)."""
from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_DIR = Path(__file__).resolve().parent
DOWNLOADER = APP_DIR / "download_douyin_fixed_v4.py"


class DouyinDownloaderGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("抖音视频高清下载器")
        self.root.geometry("920x820")
        self.root.minsize(820, 700)
        self.root.configure(bg="#f3f5f7")

        self.events: queue.Queue = queue.Queue()
        self.process: subprocess.Popen | None = None
        self.worker: threading.Thread | None = None
        self.busy = False

        self.url_var = tk.StringVar()
        self.output_var = tk.StringVar(value=str(APP_DIR / "douyin_downloads"))
        self.status_var = tk.StringVar(value="就绪：默认使用 PR #17826 修复版")
        self.progress_var = tk.DoubleVar(value=0)
        self.quality_var = tk.StringVar(value="尚未获取视频画质")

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
        style.configure("TButton", font=("Microsoft YaHei UI", 10), padding=(12, 7))
        style.configure("Accent.TButton", font=("Microsoft YaHei UI", 10, "bold"),
                        padding=(16, 9))
        style.configure("Horizontal.TProgressbar", thickness=14)

    def _build(self):
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="抖音视频高清下载器", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="粘贴分享链接，选择保存位置，自动获取当前可访问的最高画质。",
        ).pack(anchor="w", pady=(4, 16))

        panel = ttk.Frame(outer, style="Panel.TFrame", padding=16)
        panel.pack(fill="x")
        ttk.Label(panel, text="视频分享链接", style="Panel.TLabel").pack(anchor="w")
        self.url_text = tk.Text(
            panel, height=3, wrap="word", font=("Microsoft YaHei UI", 10),
            relief="solid", bd=1, padx=9, pady=8
        )
        self.url_text.pack(fill="x", pady=(7, 12))
        self.url_text.insert("1.0", "")

        ttk.Label(panel, text="保存目录", style="Panel.TLabel").pack(anchor="w")
        path_row = ttk.Frame(panel, style="Panel.TFrame")
        path_row.pack(fill="x", pady=(7, 10))
        self.path_entry = ttk.Entry(path_row, textvariable=self.output_var)
        self.path_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(path_row, text="选择文件夹…", command=self._choose_folder).pack(
            side="left", padx=(8, 0)
        )

        actions = ttk.Frame(panel, style="Panel.TFrame")
        actions.pack(fill="x")
        self.check_btn = ttk.Button(actions, text="检测可用清晰度", command=self._check_formats)
        self.check_btn.pack(side="left")
        self.download_btn = ttk.Button(
            actions, text="开始下载", style="Accent.TButton", command=self._download
        )
        self.download_btn.pack(side="right")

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
        ttk.Label(
            info,
            text="画质优先级：分辨率 > 帧率 > 视频码率；支持 H.264 / H.265，不进行视频转码。",
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(5, 0))

        log_panel = ttk.Frame(outer, style="Panel.TFrame", padding=14)
        log_panel.pack(fill="both", expand=True, pady=(10, 0))
        header = ttk.Frame(log_panel, style="Panel.TFrame")
        header.pack(fill="x")
        ttk.Label(header, text="运行日志", style="Panel.TLabel").pack(side="left")
        ttk.Button(header, text="清空日志", command=self._clear_log).pack(side="right")
        log_wrap = ttk.Frame(log_panel, style="Panel.TFrame")
        log_wrap.pack(fill="both", expand=True, pady=(8, 0))
        self.log = tk.Text(
            log_wrap, height=20, wrap="word", font=("Consolas", 9),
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

        args = [
            sys.executable, "-u", str(DOWNLOADER),
            "--output", str(output_dir),
        ]
        if list_formats:
            args.append("--list-formats")
        args.append(self._get_url())

        self.busy = True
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

    def _handle_download_line(self, line: str):
        line = line.strip()
        if not line:
            return

        if line.startswith("GUI_PROGRESS|"):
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
            parts = line.split("|", 4)
            resolution = parts[1] if len(parts) > 1 else "未知"
            fps = parts[2] if len(parts) > 2 else "NA"
            note = parts[3] if len(parts) > 3 else "NA"
            filepath = parts[4] if len(parts) > 4 else ""
            fps_text = f"{fps} fps" if fps not in ("NA", "None", "null", "") else "帧率未知"
            note_text = f"（{note}）" if note not in ("NA", "None", "null", "") else ""
            self.quality_var.set(f"最终视频画质：{resolution}  |  {fps_text}")
            self._append_log(f"最终视频画质：{resolution}，{fps_text}{note_text}")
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
                        # 格式检测时保留格式表，用户需要据此比较可用清晰度
                        if line.strip():
                            self._append_log(line)
                    else:
                        self._handle_download_line(line)
                elif kind == "done":
                    _, code, is_formats = event
                    self.busy = False
                    self.download_btn.configure(state="normal")
                    self.check_btn.configure(state="normal")
                    self.stop_btn.configure(state="disabled")
                    if code == 0:
                        if is_formats:
                            self.status_var.set("格式检测完成，请在日志中查看清晰度列表。")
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
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
                self.status_var.set("已请求停止任务…")
                self._append_log("用户请求停止任务。")
            except OSError as exc:
                self._append_log(f"停止失败：{exc}")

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
