"""Week 1 练习 — 先自己写，再看 solution.py。"""


def multiplication_table():
    """打印 9×9 乘法表（每行 a×b=c 格式）。"""
    # TODO: 用两层 for 循环实现
    # 提示：外层 i 取 1..9；内层 j 取 1..i；print(f"{j}×{i}={i*j}", end=" ")；内层结束后 print()
    for i in range(1,10):
        row=[]
        for j in range(1,i+1):  
            row.append(f"{j}*{i}={i * j}")
        print(" ".join(row))


def even_sum_1_to_100():
    """返回 1 到 100 之间（含 100）所有偶数的和。"""
    # TODO: total=0；for n in range(1, 101)；if n % 2 == 0: total += n；return total
    total=0
    for n in range(1,101):
        if n % 2 == 0:
            total += n
    return total


def is_prime(n):
    """判断 n 是否为素数，返回 True 或 False。"""
    # TODO: n<2 → False；试 2..√n 的因子；都没找到 → True
    if n < 2:
        return False
    for d in range(2, int(n ** 0.5) + 1):
        if n % d == 0:
            return False
    return True


if __name__ == "__main__":
    multiplication_table()
    print("1 到 100 的偶数和:", even_sum_1_to_100())
    print("is_prime(7):", is_prime(7))
    print("is_prime(8):", is_prime(8))
