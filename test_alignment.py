import json

with open('master_layout.json', 'r') as f:
    master_bubbles = json.load(f)

with open('temp_bubbles.json', 'r') as f:
    extracted_contours = json.load(f)

def center(b):
    return b[0] + b[2]/2, b[1] + b[3]/2

missed = []
for i, mb in enumerate(master_bubbles):
    mx, my, mw, mh = mb
    found = False
    for ec in extracted_contours:
        ex, ey, ew, eh = ec
        # Check if actual bubble center is inside the theoretical bounding box
        cx, cy = center(ec)
        if mx <= cx <= mx + mw and my <= cy <= my + mh:
            found = True
            break
    if not found:
        missed.append((i, mb))

print(f"Total theoretical bubbles: {len(master_bubbles)}")
print(f"Number of theoretical bubbles missing an extracted bubble: {len(missed)}")
if missed:
    print("Missed samples:", missed[:10])
