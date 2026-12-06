"""
Diagnostic script for ai_routing.js structure.
Run: python diagnose.py
"""

with open('Frontend/js/ai_routing.js', 'r', encoding='utf-8') as f:
    content = f.read()
    lines = content.split('\n')

print("=== STRUCTURE CHECK ===")
print(f"Total lines: {len(lines)}")
print(f"renderAllocationSection defined: {content.count('function renderAllocationSection')}")
print(f"renderAllocationSection called: {content.count('renderAllocationSection(allocationData)')}")
print(f"renderImpactResults 3-params: {content.count('function renderImpactResults(data, resourceData, allocationData)')}")
print(f"renderImpactResults 2-params: {content.count('function renderImpactResults(data, resourceData)')}")
print()
print(f"Total backticks: {content.count(chr(96))}")
print(f"Even (should be True): {content.count(chr(96)) % 2 == 0}")
print()

print("=== LINES 525-540 ===")
for i in range(525, 540):
    if i < len(lines):
        marker = "  <-- LINE 531" if (i + 1) == 531 else ""
        print(f"{i + 1:4}: {lines[i]}{marker}")