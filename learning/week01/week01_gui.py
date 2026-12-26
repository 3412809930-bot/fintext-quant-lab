"""FinText Quant Lab · 第 1 周练习窗口（Tkinter，零基础友好）。

用法：双击桌面「金融/打开第一周练习.bat」，或：
    .venv/Scripts/python.exe learning/week01/week01_gui.py
"""

import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

HERE = Path(__file__).resolve().parent
PRACTICE = HERE / "practice.py"
TEMPLATE = HERE / "practice_template.py"
SOLUTION = HERE / "solution.py"
CHECKER = HERE / "check_answers.py"

BG = "#f5f7fb"
CARD = "#ffffff"
BLUE = "#2563eb"
GREEN = "#15803d"
RED = "#b91c1c"
GREY = "#64748b"

TUTORIAL = """第 1 周 · 目标：完成 3 个函数

【操作步骤】
1. 右边白框里就是你的代码，找到写着 TODO 的地方。
2. 把 pass 删掉，写上你的代码（缩进用 4 个空格；按 Tab 会自动补 4 个空格）。
3. 点下面的蓝色按钮「运行并检查」（或按 F5）。
4. 下方会显示每个任务过没过。三个都通过后，回到对话跟我说：
   「我完成了三个函数」。

━━━━━━━━━━━━━━━━━━━━━━
会用到的 4 个 Python 积木
━━━━━━━━━━━━━━━━━━━━━━

① 函数
def 名字(参数):
    ...
    return 结果

例：
def add(a, b):
    return a + b

② for 循环
for i in range(1, 10):
    print(i)
→ 依次取 1 到 9（range 不含最后一个数）。

③ if 判断
if n % 2 == 0:
    print("偶数")
→ % 是「取余数」：8 % 2 等于 0；7 % 2 等于 1。
→ == 是判断相等，= 是赋值，不要写混。

④ print 和 return
print(结果)   # 打印到屏幕
return 结果   # 把结果交回给函数外面

━━━━━━━━━━━━━━━━━━━━━━
任务 1：九九乘法表
━━━━━━━━━━━━━━━━━━━━━━
在 multiplication_table() 里：
• 外层：for i in range(1, 10):
• 内层：for j in range(1, i + 1):
• 打印：print(f"{j}×{i}={i*j}", end=" ")
  （end=" " 表示打完不换行，加一个空格）
• 内层循环结束后：print()   # 打一个空行
• 不需要 return。

━━━━━━━━━━━━━━━━━━━━━━
任务 2：1 到 100 的偶数和
━━━━━━━━━━━━━━━━━━━━━━
在 even_sum_1_to_100() 里：
• 先写 total = 0
• 用 for n in range(1, 101): 循环
• 如果 n % 2 == 0：total = total + n
• 循环结束后：return total
• 正确结果是 2550。

━━━━━━━━━━━━━━━━━━━━━━
任务 3：判断素数
━━━━━━━━━━━━━━━━━━━━━━
在 is_prime(n) 里：
• 小于 2 的数不是素数：if n < 2: return False
• 从 2 试到 √n：
  for d in range(2, int(n ** 0.5) + 1):
      如果 n % d == 0：return False
• 循环结束后：return True
• 检查：is_prime(7) → True；is_prime(8) → False。

━━━━━━━━━━━━━━━━━━━━━━
卡住了怎么办
━━━━━━━━━━━━━━━━━━━━━━
• 先读报错：它通常会告诉你是第几行。
• 点下面的「查看参考答案」可以对照（先自己写一遍再看）。
• 每改一次，点「运行并检查」；全部通过再关窗口。
"""


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("FinText Quant Lab · 第 1 周练习")
        self.root.geometry("1220x800")
        self.root.minsize(1000, 680)
        self.root.configure(bg=BG)
        self._queue = queue.Queue()
        self._build_ui()
        self._load_practice()

        self.root.bind("<F5>", lambda e: self.run_check())
        self.root.bind("<Control-s>", lambda e: self.save_editor())

        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(800, lambda: self.root.attributes("-topmost", False))

    # ---------- UI ----------
    def _build_ui(self):
        header = tk.Frame(self.root, bg="#1e3a8a", height=56)
        header.pack(fill=tk.X)
        tk.Label(
            header, text="FinText Quant Lab · 第 1 周练习",
            bg="#1e3a8a", fg="white", font=("Microsoft YaHei UI", 16, "bold"),
        ).pack(side=tk.LEFT, padx=18, pady=10)
        tk.Label(
            header, text="改代码 → 运行并检查 → 三个都通过",
            bg="#1e3a8a", fg="#bfdbfe", font=("Microsoft YaHei UI", 10),
        ).pack(side=tk.RIGHT, padx=18)

        main = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, sashwidth=6, bg="#dbe2ee")
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 6))

        # ---- 左侧教程 ----
        left = tk.Frame(main, bg=CARD)
        main.add(left, width=430, minsize=330)
        tk.Label(
            left, text="教程（先看这里）", bg=CARD, fg="#1e3a8a",
            font=("Microsoft YaHei UI", 12, "bold"), anchor="w",
        ).pack(fill=tk.X, padx=12, pady=(10, 4))
        tut_frame = tk.Frame(left, bg=CARD)
        tut_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        tut_scroll = tk.Scrollbar(tut_frame)
        tut_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.tutorial = tk.Text(
            tut_frame, wrap=tk.WORD, font=("Microsoft YaHei UI", 10),
            bg="#f8fafc", fg="#0f172a", relief=tk.FLAT, padx=10, pady=8,
            yscrollcommand=tut_scroll.set,
        )
        self.tutorial.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tut_scroll.config(command=self.tutorial.yview)
        self.tutorial.insert("1.0", TUTORIAL)
        self.tutorial.configure(state=tk.DISABLED)

        # ---- 右侧 ----
        right = tk.Frame(main, bg=CARD)
        main.add(right, minsize=560)

        tk.Label(
            right, text="代码编辑区（修改后点「运行并检查」）", bg=CARD, fg="#1e3a8a",
            font=("Microsoft YaHei UI", 12, "bold"), anchor="w",
        ).pack(fill=tk.X, padx=12, pady=(10, 4))

        editor_frame = tk.Frame(right, bg=CARD)
        editor_frame.pack(fill=tk.BOTH, expand=True, padx=12)
        ed_scroll = tk.Scrollbar(editor_frame)
        ed_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.editor = tk.Text(
            editor_frame, wrap=tk.WORD, undo=True,
            font=("Consolas", 12), bg="#ffffff", fg="#0f172a",
            insertbackground="#1e3a8a", relief=tk.SOLID, bd=1,
            padx=8, pady=6, yscrollcommand=ed_scroll.set,
        )
        self.editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ed_scroll.config(command=self.editor.yview)
        self.editor.bind("<Tab>", self._tab)

        # 状态行
        status_row = tk.Frame(right, bg=CARD)
        status_row.pack(fill=tk.X, padx=12, pady=(6, 0))
        self.task_labels = {}
        for i, key in enumerate(["task1", "task2", "task3"]):
            lbl = tk.Label(
                status_row, text=f"任务{i+1}：待检查", bg="#e2e8f0", fg="#334155",
                font=("Microsoft YaHei UI", 10, "bold"), padx=10, pady=4,
            )
            lbl.pack(side=tk.LEFT, padx=(0 if i == 0 else 8, 0))
            self.task_labels[key] = lbl
        self.summary_label = tk.Label(
            status_row, text="", bg=CARD, fg=GREY, font=("Microsoft YaHei UI", 10),
        )
        self.summary_label.pack(side=tk.RIGHT)

        # 按钮行
        btn_row = tk.Frame(right, bg=CARD)
        btn_row.pack(fill=tk.X, padx=12, pady=(8, 6))
        self.run_btn = tk.Button(
            btn_row, text="▶  运行并检查（F5）", command=self.run_check,
            bg=BLUE, fg="white", activebackground="#1d4ed8", activeforeground="white",
            font=("Microsoft YaHei UI", 12, "bold"), relief=tk.FLAT, padx=16, pady=7,
            cursor="hand2",
        )
        self.run_btn.pack(side=tk.LEFT)
        tk.Button(
            btn_row, text="恢复初始代码", command=self.reset_editor,
            bg="#e2e8f0", fg="#0f172a", font=("Microsoft YaHei UI", 10),
            relief=tk.FLAT, padx=10, pady=6, cursor="hand2",
        ).pack(side=tk.LEFT, padx=8)
        tk.Button(
            btn_row, text="查看参考答案", command=self.show_solution,
            bg="#e2e8f0", fg="#0f172a", font=("Microsoft YaHei UI", 10),
            relief=tk.FLAT, padx=10, pady=6, cursor="hand2",
        ).pack(side=tk.LEFT)

        # 输出区
        out_label = tk.Label(right, text="运行结果", bg=CARD, fg="#1e3a8a",
                             font=("Microsoft YaHei UI", 10, "bold"), anchor="w")
        out_label.pack(fill=tk.X, padx=12)
        out_frame = tk.Frame(right, bg=CARD)
        out_frame.pack(fill=tk.BOTH, expand=False, padx=12, pady=(2, 10))
        out_scroll = tk.Scrollbar(out_frame)
        out_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.output = tk.Text(
            out_frame, height=10, wrap=tk.WORD, font=("Microsoft YaHei UI", 10),
            bg="#f8fafc", fg="#0f172a", relief=tk.SOLID, bd=1,
            padx=8, pady=6, yscrollcommand=out_scroll.set, state=tk.DISABLED,
        )
        self.output.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        out_scroll.config(command=self.output.yview)

    # ---------- helpers ----------
    def _tab(self, event):
        self.editor.insert(tk.INSERT, "    ")
        return "break"

    def _load_practice(self):
        src = PRACTICE if PRACTICE.exists() else TEMPLATE
        text = src.read_text(encoding="utf-8") if src.exists() else ""
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", text)

    def _editor_text(self):
        return self.editor.get("1.0", "end-1c")

    def save_editor(self):
        PRACTICE.write_text(self._editor_text().rstrip() + "\n", encoding="utf-8")
        self._set_summary("已保存到 practice.py", GREY)

    def _set_summary(self, text, colour=GREY):
        self.summary_label.config(text=text, fg=colour)

    def _write_output(self, text):
        self.output.config(state=tk.NORMAL)
        self.output.delete("1.0", tk.END)
        self.output.insert("1.0", text)
        self.output.see("1.0")
        self.output.config(state=tk.DISABLED)

    def reset_editor(self):
        if not messagebox.askyesno("恢复初始代码", "确定要用初始模板覆盖你现在的代码吗？"):
            return
        text = TEMPLATE.read_text(encoding="utf-8") if TEMPLATE.exists() else ""
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", text)
        self.save_editor()
        for i, key in enumerate(["task1", "task2", "task3"]):
            self.task_labels[key].config(text=f"任务{i+1}：待检查", bg="#e2e8f0", fg="#334155")
        self._write_output("已恢复初始代码。")

    def show_solution(self):
        win = tk.Toplevel(self.root)
        win.title("参考答案 · 先自己写再看")
        win.geometry("760x620")
        win.configure(bg=CARD)
        tk.Label(win, text="先自己试一遍，实在卡住再对照；看懂后自己重新写一遍。",
                 bg=CARD, fg="#b45309", font=("Microsoft YaHei UI", 10)).pack(padx=10, pady=8)
        frame = tk.Frame(win, bg=CARD)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        sc = tk.Scrollbar(frame)
        sc.pack(side=tk.RIGHT, fill=tk.Y)
        txt = tk.Text(frame, wrap=tk.NONE, font=("Consolas", 11), bg="#f8fafc",
                      yscrollcommand=sc.set)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sc.config(command=txt.yview)
        txt.insert("1.0", SOLUTION.read_text(encoding="utf-8") if SOLUTION.exists() else "找不到 solution.py")
        txt.configure(state=tk.DISABLED)

    # ---------- run & check ----------
    def _set_busy(self, busy: bool):
        self.run_btn.config(state=tk.DISABLED if busy else tk.NORMAL,
                            text="正在运行…" if busy else "▶  运行并检查（F5）")
        if busy:
            self._set_summary("正在运行…", BLUE)

    def run_check(self):
        self.save_editor()
        self._set_busy(True)
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        threading.Thread(target=self._worker, daemon=True).start()
        self.root.after(100, self._poll_queue)

    def _worker(self):
        """后台线程：只跑子进程、往 queue 放结果，绝不碰 Tk。"""
        try:
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            cmd = [sys.executable, str(CHECKER), "--file", str(PRACTICE)]
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=15, cwd=str(HERE.parent.parent),
                env=env, creationflags=flags,
            )
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            payload = None
            for line in stdout.splitlines():
                if line.startswith("__JSON__"):
                    try:
                        payload = json.loads(line[len("__JSON__"):])
                    except Exception:
                        payload = None
            if payload is None:
                out = "检查器没有返回结果。\n\n--- stdout ---\n" + stdout[-2000:] + "\n\n--- stderr ---\n" + stderr[-2000:]
                self._queue.put(("error", out))
            else:
                self._queue.put(("result", payload, stdout, stderr))
        except subprocess.TimeoutExpired:
            self._queue.put(("timeout", None))
        except Exception as exc:  # noqa: BLE001
            self._queue.put(("error", f"运行检查器时出错：{exc!r}"))

    def _poll_queue(self):
        """主线程轮询结果队列（Tk 只在主线程调用）。"""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            if str(self.run_btn.cget("state")) == "disabled":
                self.root.after(100, self._poll_queue)
            return
        kind = item[0]
        if kind == "result":
            self._on_result(item[1], item[2], item[3])
        elif kind == "timeout":
            self._on_timeout()
        else:
            self._on_error(item[1])

    def _on_timeout(self):
        self._set_busy(False)
        self._write_output("运行超时（15 秒）——很可能是死循环。检查 for / while 的循环条件，或者把程序发给我看。")
        self._set_summary("超时", RED)

    def _on_error(self, text):
        self._set_busy(False)
        self._write_output(text)
        self._set_summary("检查器出错", RED)

    def _on_result(self, payload, stdout, stderr):
        self._set_busy(False)
        results = payload.get("results", [])
        lines = []
        passed_count = 0
        for res in results:
            key = res.get("id")
            ok = bool(res.get("passed"))
            num = key[-1] if key else "?"
            if ok:
                passed_count += 1
                text = f"任务{num}：通过 ✓"
                bg, fg = "#dcfce7", GREEN
            else:
                text = f"任务{num}：未通过"
                bg, fg = "#fee2e2", RED
            if key in self.task_labels:
                self.task_labels[key].config(text=text, bg=bg, fg=fg)
            lines.append(("✔ " if ok else "✘ ") + f"{res.get('title', key)}")
            lines.append("  " + str(res.get("message", "")).replace("\n", "\n  "))
            if res.get("output"):
                lines.append("  --- 你的输出 ---")
                lines.append("  " + str(res["output"]).replace("\n", "\n  "))
                lines.append("  --- 输出结束 ---")
            lines.append("")

        all_passed = bool(payload.get("all_passed"))
        if all_passed:
            lines.append("全部通过！回到对话框告诉 Claude：「我完成了三个函数」。")
            self._set_summary(f"全部通过（{passed_count}/3）", GREEN)
        else:
            lines.append(f"还有 {3 - passed_count} 个任务未通过。根据上面的提示修改，再点「运行并检查」。")
            self._set_summary(f"已通过 {passed_count}/3", RED)
        if stderr.strip():
            lines.append("\n--- stderr ---\n" + stderr[-1500:])
        self._write_output("\n".join(lines))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
