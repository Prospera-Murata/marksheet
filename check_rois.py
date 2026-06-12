import cv2
import json
import numpy as np

img = cv2.imread('debug_user_pdf.png', 0)
layout = json.load(open('layout_config.json'))
bubbles = json.load(open('master_layout.json'))

q_section = [s for s in layout['sections'] if s['type'] == 'questions'][0]

to_check = {
    "Q10-9": (10, 9),
    "Q11-9": (11, 9),
    "Q30-9": (30, 9),
    "Q31-9": (31, 9),
    "Q40-0": (40, 0)
}

results = {}
for name, (q, opt) in to_check.items():
    idx = q_section['indices'][q-1][opt]
    x, y, w, h = bubbles[idx]
    
    margin_x = int(w * 0.1)
    margin_y = int(h * 0.1)
    if margin_x * 2 >= w: margin_x = 0
    if margin_y * 2 >= h: margin_y = 0
    roi = img[y+margin_y : y+h-margin_y, x+margin_x : x+w-margin_x]
    
    val = np.mean(roi)
    results[name] = val
    
    cv2.imwrite(f"{name}_roi.png", roi)
    
print(json.dumps(results, indent=2))
