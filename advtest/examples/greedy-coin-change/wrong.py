import sys


def main():
    data = list(map(int, sys.stdin.buffer.read().split()))
    if not data:
        return
    n, amount = data[0], data[1]
    coins = sorted(data[2 : 2 + n], reverse=True)
    count = 0
    for coin in coins:
        take, amount = divmod(amount, coin)
        count += take
    print(count if amount == 0 else -1)


if __name__ == "__main__":
    main()
