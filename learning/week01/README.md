# Week 1 — 环境 + 基础语法

> 最省事的做法：双击桌面 `金融/打开第一周练习.bat`，在窗口里写代码、点「运行并检查」。

## 任务

在 `practice.py` 里完成三个函数（每个函数都有 `TODO`）：

1. `multiplication_table()`：用两层循环打印 9×9 乘法表。
   - 格式：每行像 `1×2=2` 这样（乘号 `×` 或 `*` 都可以）。
2. `even_sum_1_to_100()`：用循环求 1 到 100 的所有偶数和，返回结果。
3. `is_prime(n)`：判断 `n` 是否为素数，返回 `True` / `False`。

## 运行

```bash
cd "fintext-quant-lab"
.venv/Scripts/python.exe learning/week01/practice.py
```

改好一个函数就运行一次；三个都好了，再打开 `solution.py` 对照。
也可以直接用检查器：

```bash
.venv/Scripts/python.exe learning/week01/check_answers.py --file learning/week01/practice.py
```

## 自检问题（做完后问自己）

- `for i in range(1, 10):` 为什么会打印 1 到 9？
- `%` 和 `//` 分别是什么运算？
- 为什么 `is_prime(1)` 应该是 `False`？`is_prime(2)` 呢？
- 函数里的 `return` 和 `print` 有什么区别？

## 做完后

三题全部通过后，回到对话说「我完成了三个函数」。
