n = int(input())

def place(row, columns, left_diagonals, right_diagonals):
    if row == n:
        return 1
    return sum(
        place(row + 1, columns | {c}, left_diagonals | {row + c}, right_diagonals | {row - c})
        for c in range(n)
        if c not in columns and row + c not in left_diagonals and row - c not in right_diagonals
    )

print(place(0, frozenset(), frozenset(), frozenset()))
