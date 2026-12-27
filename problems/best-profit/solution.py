input()
lowest, best = float("inf"), 0
for price in map(int, input().split()):
    lowest = min(lowest, price)
    best = max(best, price - lowest)
print(best)
