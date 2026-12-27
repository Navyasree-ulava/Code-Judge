last_seen = {}
start = best = 0
for index, letter in enumerate(input()):
    if last_seen.get(letter, -1) >= start:
        start = last_seen[letter] + 1
    last_seen[letter] = index
    best = max(best, index - start + 1)
print(best)
