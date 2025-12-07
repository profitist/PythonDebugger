def foo(n):
    total = 0
    for i in range(n):
        total += bar(i)
    return total


def bar(x):
    y = x * 2
    if x % 3 == 0:
        y += 5
    return y


if __name__ == "__main__":
    n = 5
    result = foo(n)
    print("result:", result)
