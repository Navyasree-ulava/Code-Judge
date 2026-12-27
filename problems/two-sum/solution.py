n, target = map(int, input().split())
position = {}
for index, number in enumerate(map(int, input().split()), start=1):
    if target - number in position:
        print(position[target - number], index)
        break
    position[number] = index
