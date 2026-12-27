ways, next_ways = 1, 1
for _ in range(int(input())):
    ways, next_ways = next_ways, ways + next_ways
print(ways)
