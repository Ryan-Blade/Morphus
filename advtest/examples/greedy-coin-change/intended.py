import sys


def main():
    data = list(map(int, sys.stdin.buffer.read().split()))
    if not data:
        return
    n, amount = data[0], data[1]
    coins = data[2 : 2 + n]
    best = [amount + 1] * (amount + 1)
    best[0] = 0
    for value in range(1, amount + 1):
        for coin in coins:
            if coin <= value:
                best[value] = min(best[value], best[value - coin] + 1)
    print(best[amount] if best[amount] <= amount else -1)


if __name__ == "__main__":
    main()
