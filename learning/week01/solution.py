"""Week 1 参考答案 — 做完 practice.py 再看。"""


def multiplication_table():
    for i in range(1, 10):          # i = 1..9
        row = []
        for j in range(1, i + 1):    # j = 1..i（只打印下三角）
            row.append(f"{j}×{i}={i * j}")
        print(" ".join(row))


def even_sum_1_to_100():
    total = 0
    for n in range(1, 101):
        if n % 2 == 0:               # 能被 2 整除
            total += n
    return total


def is_prime(n):
    if n < 2:                        # 0、1 不是素数
        return False
    for d in range(2, int(n ** 0.5) + 1):
        if n % d == 0:               # 找到因子 → 不是素数
            return False
    return True


if __name__ == "__main__":
    multiplication_table()
    print("1 到 100 的偶数和:", even_sum_1_to_100())  # 2550
    print("is_prime(7):", is_prime(7))                # True
    print("is_prime(8):", is_prime(8))                # False
    print("is_prime(1):", is_prime(1))                # False
