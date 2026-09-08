import cv2
import json
import numpy as np
import os

def test_otsu_variants(img_path, bubbles_flat):
    img = cv2.imread(img_path)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # Calculate global Otsu threshold
    global_thresh_val, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    print(f"Global Otsu Threshold Value: {global_thresh_val}")
    
    for i in range(10):  # Test first 10 bubbles (should be empty except maybe one)
        x, y, w, h = bubbles_flat[i]
        margin_x = int(w * 0.20)
        margin_y = int(h * 0.20)
        roi = gray[y+margin_y : y+h-margin_y, x+margin_x : x+w-margin_x]
        
        # Per-bubble Otsu
        _, thresh_per = cv2.threshold(roi, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        fill_per = cv2.countNonZero(thresh_per) / (roi.shape[0] * roi.shape[1])
        
        # Global Otsu
        _, thresh_global = cv2.threshold(roi, global_thresh_val, 255, cv2.THRESH_BINARY_INV)
        fill_global = cv2.countNonZero(thresh_global) / (roi.shape[0] * roi.shape[1])
        
        print(f"Bubble {i}: Per-bubble Fill={fill_per:.3f}, Global Fill={fill_global:.3f}")

if __name__ == "__main__":
    with open("temp_bubbles.json", "r") as f:
        bubbles_flat = json.load(f)
    test_otsu_variants("debug_out.png", bubbles_flat)
