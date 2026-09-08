import os
import json
import cv2
import numpy as np
import fitz
from grade import process_scan_file
from analyze_master import pdf_to_image

# 1. Load layout
with open("master_layout.json", "r") as f:
    bubbles_flat = json.load(f)
with open("layout_config.json", "r") as f:
    layout_config = json.load(f)

# 2. Convert Master
master_pdf = r"C:\Users\PC110\Downloads\模範解答作成 - Google Sheets.pdf"
student_pdf = r"C:\Users\PC110\Downloads\SKM_C751i26070709350.pdf"

master_img = pdf_to_image(master_pdf)

print("Extracting model answers from master PDF...")
res, err = process_scan_file(
    master_pdf,
    master_img,
    bubbles_flat,
    layout_config,
    {},
    threshold_mode="fixed",
    fixed_threshold=0.40
)

model_answer_map = {}
if res:
    extracted_answers = res[0].get('Detected_Data', {}).get('answers', {})
    extracted_answers = {k: v for k, v in extracted_answers.items() if v}
    model_answer_map["Default"] = extracted_answers
    print(f"Model answers extracted for {len(extracted_answers)} questions.")

# 3. Extract FIRST PAGE of student PDF to an image file to speed up processing
print("Extracting page 1 of student PDF...")
doc = fitz.open(student_pdf)
page = doc.load_page(0)
pix = page.get_pixmap(dpi=300)
img_data = np.frombuffer(pix.samples, dtype=np.uint8)
img = img_data.reshape(pix.h, pix.w, pix.n)
if pix.n == 4:
    img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
elif pix.n == 1:
    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
img_bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

temp_student_img = "temp_student_page1.png"
cv2.imwrite(temp_student_img, img_bgr)

# 4. Grade the first page
print("Grading student PDF (Page 1)...")
res2, err2 = process_scan_file(
    temp_student_img,
    master_img,
    bubbles_flat,
    layout_config,
    model_answer_map,
    threshold_mode="adaptive"
)

if err2:
    print("Errors in student grading:", err2)

if res2:
    answers = res2[0].get('Detected_Data', {}).get('answers', {})
    print("==== 検出された回答結果 (マークがあるもののみ) ====")
    for i in range(1, 81):
        q = str(i)
        if q in answers and len(answers[q]) > 0:
            ans_str = ",".join(answers[q])
            print(f"Q{q}: [{ans_str}]")
            
            if len(answers[q]) > 1:
                print(f"  --> 複数マークを検知しました！")
    print("==================================================")
    
if os.path.exists(temp_student_img):
    os.remove(temp_student_img)
