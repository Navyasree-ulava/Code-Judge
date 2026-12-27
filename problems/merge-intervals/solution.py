import sys

numbers = list(map(int, sys.stdin.read().split()))[1:]
merged = []
for start, end in sorted(zip(numbers[::2], numbers[1::2])):
    if merged and start <= merged[-1][1]:
        merged[-1][1] = max(merged[-1][1], end)
    else:
        merged.append([start, end])
for start, end in merged:
    print(start, end)
