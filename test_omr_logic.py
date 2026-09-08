import json
import cv2
import numpy as np
import fitz

def pdf_to_image(path, page_num=0):
    doc = fitz.open(path)
    page = doc.load_page(page_num)
    pix = page.get_pixmap(dpi=300)
    img_data = np.frombuffer(pix.samples, dtype=np.uint8)
    img = img_data.reshape(pix.h, pix.w, pix.n)
    if pix.n == 4:
        img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
    elif pix.n == 1:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
    return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

# Paths
master_pdf = r"C:\Users\PC110\Downloads\模範解答作成 - Google Sheets.pdf"
student_pdf = r"C:\Users\PC110\Downloads\SKM_C751i26070709350.pdf"
layout_file = r"D:\workspace\marksheet\master_layout.json"

with open(layout_file, "r") as f:
    bubbles = json.load(f)

print("Loading images...")
master_img = pdf_to_image(master_pdf)
student_img = pdf_to_image(student_pdf)

# From grade.py: align_images
from align_image import align_images
print("Aligning...")
aligned_student = align_images(student_img, master_img)

gray_master = cv2.cvtColor(master_img, cv2.COLOR_BGR2GRAY)
gray_student = cv2.cvtColor(aligned_student, cv2.COLOR_BGR2GRAY)

def get_fill_ratio(roi_gray):
    # Otsu's binarization
    _, thresh = cv2.threshold(roi_gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # Count black pixels (which are 255 in THRESH_BINARY_INV)
    black_pixels = cv2.countNonZero(thresh)
    total_pixels = roi_gray.shape[0] * roi_gray.shape[1]
    if total_pixels == 0: return 0
    return black_pixels / total_pixels

print("Analyzing Question 1 (indices 10 to 19 roughly, wait, let's just pick bubbles 150 to 160)")
# Let's just calculate the fill ratio for a known question. 
# We'll just print the top 20 differences across all bubbles to see if the pencil marks stand out.

diffs = []
for i, (x, y, w, h) in enumerate(bubbles):
    # Use 20% margin instead of 35% to capture more pencil area
    mx = int(w * 0.20)
    my = int(h * 0.20)
    if mx * 2 >= w: mx = 0
    if my * 2 >= h: my = 0
    
    roi_s = gray_student[y+my : y+h-my, x+mx : x+w-mx]
    roi_m = gray_master[y+my : y+h-my, x+mx : x+w-mx]
    
    if roi_s.size == 0 or roi_m.size == 0: continue
    
    # Calculate fill ratio
    ratio_s = get_fill_ratio(roi_s)
    ratio_m = get_fill_ratio(roi_m)
    
    diff = ratio_s - ratio_m
    diffs.append((i, ratio_m, ratio_s, diff))

# Sort by diff descending (most pencil added)
diffs.sort(key=lambda x: x[3], reverse=True)
print("Top 20 marked bubbles (by difference in fill ratio):")
for i in range(20):
    idx, rm, rs, d = diffs[i]
    print(f"Bubble {idx:4d} | Master Fill: {rm:.3f} | Student Fill: {rs:.3f} | Diff: {d:.3f}")

print("\nBottom 10 marked bubbles (by diff):")
for i in range(1, 11):
    idx, rm, rs, d = diffs[-i]
    print(f"Bubble {idx:4d} | Master Fill: {rm:.3f} | Student Fill: {rs:.3f} | Diff: {d:.3f}")

