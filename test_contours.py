import fitz
import cv2
import numpy as np
import json

pdf_path = "Master.pdf"
doc = fitz.open(pdf_path)
page = doc.load_page(0)
pix = page.get_pixmap(dpi=300)
img_data = np.frombuffer(pix.samples, dtype=np.uint8)
img = img_data.reshape(pix.h, pix.w, pix.n)
if pix.n == 4:
    img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)

gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)

adaptive = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 15, 5)
contours_ad, _ = cv2.findContours(adaptive, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

candidates_ad = []
for cnt in contours_ad:
    area = cv2.contourArea(cnt)
    if 200 < area < 5000:
        x, y, w, h = cv2.boundingRect(cnt)
        aspect = float(w) / h
        if 0.6 <= aspect <= 1.4:
            candidates_ad.append((x, y, w, h))

print(f"Detected {len(candidates_ad)} bubbles using ADAPTIVE_THRESH.")

# Let's filter duplicates
def remove_duplicates(bubbles):
    unique = []
    centers = []
    for (x,y,w,h) in bubbles:
        cx, cy = x + w//2, y + h//2
        is_dup = False
        for ocx, ocy in centers:
            if np.sqrt((cx-ocx)**2 + (cy-ocy)**2) < 5:
                is_dup = True
import fitz
import cv2
import numpy as np
import json

pdf_path = "Master.pdf"
doc = fitz.open(pdf_path)
page = doc.load_page(0)
pix = page.get_pixmap(dpi=300)
img_data = np.frombuffer(pix.samples, dtype=np.uint8)
img = img_data.reshape(pix.h, pix.w, pix.n)
if pix.n == 4:
    img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)

gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)

adaptive = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 15, 5)
contours_ad, _ = cv2.findContours(adaptive, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

candidates_ad = []
for cnt in contours_ad:
    area = cv2.contourArea(cnt)
    if 200 < area < 5000:
        x, y, w, h = cv2.boundingRect(cnt)
        aspect = float(w) / h
        if 0.6 <= aspect <= 1.4:
            candidates_ad.append((x, y, w, h))

print(f"Detected {len(candidates_ad)} bubbles using ADAPTIVE_THRESH.")

# Let's filter duplicates
def remove_duplicates(bubbles):
    unique = []
    centers = []
    for (x,y,w,h) in bubbles:
        cx, cy = x + w//2, y + h//2
        is_dup = False
        for ocx, ocy in centers:
            if np.sqrt((cx-ocx)**2 + (cy-ocy)**2) < 5:
                is_dup = True
                break
        if not is_dup:
            unique.append((x,y,w,h))
            centers.append((cx, cy))
    return unique

unique = remove_duplicates(candidates_ad)
print(f"Unique bubbles: {len(unique)}")

debug_img = img.copy()
for (x, y, w, h) in unique:
    cv2.rectangle(debug_img, (x, y), (x+w, y+h), (0, 255, 0), 2)
cv2.imwrite('debug.png', debug_img)