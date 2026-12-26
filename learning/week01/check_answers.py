"""Week 1 自动检查器。

用法：python check_answers.py --file practice.py
输出：可读文字 + 最后一行 `__JSON__{...}` 供 GUI 解析。
"""

import argparse
import contextlib
import importlib.util
import io
import json
import re
import sys
import traceback
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location("week01_practice", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_mul(mod):
    if not hasattr(mod, "multiplication_table"):
        return False, "找不到 multiplication_table 函数", ""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            mod.multiplication_table()
    except Exception:
        return False, "运行时报错：\n" + traceback.format_exc(limit=3), ""
    out = buf.getvalue()
    pairs = set()
    pattern = re.compile(r"(\d+)\s*[×xX*]\s*(\d+)\s*=\s*(\d+)")
    for a, b, c in pattern.findall(out):
        a, b, c = int(a), int(b), int(c)
        if a * b == c and 1 <= a <= 9 and 1 <= b <= 9:
            pairs.add((min(a, b), max(a, b)))
    expected = {(i, j) for i in range(1, 10) for j in range(i, 10)}
    missing = expected - pairs
    snippet = out[:1200]
    if not out.strip():
        return False, "没有打印任何内容。请用 print(f\"{j}×{i}={i*j}\") 打印乘法表。", snippet
    if not missing:
        return True, "9×9 乘法表通过（已检测到全部 45 个不同的乘法式子）。", snippet
    return (
        False,
        f"还差 {len(missing)} 个乘法式子（已检测 {len(pairs)}/45）。"
        "请用 `a×b=c` 的格式打印，例如 print(f\"{j}×{i}={i*j}\")。",
        snippet,
    )


def check_even(mod):
    if not hasattr(mod, "even_sum_1_to_100"):
        return False, "找不到 even_sum_1_to_100 函数"
    try:
        value = mod.even_sum_1_to_100()
    except Exception:
        return False, "运行时报错：\n" + traceback.format_exc(limit=3)
    if value == 2550:
        return True, "返回 2550，正确。"
    return False, f"返回的是 {value!r}，应该是 2550。检查循环范围是否包含 100、是否只加偶数。"


def check_prime(mod):
    if not hasattr(mod, "is_prime"):
        return False, "找不到 is_prime 函数"
    cases = [
        (0, False), (1, False), (2, True), (3, True), (4, False),
        (5, True), (7, True), (8, False), (9, False),
        (13, True), (25, False), (97, True), (100, False),
    ]
    wrong = []
    for n, expected in cases:
        try:
            got = mod.is_prime(n)
        except Exception:
            return False, f"is_prime({n}) 运行时报错：\n" + traceback.format_exc(limit=3)
        if got != expected:
            wrong.append(f"is_prime({n}) 返回 {got!r}，应为 {expected}")
    if wrong:
        return False, "；".join(wrong[:5])
    return True, f"{len(cases)} 个测试用例全部正确。"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=str(Path(__file__).with_name("practice.py")))
    args = parser.parse_args()
    path = Path(args.file)

    results = []
    load_error = None
    try:
        mod = load_module(path)
    except Exception:
        load_error = traceback.format_exc(limit=4)
        mod = None

    if load_error:
        for key, title in [("task1", "任务1 九九乘法表"), ("task2", "任务2 偶数和"), ("task3", "任务3 素数")]:
            results.append({
                "id": key, "title": title, "passed": False,
                "message": "代码有语法/导入错误，先把这段报错改掉：\n" + load_error,
                "output": "",
            })
    else:
        ok1, msg1, out1 = check_mul(mod)
        results.append({"id": "task1", "title": "任务1 九九乘法表", "passed": ok1, "message": msg1, "output": out1})
        ok2, msg2 = check_even(mod)
        results.append({"id": "task2", "title": "任务2 偶数和", "passed": ok2, "message": msg2, "output": ""})
        ok3, msg3 = check_prime(mod)
        results.append({"id": "task3", "title": "任务3 素数", "passed": ok3, "message": msg3, "output": ""})

    all_passed = all(r["passed"] for r in results)

    print("=" * 50)
    for r in results:
        print(f"[{'通过' if r['passed'] else '未通过'}] {r['title']}: {r['message']}")
        if r.get("output"):
            print("--- 你的输出 ---")
            print(r["output"])
            print("--- 输出结束 ---")
    print("=" * 50)
    print("全部通过！" if all_passed else "还有任务没过，继续加油。")
    print("__JSON__" + json.dumps({"all_passed": all_passed, "results": results}, ensure_ascii=False))


if __name__ == "__main__":
    main()
