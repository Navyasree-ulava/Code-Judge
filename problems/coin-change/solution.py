_, amount = map(int, input().split())
coins = list(map(int, input().split()))

fewest = [0] + [amount + 1] * amount  # amount + 1 means "not possible"
for coin in coins:
    for total in range(coin, amount + 1):
        fewest[total] = min(fewest[total], fewest[total - coin] + 1)
print(fewest[amount] if fewest[amount] <= amount else -1)
