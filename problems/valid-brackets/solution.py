PAIRS = {")": "(", "]": "[", "}": "{"}

def valid(line):
    open_brackets = []
    for char in line:
        if char not in PAIRS:
            open_brackets.append(char)
        elif not open_brackets or open_brackets.pop() != PAIRS[char]:
            return False
    return not open_brackets

print("yes" if valid(input()) else "no")
