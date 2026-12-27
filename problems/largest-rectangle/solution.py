input()
heights = list(map(int, input().split())) + [0]  # the 0 closes every open bar

best = 0
open_bars = []  # (start, height), always getting taller
for index, height in enumerate(heights):
    start = index
    while open_bars and open_bars[-1][1] >= height:
        start, taller = open_bars.pop()
        best = max(best, taller * (index - start))
    open_bars.append((start, height))
print(best)
