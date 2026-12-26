#!/usr/bin/env python3
"""Download a Douyin video you own or are authorized to save.

Default: use the unmerged yt-dlp PR #17826 Douyin fix.
  python download_douyin_fixed_v3.py --list-formats "https://v.douyin.com/..."
  python download_douyin_fixed_v3.py "https://v.douyin.com/..."

Use installed stable yt-dlp instead:
  python download_douyin_fixed_v3.py --stable "https://v.douyin.com/..."

The PR code is experimental and is fetched from GitHub when first used.
"""
from __future__ import annotations

import argparse
import html
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

EXPERIMENTAL_PR_ARCHIVE = (
    "https://github.com/yt-dlp/yt-dlp/archive/refs/pull/17826/head.zip"
)
EXPERIMENTAL_CACHE = Path(__file__).resolve().with_name("_yt_dlp_pr_17826")


def extract_urls(items: list[str]) -> list[str]:
    found_urls: list[str] = []
    for item in items:
        item = html.unescape(item).replace(r"\/", "/")
        item = item.replace(r"https\://", "https://").replace(r"http\://", "http://")
        for url in re.findall(r"https?://[^\s<>\]\)]+", item):
            url = url.lstrip("\\").rstrip(".,;，。；\"'")
            if "douyin.com/" in url.lower():
                found_urls.append(url)
    return list(dict.fromkeys(found_urls))


def experimental_ytdlp_pythonpath(refresh: bool = False) -> str:
    """Download PR #17826 source safely into a local cache."""
    package_dir = EXPERIMENTAL_CACHE / "yt_dlp"
    if refresh and EXPERIMENTAL_CACHE.exists():
        shutil.rmtree(EXPERIMENTAL_CACHE)
    if package_dir.is_dir() and (package_dir / "__main__.py").is_file():
        return str(EXPERIMENTAL_CACHE)

    print("正在获取 yt-dlp PR #17826 最新代码（未合并实验分支）...")
    request = urllib.request.Request(
        EXPERIMENTAL_PR_ARCHIVE,
        headers={"User-Agent": "download-douyin-local-script"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        archive_bytes = response.read()

    EXPERIMENTAL_CACHE.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(
        prefix="yt-dlp-pr-17826-", dir=str(EXPERIMENTAL_CACHE.parent)
    ))
    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            members = archive.infolist()
            roots = {
                Path(member.filename).parts[0]
                for member in members
                if Path(member.filename).parts
            }
            if len(roots) != 1:
                raise RuntimeError("PR 压缩包目录结构异常")

            for member in members:
                parts = Path(member.filename).parts
                if not parts:
                    continue
                target = (staging / Path(*parts[1:])).resolve()
                if staging.resolve() not in target.parents and target != staging.resolve():
                    raise RuntimeError("PR 压缩包包含不安全的文件路径")
                if member.is_dir() or len(parts) == 1:
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)

        if not (staging / "yt_dlp" / "__main__.py").is_file():
            raise RuntimeError("PR 源码中没有找到 yt-dlp 主模块")

        if EXPERIMENTAL_CACHE.exists():
            shutil.rmtree(EXPERIMENTAL_CACHE)
        staging.replace(EXPERIMENTAL_CACHE)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return str(EXPERIMENTAL_CACHE)


def main() -> int:
    # The GUI reads this process' output as UTF-8. On Windows, redirected
    # stdout/stderr may otherwise use the active legacy code page.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="*", help="Douyin share text or URL")
    parser.add_argument("--url-file", type=Path, help="Text file containing share URLs")
    parser.add_argument("--output", type=Path, default=Path("douyin_downloads"))
    parser.add_argument("--cookies", type=Path, help="Optional Netscape cookies.txt")
    parser.add_argument("--no-cookies", action="store_true",
                        help="Do not use browser cookies in stable mode")
    parser.add_argument("--browser", default="chrome")
    parser.add_argument("--list-formats", action="store_true")
    parser.add_argument("--format-id", help="Explicit yt-dlp format ID selected in the GUI")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--stable", action="store_true",
                        help="Use installed stable yt-dlp instead of PR #17826")
    parser.add_argument("--refresh-pr", action="store_true",
                        help="Force re-download of PR #17826 source")
    args = parser.parse_args()

    if args.refresh_pr and args.stable:
        parser.error("--refresh-pr 不能与 --stable 同时使用")

    raw = list(args.urls)
    if args.url_file:
        try:
            raw.extend(
                line.strip()
                for line in args.url_file.read_text(encoding="utf-8-sig").splitlines()
                if line.strip() and not line.lstrip().startswith("#")
            )
        except OSError as exc:
            parser.error(f"无法读取链接文件：{exc}")

    urls = extract_urls(raw)
    if not urls:
        parser.error("没有识别到抖音链接，请传入完整分享文案或 v.douyin.com 链接。")

    env = os.environ.copy()
    # Keep yt-dlp (and this script when launched by the GUI) on the same
    # encoding as the GUI's UTF-8 pipe reader.
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    ytdlp_command = [sys.executable, "-m", "yt_dlp"]

    # PR #17826 is the default for this Douyin-specific script. This matters:
    # without this branch, yt-dlp will use the installed stable extractor and
    # reproduce the user's original 403 even though the PR source is cached.
    if not args.stable:
        try:
            patched_path = experimental_ytdlp_pythonpath(refresh=args.refresh_pr)
        except Exception as exc:
            print(f"获取 PR #17826 失败：{exc}", file=sys.stderr)
            return 2
        old_pythonpath = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            patched_path + (os.pathsep + old_pythonpath if old_pythonpath else "")
        )
        print(f"模式：PR #17826 实验修复版（源码目录：{patched_path}）", flush=True)
    else:
        print("模式：系统已安装的稳定版 yt-dlp（不使用 PR #17826 修复）", flush=True)

    version = subprocess.run(
        ytdlp_command + ["--version"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if version.returncode:
        print("yt-dlp 无法启动：", file=sys.stderr)
        print((version.stderr or version.stdout).strip(), file=sys.stderr)
        if args.stable:
            print(f"安装命令：{sys.executable} -m pip install -U yt-dlp", file=sys.stderr)
        return 2
    print("yt-dlp:", version.stdout.strip())

    cmd = ytdlp_command + [
        "--newline", "--continue",
        "--retries", "10", "--fragment-retries", "10",
        "--extractor-retries", "5", "--socket-timeout", "30",
    ]
    if args.verbose:
        cmd.append("--verbose")

    # PR mode can synthesize the required anonymous-session cookies itself.
    # Only attach a cookie file when the user explicitly supplies one.
    cookie_file = args.cookies
    if cookie_file is not None:
        if not cookie_file.is_file():
            parser.error(f"Cookie 文件不存在：{cookie_file}")
        cmd += ["--cookies", str(cookie_file.resolve())]
        print("使用用户明确指定的 Cookie 文件。")
    elif args.stable and not args.no_cookies:
        default_cookie_file = Path(__file__).resolve().with_name("douyin_cookies.txt")
        if default_cookie_file.is_file():
            cmd += ["--cookies", str(default_cookie_file)]
            print("稳定版模式：使用脚本目录下的 douyin_cookies.txt。")
        else:
            cmd += ["--cookies-from-browser", args.browser]
            print(f"稳定版模式：尝试读取 {args.browser} 浏览器 Cookie。")
    elif not args.stable:
        print("PR 模式：不自动附加旧 Cookie，由 PR 内置逻辑生成所需会话 Cookie。")
    else:
        print("稳定版模式：不使用 Cookie。")

    if args.list_formats:
        cmd += ["--list-formats"]
    else:
        args.output.mkdir(parents=True, exist_ok=True)
        cmd += [
            # GUI 专用进度行：避免依赖终端中的动态刷新/ANSI 百分比文本
            "--progress",
            "--progress-template",
            "download:GUI_PROGRESS|%(progress._percent)s|%(progress.downloaded_bytes)s|%(progress.total_bytes_estimate)s",
            "-f", args.format_id if args.format_id else "bestvideo*+bestaudio/best",
            # 画质优先级：分辨率 > 帧率 > 视频码率 > 总码率。
            # force 避免提取器自带的排序规则抢在用户指定的排序之前。
            "-S", "res,fps,vbr,tbr",
            "--format-sort-force",
            "--merge-output-format", "mp4",
            "--remux-video", "mp4",
            # 下载前显示所选流；完成后显示合并/封装后的最终文件信息。
            # vbr/tbr 单位为 kbps；缺失字段由 yt-dlp 输出 NA。
            "--print", "before_dl:GUI_QUALITY|%(resolution)s|%(fps)s|%(vcodec)s|%(vbr)s|%(tbr)s|%(format_id)s",
            "--print", "after_move:GUI_FINAL|%(resolution)s|%(fps)s|%(vcodec)s|%(vbr)s|%(tbr)s|%(filepath)s",
            "-o", str(args.output / "%(uploader).80B_%(id)s_%(format_id)s.%(ext)s"),
        ]

    cmd += urls
    print(f"识别到 {len(urls)} 条抖音链接。")
    print("PR #17826 当前代码包含签名、aid=6383 和 douyinvod Referer 相关修复；")
    print("最终清晰度仍以该视频接口实际返回的格式为准。")

    result = subprocess.run(cmd, check=False, env=env)
    if result.returncode:
        print(
            "\n执行失败。请发终端中从 [debug] 到 ERROR 附近的完整输出；"
            "不要发送 Cookie 文件或 Cookie 内容。"
        )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
