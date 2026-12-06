"""
Find the odd backtick in ai_routing.js
"""

with open('Frontend/js/ai_routing.js', 'r', encoding='utf-8') as f:
    content = f.read()
    lines = content.split('\n')

print(f"Total lines: {len(lines)}")
print(f"Total backticks: {content.count(chr(96))}")
print(f"Parity: {'EVEN (good)' if content.count(chr(96)) % 2 == 0 else 'ODD (one missing)'}")
print()

print("=== Lines containing backticks (with running parity) ===")
running = 0
for i, line in enumerate(lines, 1):
    count = line.count('`')
    if count > 0:
        running += count
        state = 'ODD ⚠' if running % 2 == 1 else 'even'
        print(f"Line {i:4} | +{count} | total={running:3} | {state} | {line.strip()[:70]}")