first, second = input(), input()

# row[j] is the answer for the letters of `first` so far and second[:j]
row = list(range(len(second) + 1))
for i, a in enumerate(first, start=1):
    diagonal, row[0] = row[0], i
    for j, b in enumerate(second, start=1):
        cost = diagonal if a == b else 1 + min(diagonal, row[j], row[j - 1])
        diagonal, row[j] = row[j], cost
print(row[-1])
