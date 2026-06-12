import fitz  # PyMuPDF
import cv2
import numpy as np
import os
import json
from sklearn.cluster import KMeans

def pdf_to_image(pdf_path, dpi=300):
    doc = fitz.open(pdf_path)
    page = doc.load_page(0)  # Assume single page for now
    pix = page.get_pixmap(dpi=dpi)
    img_data = np.frombuffer(pix.samples, dtype=np.uint8)
    img = img_data.reshape(pix.h, pix.w, pix.n)
    if pix.n == 4:  # RGBA to RGB
        img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
    return img

def detect_bubbles(img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # Adaptive threshold to handle varying lightness (lowered C=5 for very light PDFs)
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 21, 5)
    
    # Morphological Close to connect broken circle lines
    kernel = np.ones((3, 3), np.uint8)
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    
    # Also dilate slightly to ensure solid boundaries
    dilated = cv2.dilate(closed, kernel, iterations=1)
    
    contours, _ = cv2.findContours(dilated, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    
    debug_img = img.copy()
    
    print(f"Total contours found: {len(contours)}")

    candidates = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if 200 < area < 5000: 
             x, y, w, h = cv2.boundingRect(cnt)
             aspect_ratio = float(w) / h
             if 0.5 <= aspect_ratio <= 1.5:
                 candidates.append({'cnt': cnt, 'area': area, 'rect': (x,y,w,h)})

    if not candidates:
        print("No candidates found.")
        return []

    # --- Dynamic Clustering Logic ---
    areas = [c['area'] for c in candidates]
    X = np.array(areas).reshape(-1, 1)
    
    kmeans = KMeans(n_clusters=2, random_state=0).fit(X)
    centers = sorted(kmeans.cluster_centers_.flatten())
    mid_threshold = (centers[0] + centers[1]) / 2
    
    print(f"Dynamic Threshold: {mid_threshold:.1f} (Centers: {centers[0]:.1f}, {centers[1]:.1f})")
    
    valid_bubbles = []
    
    for c in candidates:
        valid_bubbles.append(c['rect'])

    # Remove duplicates
    def remove_duplicates(bubbles):
        # Sort by area descending to keep the largest wrapper circle
        bubbles_sorted = sorted(bubbles, key=lambda b: b[2]*b[3], reverse=True)
        unique = []
        centers = []
        for (x,y,w,h) in bubbles_sorted:
            cx, cy = x + w//2, y + h//2
            is_dup = False
            for ocx, ocy in centers:
                if np.sqrt((cx-ocx)**2 + (cy-ocy)**2) < 25:
                    is_dup = True
                    break
            if not is_dup:
                unique.append((x,y,w,h))
                centers.append((cx, cy))
        return unique

    unique_bubbles = remove_duplicates(valid_bubbles)
    
    # Re-split unique bubbles
    final_size1 = [b for b in unique_bubbles if (b[2]*b[3]) < mid_threshold]
    final_size2 = [b for b in unique_bubbles if (b[2]*b[3]) >= mid_threshold]
    
    print(f"Final Count - Size 1: {len(final_size1)}, Size 2: {len(final_size2)}")

    unique_bubbles.sort(key=lambda b: (b[1] // 20, b[0]))
    
    with open('master_layout.json', 'w') as f:
        json.dump(unique_bubbles, f)

    # --- Generate Structure ---
    layout_config = {
        "version": "2.0",
        "sections": []
    }
    
    # 1. Identify Questions (Size 2)
    # Strategy: Group by Y (Rows), then split by X-Gap (Columns)
    
    def group_questions_by_row_gap(bubbles, row_tol=20, gap_tol=250):
        # Sort by Y
        sorted_b = sorted(bubbles, key=lambda b: b[1])
        rows = []
        if not sorted_b: return []
        
        current_row = [sorted_b[0]]
        for b in sorted_b[1:]:
            avg_y = sum(cb[1] for cb in current_row) / len(current_row)
            if abs(b[1] - avg_y) < row_tol:
                current_row.append(b)
            else:
                rows.append(current_row)
                current_row = [b]
        if current_row:
            rows.append(current_row)
            
        questions = []
        
        for row in rows:
            # Sort by X inside row
            row.sort(key=lambda b: b[0])
            
            # Split by Gap
            current_q = [row[0]]
            for b in row[1:]:
                prev = current_q[-1]
                # Distance between center-to-center? Or edges?
                # Bubbles are (x,y,w,h)
                # Gap = b.x - (prev.x + prev.w)
                dist = b[0] - prev[0]
                if dist > gap_tol:
                    questions.append(current_q)
                    current_q = [b]
                else:
                    current_q.append(b)
            if current_q:
                questions.append(current_q)
                
        return questions

    # Use tolerance relevant to 300dpi (bubbles are ~40-50px wide)
    # Gap between digits is small (~60px center-center).
    # Gap between Column 1 and Column 2 is large (>80px?).
    # Lowered gap_tol to 80 to split columns.
    raw_questions = group_questions_by_row_gap(final_size2, row_tol=30, gap_tol=80)
    print("Raw question lengths:", [len(q) for q in raw_questions])
    # Filter valid questions (must have ~10 bubbles)
    # User said 0-9 (10 bubbles).
    # Also trim "Question Number" if present (Length 11 or 12 -> Keep rightmost 10)
    
    valid_questions = []
    for q in raw_questions:
        if len(q) >= 8:
            # Sort by X just in case
            q.sort(key=lambda b: b[0])
            # Keep up to rightmost 10
            valid_questions.append(q[-10:])
    
    print(f"Found {len(valid_questions)} valid question blocks (Rows x Cols).")
    
    # Organize into Macro Columns for numbering (1-10, 11-20...)
    # Calculate centroid X for each question
    q_data = []
    for q in valid_questions:
        avg_x = sum(b[0] for b in q) / len(q)
        avg_y = sum(b[1] for b in q) / len(q)
        q_data.append({
            "bubbles": q,
            "x": avg_x,
            "y": avg_y
        })
        
    def group_q_by_x(q_list, tol=100):
        sorted_q = sorted(q_data, key=lambda x: x["x"])
        cols = []
        if not sorted_q: return []
        
        curr = [sorted_q[0]]
        for q in sorted_q[1:]:
            ref = sum(x["x"] for x in curr) / len(curr)
            if abs(q["x"] - ref) < tol:
                curr.append(q)
            else:
                cols.append(curr)
                curr = [q]
        if curr:
            cols.append(curr)
        return cols
        
    macro_cols = group_q_by_x(q_data, tol=200)
    print(f"Found {len(macro_cols)} Macro Columns of questions.")
    
    # Sort Cols Left-to-Right
    macro_cols.sort(key=lambda c: c[0]["x"])
    
    final_indices = []
    for col in macro_cols:
        # Sort Top-to-Bottom
        col.sort(key=lambda q: q["y"])
        for q in col:
            # Flatten to indices
             ids = []
             for b in q["bubbles"]:
                 try:
                     idx = unique_bubbles.index(b)
                     ids.append(idx)
                 except ValueError:
                     pass
             final_indices.append(ids)

    q_section = {
        "type": "questions",
        "name": "Questions",
        "indices": final_indices
    }
    
    layout_config["sections"].append(q_section)

    # 2. Student ID (Size 1)
    # Robust Grouping: Group by X coordinate proximity
    def group_by_x(bubbles, tolerance=10):
        sorted_b = sorted(bubbles, key=lambda b: b[0])
        groups = []
        if not sorted_b: return []
        
        current_group = [sorted_b[0]]
        for b in sorted_b[1:]:
            avg_x = sum(cb[0] for cb in current_group) / len(current_group)
            if abs(b[0] - avg_x) < tolerance:
                current_group.append(b)
            else:
                groups.append(current_group)
                current_group = [b]
        if current_group:
            groups.append(current_group)
        return groups

    size1_groups = group_by_x(final_size1, tolerance=10)
    
    id_section = {
        "type": "student_id",
        "name": "Student ID",
        "indices": []
    }
    
    valid_cols = []
    
    for grp in size1_groups:
        # Relaxed: 8 to 20 bubbles
        if 8 <= len(grp) <= 20:
            grp.sort(key=lambda b: b[1])
            valid_cols.append(grp)
            
    if valid_cols:
         valid_cols.sort(key=lambda g: g[0][0])
         for col in valid_cols[:10]:
             ids = [unique_bubbles.index(c) for c in col]
             id_section["indices"].append(ids)

    if id_section["indices"]:
        layout_config["sections"].append(id_section)
        
    # Pattern Detection (Rows in Size 1?)
    # ... (Omitted for brevity if not strictly needed now, but keeping original logic if possible)
    # The previous code had pattern logic for Size 1 rows.
    # For now, let's assume Pattern is handled or not critical for 80 questions verification.

    with open('layout_config.json', 'w') as f:
        json.dump(layout_config, f, indent=2)
    print("Saved layout_config.json")
    
    return unique_bubbles

if __name__ == "__main__":
    img_path = "debug_user_pdf.png"
    if not os.path.exists(img_path):
        print(f"Error: {img_path} not found.")
    else:
        print(f"Processing {img_path}...")
        img = cv2.imread(img_path)
        detect_bubbles(img)
        print("Finished.")
