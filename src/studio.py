"""Small native launcher. The desktop and CLI share argument validation and jobs."""

from __future__ import annotations

import queue
import sys
import threading
import webbrowser
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import __version__, pipeline
from .common import DigestError, public_error, reporter
from .config import Config, load_config

SOURCES = {
    "本地文件 / 字幕": "--input",
    "icourse 单节链接": "",
    "icourse 整门课 ID": "--course-id",
    "HTTPS 媒体直链": "--url",
    "批量处理文件夹": "--folder",
    "从笔记目录续跑": "--resume",
    "重新排版已有笔记": "--render",
    "复制升级 v1 笔记": "--migrate",
    "创建跨课检索页": "--library",
}
MODES = {
    "原文摘录（本机）": "extractive",
    "仅转写（本机）": "transcript",
    "本机大模型": "local",
    "云端 AI": "ai",
}
NOTICES = {
    "extractive": "本机选择原句和生成填空题。首次转写可能需要下载 Whisper 模型。",
    "transcript": "只转写、导出字幕和可检索的逐字稿。首次转写可能需要下载模型。",
    "local": "转写和笔记将交给配置的本机模型服务。请先启动服务并确认它的数据处理方式。",
    "ai": "转写和笔记将发送至配置的云端模型，可能产生费用。请确认内容允许外发。",
}


@dataclass(frozen=True)
class Preferences:
    """Optional per-window choices. Never save credentials or write a config file."""

    language: str = ""
    output_language: str = ""
    words: str = ""
    precise: bool = False
    limit: int | None = None
    local_model: str = ""
    cloud_model: str = ""

    def apply(self, cfg: Config) -> Config:
        if self.limit is not None and self.limit < 1:
            raise DigestError("批量上限应为正整数。")
        return cfg.override(
            whisper_language=self.language or None,
            output_language=self.output_language or None,
            whisper_hotwords=self.words or None,
            word_timestamps=self.precise or None,
            local_model=self.local_model or None,
            deepseek_summary_model=self.cloud_model or None,
        )


def cloud_credentials(cfg: Config, prompt) -> Config | None:
    if cfg["mode"] != "ai":
        return cfg
    host = urlsplit(cfg.endpoint).hostname
    try:
        _ = cfg.api_key
        return cfg
    except DigestError:
        pass
    key = prompt(host)
    if not key or not key.strip():
        return None
    field = "deepseek_api_key" if host == "api.deepseek.com" else "api_key"
    return cfg.override(**{field: key.strip()})


def arguments(source: str, value: str, mode: str, device: str, model: str, output: str) -> list[str]:
    kind = SOURCES[source]
    value = value.strip().strip('"')
    if not value or value.startswith("-"):
        raise DigestError("请先选择文件、目录或粘贴链接和课程 ID。")
    args = [kind, value] if kind else [value]
    if kind == "--course-id":
        args.append("--all")
    if kind not in ("--render", "--migrate", "--library"):
        args.extend(["--mode", MODES[mode]])
        if device != "配置默认":
            args.extend(["--device", device, "--compute-type", "auto"])
        if model != "配置默认":
            args.extend(["--model", model])
    if output and kind not in ("--resume", "--render", "--library"):
        args.extend(["--output-dir", output])
    return args


class Studio:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk

        self.root = root
        self.messages = queue.Queue()
        self.stop = threading.Event()
        self.busy = False
        self.result = None
        self.destination = ""
        self.preferences = Preferences()
        self.root.title(f"Pipeline Digest　·　{__version__}")
        self.root.geometry("810x680")
        self.root.minsize(680, 605)
        self.root.configure(bg="#f7f9f6")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.option_add("*Font", ("Microsoft YaHei UI", 10))
        frame = tk.Frame(root, bg="#f7f9f6", padx=28, pady=20)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(9, weight=1)
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(
            "TButton",
            padding=(12, 8),
            background="#f0f4f1",
            foreground="#1c3c35",
            font=("Microsoft YaHei UI", 10),
        )
        style.configure("TCombobox", padding=(7, 6), font=("Microsoft YaHei UI", 10))
        style.configure("TEntry", padding=(7, 7))
        style.configure("TProgressbar", thickness=4, background="#007764", troughcolor="#dde7df")

        def label(text, row, col=0, **kw):
            item = tk.Label(frame, text=text, bg="#f7f9f6", fg="#344740", anchor="w", **kw)
            item.grid(row=row, column=col, padx=(0, 12), pady=6, sticky="w")
            return item

        def combo(parent, options, width):
            item = ttk.Combobox(parent, values=list(options), width=width, state="readonly")
            item.current(0)
            return item

        def row(number):
            holder = tk.Frame(frame, bg="#f7f9f6")
            holder.grid(row=number, column=1, sticky="ew", pady=5)
            return holder

        title = tk.Label(
            frame, text="Pipeline Digest", font=("Segoe UI", 22, "bold"), fg="#006b58", bg="#f7f9f6"
        )
        title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        actions = tk.Frame(frame, bg="#f7f9f6")
        actions.grid(row=0, column=1, sticky="e")
        self.doctor = ttk.Button(actions, text="检查环境", command=lambda: self.start("--doctor"))
        self.doctor.pack(side="left", padx=8)
        self.demo = ttk.Button(actions, text="体验示例", command=lambda: self.start("--demo"))
        self.demo.pack(side="left")
        label("输入类型", 1)
        top = row(1)
        self.source = combo(top, SOURCES, 21)
        self.source.pack(side="left")
        self.source.bind("<<ComboboxSelected>>", self.refresh)
        self.hint = tk.Label(top, text="", fg="#54685e", bg="#f7f9f6", anchor="w")
        self.hint.pack(side="left", padx=10)
        label("来源", 2)
        entry = row(2)
        self.location = ttk.Entry(entry)
        self.location.pack(side="left", fill="x", expand=True)
        self.choose = ttk.Button(entry, text="选择…", command=self.select)
        self.choose.pack(side="left", padx=(10, 0))
        label("处理方式", 3)
        settings = row(3)
        self.mode = combo(settings, MODES, 19)
        self.mode.pack(side="left")
        self.mode.bind("<<ComboboxSelected>>", self.refresh)
        tk.Label(settings, text="设备", bg="#f7f9f6").pack(side="left", padx=(14, 5))
        self.device = combo(settings, ["配置默认", "auto", "cuda", "cpu"], 9)
        self.device.pack(side="left")
        tk.Label(settings, text="语音模型", bg="#f7f9f6").pack(side="left", padx=(14, 5))
        self.model = combo(
            settings, ["配置默认", "tiny", "base", "small", "medium", "turbo", "large-v3"], 10
        )
        self.model.pack(side="left")
        self.privacy = label("", 4, 1, justify="left", wraplength=560)
        label("输出位置", 5)
        out = row(5)
        self.dest = tk.Label(
            out, text="使用配置目录，默认 ./output", anchor="w", bg="#f7f9f6", fg="#54685e"
        )
        self.dest.pack(side="left", fill="x", expand=True)
        self.change = ttk.Button(out, text="更改…", command=self.select_output)
        self.change.pack(side="right")
        buttons = tk.Frame(frame, bg="#f7f9f6")
        buttons.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(16, 10))
        self.go = tk.Button(
            buttons,
            text="开始处理",
            command=self.start,
            padx=23,
            pady=8,
            relief="flat",
            fg="white",
            bg="#006b58",
            activebackground="#095549",
            activeforeground="white",
        )
        self.go.pack(side="left")
        self.cancel = ttk.Button(buttons, text="停止", command=self.request_stop, state="disabled")
        self.cancel.pack(side="left", padx=8)
        self.options = ttk.Button(buttons, text="处理选项…", command=self.configure)
        self.options.pack(side="left")
        self.view = ttk.Button(buttons, text="打开结果", command=self.open_result, state="disabled")
        self.view.pack(side="right")
        self.bar = ttk.Progressbar(frame, mode="indeterminate")
        self.bar.grid(row=7, column=0, columnspan=2, sticky="ew")
        self.status = label("准备就绪", 8)
        self.status.grid_configure(columnspan=2)
        self.log = tk.Text(
            frame,
            bg="#172c27",
            fg="#dfefe7",
            font=("Microsoft YaHei UI", 10),
            relief="flat",
            state="disabled",
            height=8,
            padx=14,
            pady=12,
            wrap="word",
        )
        self.log.grid(row=9, column=0, columnspan=2, sticky="nsew")
        self.append("第一次使用可点「体验示例」。不需要校园登录、模型或 API Key。")
        self.append("请只处理已获授权的内容。模型和云端密钥的配置方法见 USAGE.md。")
        self.refresh()
        self.root.after(100, self.drain)

    def refresh(self, event=None):
        kind = SOURCES[self.source.get()]
        same = kind in ("--resume", "--render", "--library")
        processing = kind not in ("--migrate", "--render", "--library")
        limit = self.preferences.limit
        bulk = f"只处理前 {limit} 项" if limit else "将处理整门课的全部可用录像"
        self.choose.config(
            state="normal"
            if kind in ("--input", "--folder", "--resume", "--render", "--migrate", "--library")
            else "disabled"
        )
        self.hint.config(
            text={
                "": "粘贴 livingroom 页的完整地址",
                "--url": "需要可直接读取的媒体文件",
                "--course-id": bulk,
                "--folder": bulk if limit else "只读取目录第一层，不进入子目录",
                "--input": "音视频、SRT、VTT 或转写 JSON",
                "--library": "选择包含多个单节笔记的上级目录",
            }.get(kind, "请选择目录")
        )
        for box in (self.mode, self.model, self.device):
            box.config(state="readonly" if processing else "disabled")
        self.options.config(state="normal" if processing and not self.busy else "disabled")
        self.change.config(state="disabled" if same else "normal")
        self.dest.config(
            text="在原笔记目录内更新"
            if same
            else self.destination[-56:] or "使用配置目录，默认 ./output"
        )
        mode = MODES[self.mode.get()]
        notice = NOTICES[mode]
        if processing and mode in ("ai", "local"):
            try:
                cfg = self.preferences.apply(load_config().override(mode=mode))
                notice = f"{urlsplit(cfg.endpoint).netloc} · {cfg.model}　{notice}"
            except DigestError as exc:
                notice = str(exc)
        self.go.config(text="开始云端总结" if processing and mode == "ai" else "开始处理")
        self.privacy.config(
            text="生成的 library.html 内含所有匹配节次的逐字稿全文，请妥善保管。"
            if kind == "--library"
            else "使用已有摘要和逐字稿，无需调用模型。"
            if kind in ("--migrate", "--render")
            else notice,
            fg="#94452a" if processing and mode == "ai" else "#54685e",
        )

    def configure(self):
        import tkinter as tk
        from tkinter import messagebox, ttk

        win = tk.Toplevel(self.root)
        win.title("处理选项")
        win.transient(self.root)
        win.resizable(False, False)
        form = ttk.Frame(win, padding=22)
        form.pack()
        current = self.preferences
        fields = {}
        for i, (name, title, value) in enumerate(
            (
                ("language", "语音识别（zh / en / auto）", current.language),
                ("output_language", "笔记语言（zh / en）", current.output_language),
                ("words", "课程术语（逗号分隔）", current.words),
                ("limit", "批量处理前几项", current.limit or ""),
                ("local_model", "本机聊天模型", current.local_model),
                ("cloud_model", "云端聊天模型", current.cloud_model),
            )
        ):
            ttk.Label(form, text=title).grid(row=i, column=0, sticky="w", padx=(0, 14), pady=5)
            field = ttk.Entry(form, width=32)
            field.insert(0, value)
            field.grid(row=i, column=1, sticky="ew", pady=5)
            fields[name] = field
        precise = tk.BooleanVar(win, current.precise)
        ttk.Checkbutton(form, text="启用词级对齐，细化字幕时间（更慢）", variable=precise).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=10
        )
        ttk.Label(form, text="留空沿用配置。批量上限留空将处理全部。仅在本窗口有效。").grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(0, 16)
        )

        def apply():
            values = {name: entry.get().strip() for name, entry in fields.items()}
            try:
                values["limit"] = int(values["limit"]) if values["limit"] else None
                chosen = Preferences(**values, precise=precise.get())
                chosen.apply(Config())
            except (ValueError, DigestError) as exc:
                messagebox.showerror(
                    "选项有误",
                    str(exc) if isinstance(exc, DigestError) else "批量上限应为正整数。",
                    parent=win,
                )
                return
            self.preferences = chosen
            self.refresh()
            win.destroy()

        ttk.Button(form, text="应用", command=apply).grid(row=8, column=1, sticky="e")
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Return>", lambda e: apply())
        win.grab_set()
        fields["language"].focus_set()

    def select(self):
        from tkinter import filedialog

        path = (
            filedialog.askopenfilename()
            if SOURCES[self.source.get()] == "--input"
            else filedialog.askdirectory()
        )
        if path:
            self.location.delete(0, "end")
            self.location.insert(0, path)

    def select_output(self):
        from tkinter import filedialog

        self.destination = filedialog.askdirectory() or self.destination
        self.refresh()

    def append(self, message):
        self.log.config(state="normal")
        self.log.insert("end", message + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def start(self, special=None):
        if self.busy:
            return
        try:
            if special:
                argv = [special]
                if special == "--demo" and self.destination:
                    argv.extend(["--output-dir", self.destination])
                if special == "--doctor":
                    argv.extend(["--mode", MODES[self.mode.get()]])
                    if self.device.get() != "配置默认":
                        argv.extend(["--device", self.device.get(), "--compute-type", "auto"])
                    if self.model.get() != "配置默认":
                        argv.extend(["--model", self.model.get()])
            else:
                argv = arguments(
                    self.source.get(),
                    self.location.get(),
                    self.mode.get(),
                    self.device.get(),
                    self.model.get(),
                    self.destination,
                )
                if self.preferences.limit and ("--all" in argv or "--folder" in argv):
                    argv.extend(["--limit", str(self.preferences.limit)])
            args = pipeline.parse_args(argv)
            cfg = pipeline.configured(args)
            if args.demo or args.library:
                cfg = cfg.override(output_language=self.preferences.output_language or None)
            elif not (args.migrate or args.render):
                cfg = self.preferences.apply(cfg)
                if not args.doctor and cfg["mode"] == "ai":
                    from tkinter.simpledialog import askstring

                    cfg = cloud_credentials(
                        cfg,
                        lambda host: askstring(
                            "本次云端总结",
                            f"接收方为 {host}，将发送转写和笔记，可能产生费用。\n"
                            "请输入该服务的 API Key，仅用于本次任务，不写入磁盘。",
                            show="*",
                            parent=self.root,
                        ),
                    )
                    if cfg is None:
                        self.append("已取消本次云端任务。")
                        return
        except DigestError as exc:
            self.append(str(exc))
            return
        except SystemExit:
            self.append("请检查输入和选项。")
            return
        self.busy = True
        self.stop.clear()
        self.status.config(text="正在处理…")
        self.bar.start(14)
        for button in (self.go, self.demo, self.doctor, self.view, self.options):
            button.config(state="disabled")
        self.cancel.config(state="normal")
        self.append("—" * 24)
        threading.Thread(target=self.work, args=(args, cfg), daemon=False).start()

    def work(self, args, cfg):
        def report(message):
            self.messages.put(("log", message))
            if self.stop.is_set():
                raise KeyboardInterrupt

        token = reporter.set(report)
        try:
            path, failures = pipeline.run(args, cfg)
            self.messages.put(("done", (path, "请检查上面的提示" if failures else "已完成")))
        except KeyboardInterrupt:
            self.messages.put(("done", (None, "已停止，可以重新运行续跑。")))
        except Exception as exc:
            self.messages.put(("log", public_error(exc)))
            self.messages.put(("done", (None, "处理失败")))
        finally:
            reporter.reset(token)

    def drain(self):
        while not self.messages.empty():
            event, value = self.messages.get()
            if event == "log":
                self.append(value)
                continue
            self.result, message = value
            self.busy = False
            self.status.config(text=message)
            self.bar.stop()
            self.cancel.config(state="disabled")
            for button in (self.go, self.demo, self.doctor):
                button.config(state="normal")
            self.refresh()
            if self.result:
                self.append(str(self.result))
                self.view.config(state="normal")
        self.root.after(100, self.drain)

    def open_result(self):
        if self.result:
            webbrowser.open(self.result.resolve().as_uri())

    def request_stop(self):
        self.stop.set()
        self.status.config(text="正在停止，等待当前处理步骤或网络请求结束…")
        self.cancel.config(state="disabled")

    def close(self):
        if self.busy:
            self.request_stop()
        else:
            self.root.destroy()


def main() -> int:
    try:
        import tkinter as tk
    except ImportError:
        print("请安装 Tk，或使用命令行 fudan-digest --help。", file=sys.stderr)
        return 1
    try:
        root = tk.Tk()
    except tk.TclError:
        print("当前没有可用的桌面，请使用 fudan-digest --help。", file=sys.stderr)
        return 1
    Studio(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
