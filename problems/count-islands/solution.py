rows, columns = map(int, input().split())
land = set()
for row in range(rows):
    for column, square in enumerate(input()):
        if square == "#":
            land.add((row, column))

islands = 0
while land:
    islands += 1
    to_visit = [land.pop()]
    while to_visit:
        row, column = to_visit.pop()
        for near in ((row + 1, column), (row - 1, column), (row, column + 1), (row, column - 1)):
            if near in land:
                land.remove(near)
                to_visit.append(near)
print(islands)
