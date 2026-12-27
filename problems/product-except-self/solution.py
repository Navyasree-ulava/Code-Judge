n = int(input())
numbers = list(map(int, input().split()))

answer = [1] * n
before = 1
for i in range(n):
    answer[i] = before
    before *= numbers[i]
after = 1
for i in reversed(range(n)):
    answer[i] *= after
    after *= numbers[i]
print(*answer)
