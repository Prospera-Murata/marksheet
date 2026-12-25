import cv2 # OpenCV: 画像処理全般（二値化、領域抽出など）を行うC++由来の強力なライブラリ
import json # JSONデータのパース（Javaの Jackson や Gson に相当）
import numpy as np # 数値計算、多次元配列（行列）処理を行うライブラリ。Javaの多次元配列(int[][])の拡張版のようなイメージ
import os
import glob
import csv
import argparse
import fitz # PyMuPDF: PDFファイルを読み込み、画像データとして扱うためのライブラリ

# 画像位置合わせ（アライメント）用の別ファイルをインポート
from align_image import align_images

# =========================================================
# OMR (光学式マーク認識) コアエンジン
# =========================================================

def load_images_from_path(path):
    """
    指定されたパスがPDFか画像かを判定し、画像データ(OpenCVネイティブなBGR配列)を抽出します。
    yield（Python特有のジェネレータ・コルーチン）を使って、PDFの複数ページを1枚ずつ順番に返します。
    Javaでの Iterator<Image> を返すメソッドに近いイメージです。
    """
    if path.lower().endswith('.pdf'):
        try:
            doc = fitz.open(path) # PDFをオープン
            for i in range(len(doc)):
                page = doc.load_page(i) # 各ページをロード
                pix = page.get_pixmap(dpi=300) # 300DPIの高画質でピクセルマップを取得
                
                # buffer（1次元のバイト列）から、縦x横x色(3) の3次元配列に変換 (Javaの byte[][][] を組み立てる処理)
                img_data = np.frombuffer(pix.samples, dtype=np.uint8)
                img = img_data.reshape(pix.h, pix.w, pix.n)
                
                # 透明度(Alpha)がある場合は取り除く
                if pix.n == 4:
                    img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
                elif pix.n != 3:
                     # 白黒画像等の場合はカラー空間を強制的に色付き(RGB)に拡張
                     if pix.n == 1:
                         img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
                
                # OpenCVの仕様上、色の並び順がRGBではなくBGRなので変換する
                img_bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

                # ファイル名と画像データをセットにして返す（yieldすることでメモリを節約しながら1枚ずつ処理できる）
                yield (f"{os.path.basename(path)}_p{i+1}", img_bgr)
        except Exception as e:
            print(f"Error loading PDF {path}: {e}")
    else:
        # PDF以外（PNGやJPG）の場合はそのまま読み込む
        img = cv2.imread(path)
        if img is not None:
             yield (os.path.basename(path), img)

def detect_marks(img, bubbles, threshold=150):
    """
    【改修版】 ピクセルカウント方式 (Fill Ratio) によるマーク検出
    画像とすべての判定枠を受け取り、それぞれの枠内の「黒いピクセルの割合（0.0〜1.0）」を計算します。
    
    数値が大きい（1.0に近い）ほど、黒く塗りつぶされている（マークされている）と判断できます。
    """
    # グレースケールに変換
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # 画像全体に対して大津の二値化を行い、最適な基準となるしきい値（グローバルしきい値）を計算する
    # これにより、完全に白紙のマーク枠がノイズで誤検知されるのを防ぎます
    global_thresh_val, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    
    detected_vals = {}
    
    for i, (x, y, w, h) in enumerate(bubbles):
        # 枠の中心20%だけを切り取る（以前の35%より枠を広げ、鉛筆の塗りを広く捉える）
        margin_x = int(w * 0.20) 
        margin_y = int(h * 0.20)
        
        if margin_x * 2 >= w: margin_x = 0
        if margin_y * 2 >= h: margin_y = 0
        
        roi = gray[y+margin_y : y+h-margin_y, x+margin_x : x+w-margin_x]
        
        if roi.size == 0: 
            detected_vals[i] = 0.0 # エラー時は塗りつぶし0%とする
            continue
        
        # グローバルしきい値を使って二値化
        # THRESH_BINARY_INV により、黒い部分（マーク）が白(255)、白い部分（背景）が黒(0)になります
        _, thresh = cv2.threshold(roi, global_thresh_val, 255, cv2.THRESH_BINARY_INV)
        
        # 領域内のマークされたピクセル数（白になっているピクセル数）をカウント
        black_pixels = cv2.countNonZero(thresh)
        total_pixels = roi.shape[0] * roi.shape[1]
        
        # 塗りつぶし面積の割合 (Fill Ratio) を計算 (0.0 = 全く塗られていない 〜 1.0 = 完全に真っ黒)
        fill_ratio = black_pixels / total_pixels if total_pixels > 0 else 0.0
        detected_vals[i] = fill_ratio
            
    return detected_vals

def decode_structure(detected_vals, layout_config, threshold_mode="fixed", fixed_threshold=0.40):
    """
    detect_marks で得られた「全枠の塗りつぶし率データ」を元に、
    「どの問題で何番が塗られたか」の意味のあるデータ(JSON構造)にデコードします。
    ※ 塗りつぶし率は数値が大きいほど「塗られている」ことを意味します。
    """
    result = {
        "student_id": "",
        "pattern": "",
        "answers": {}
    }
    
    for section in layout_config["sections"]:
        sType = section["type"]
        
        # ==================== 学籍番号ブロックの解析 ====================
        if sType == "student_id":
            sid = ""
            col3_map = {"0": "B", "1": "X"}
            for col_i, col_indices in enumerate(section["indices"]):
                candidates = []
                for row_val, idx in enumerate(col_indices):
                    if idx in detected_vals:
                         v = detected_vals[idx]
                         candidates.append((v, str(row_val)))
                
                if candidates:
                    # 塗りつぶし率が高い（大きい）順にソートする (reverse=True)
                    candidates.sort(key=lambda x: x[0], reverse=True)
                    
                    # 最も塗りつぶされているマークを取り出す
                    best_val, best_digit = candidates[0]
                    
                    # 合格基準（0.40 = 40%以上）を満たしていれば採用
                    if best_val >= fixed_threshold:
                        # 左から3桁目は 0->B, 1->X として扱う
                        if col_i == 2:
                            sid += col3_map.get(best_digit, "?")
                        else:
                            sid += best_digit
                    else:
                        sid += "?" # 薄すぎる場合は読み取り失敗として ? を入れる
                else:
                    sid += "?"
            result["student_id"] = sid
            
        # ==================== パターン（問題種別）ブロックの解析 ====================
        elif sType == "pattern":
            patterns = ["A", "B", "C", "D"]
            candidates = []
            
            pat_indices = section["indices"]
            if pat_indices and isinstance(pat_indices[0], list):
                 pat_indices = pat_indices[0]
                 
            for i, idx in enumerate(pat_indices):
                if idx in detected_vals:
                     val = detected_vals[idx]
                     candidates.append((val, patterns[i] if i < len(patterns) else "?"))
            
            if candidates:
                candidates.sort(key=lambda x: x[0], reverse=True)
                best_val, best_pat = candidates[0]
                
                # パターン枠は基準を少し甘く(0.30=30%以上)している
                if best_val >= 0.30: 
                    result["pattern"] = best_pat
                else:
                    result["pattern"] = "Default"
            else:
                result["pattern"] = "Default"
            
        # ==================== 回答ブロック（本丸）の解析 ====================
        elif sType == "questions":
            options = [str(i) for i in range(10)]
            final_thresh = fixed_threshold # 基準しきい値(デフォルト 0.40)をセット
            
            for q_num, opts in enumerate(section["indices"], 1):
                candidates = []
                for i, idx in enumerate(opts):
                    if idx in detected_vals:
                        val = detected_vals[idx]
                        candidates.append((val, options[i] if i < len(options) else "?"))
                
                q_key = str(q_num)
                if candidates:
                    # 塗りつぶし率が大きい順にソートする
                    candidates.sort(key=lambda x: x[0], reverse=True)
                    
                    valid_answers = []
                    # 一番塗りつぶされているマークの割合を基準にする
                    best_val, _ = candidates[0]
                    
                    # ループで全ての選択肢の塗りつぶし率をチェックする
                    for val, ans in candidates:
                        # まず、規定のしきい値(0.40 = 40%)以上塗られていることが絶対条件
                        # これにより、印字された濃い「8」や「9」(通常面積20%程度)は完全に無視されます！
                        if val >= final_thresh:
                            # Differential Check (相対チェック):
                            # 消しゴムの「消し残し汚れ」で不正解になるのを防ぐため、
                            # 2つ目以降のマークが「一番真っ黒なマークの塗りつぶし率」とほぼ同等（差が15%以内）の時だけ、
                            # 『複数塗られた（マルチマーク）』として正式な回答リストに追加する。
                            if (best_val - val) <= 0.15:
                                valid_answers.append(ans)
                    
                    result["answers"][q_key] = valid_answers
                else:
                    result["answers"][q_key] = []
                
    return result

def draw_feedback(img, decoded, layout_config, bubbles_flat, is_master=False, model_answer=None):
    """
    採点結果をユーザーに視覚的にフィードバックするために、テスト画像の上に直接「赤丸や緑丸」を描き込む関数です。
    OpenCVの機能を使って、画像というキャンバスに円や四角形を描画して返します。
    """
    annotated = img.copy() # 原本を汚さないようにクローンを作成
    
    for section in layout_config["sections"]:
        sType = section["type"]
        
        if sType == "student_id":
            sid = decoded.get("student_id", "")
            col3_rev = {"B": 0, "X": 1}
            if sid:
                for col_i, col_indices in enumerate(section["indices"]):
                    if col_i < len(sid) and sid[col_i] != '?':
                        try:
                            ch = sid[col_i]
                            row_val = col3_rev[ch] if (col_i == 2 and ch in col3_rev) else int(ch)
                            idx = col_indices[row_val]
                            x, y, w, h = bubbles_flat[idx]
                            center = (x + w//2, y + h//2)
                            radius = max(w, h) // 2
                            # cv2.circle(画像, 中心, 半径, (B, G, Rの色), 線の太さ)
                            cv2.circle(annotated, center, radius, (255, 165, 0), 2) # Orange for ID
                        except (ValueError, IndexError):
                            pass
            
        elif sType == "pattern":
            pass
            
        elif sType == "questions":
            options = [str(i) for i in range(10)]
            
            for q_num, opts in enumerate(section["indices"], 1):
                q_key = str(q_num)
                student_ans_list = decoded["answers"].get(q_key, [])
                
                correct_ans_list = []
                if not is_master and model_answer:
                    # 模範解答（正解）のリストを取得する
                    correct_ans_list = model_answer.get(q_key, [])
                
                for i, idx in enumerate(opts):
                    opt_str = options[i]
                    x, y, w, h = bubbles_flat[idx]
                    center = (x + w//2, y + h//2)
                    radius = max(w, h) // 2
                    
                    if is_master:
                        # 登録時(Master)モードなら、検出したマークを単に青丸で囲むだけ
                        if opt_str in student_ans_list:
                            cv2.circle(annotated, center, radius, (255, 0, 0), 2)
                    else:
                        # ★ 採点モード (比較処理)
                        if opt_str in student_ans_list and opt_str in correct_ans_list:
                            # 正解(塗っていて、合っている): 緑の丸
                            cv2.circle(annotated, center, radius, (0, 255, 0), 2)
                        elif opt_str in student_ans_list and opt_str not in correct_ans_list:
                            # 不正解(塗ってるけど、間違っている / マルチマークエラー等): 赤の丸
                            cv2.circle(annotated, center, radius, (0, 0, 255), 2)
                        elif opt_str not in student_ans_list and opt_str in correct_ans_list:
                            # 空白(塗っていないが、実はこれが正解だった): 青い四角枠で教える
                            cv2.rectangle(annotated, (x, y), (x+w, y+h), (255, 0, 0), 2)
                            
    return annotated

def process_scan_file(file_path, master_img, bubbles_flat, layout_config, model_answers_map, threshold_mode="fixed", fixed_threshold=0.40):
    """
    1つのアップロードファイル（PDFや画像）を総合的に受け取り、
    画像の読み込み → アライメント（位置合わせ） → 濃度判定 → 採点 → 結果画像の生成
    という一連のパイプライン（流れ作業）を実行します。
    """
    results = []
    errors = []
    
    # 1. 読み込み (Generatorを用いたループ処理)
    for sub_name, scan_img in load_images_from_path(file_path):
        try:
            if scan_img is None: 
                errors.append(f"{sub_name}: Image loaded as None")
                continue
                
            # 2. 画像の位置補正 (アライメント)
            # 全く同じピクセルサイズなら補正不要、違えば射影変換を実行
            try:
                if scan_img.shape == master_img.shape:
                    aligned_img = scan_img.copy()
                else:
                    aligned_img = align_images(scan_img, master_img)
            except Exception as e:
                errors.append(f"{sub_name}: Alignment failed - {str(e)}")
                continue
            
            # 3. 黒さの検出
            detected_indices = detect_marks(aligned_img, bubbles_flat)
            
            # 4. JSON構造へのデコード (複数回答OKロジック等の適用)
            decoded = decode_structure(detected_indices, layout_config, threshold_mode, fixed_threshold)
            
            # 5. 採点処理ロジック
            pattern = decoded["pattern"]
            
            # 模範解答が見つからなければ、一番無難なもの(DefaultやA)をフォールバックとして採用
            if pattern in model_answers_map:
                model_answer = model_answers_map[pattern]
            elif "Default" in model_answers_map:
                model_answer = model_answers_map["Default"]
            else:
                model_answer = model_answers_map.get("A", {})
                
            correct_count = 0
            total_questions = 0
            wrong_answers = []
            
            for q_num, student_ans_list in decoded["answers"].items():
                q_key = str(q_num)
                if q_key in model_answer:
                    total_questions += 1
                    correct_ans = model_answer[q_key]
                    
                    # Javaにおける correct_ans.equals(student_ans_list) のような厳密な集合比較。
                    # 両方のリストが同じ要素(例:["2"] と ["2"])を持っていればTrue、
                    # 違う場合(例:["2", "4"] と ["2"])はFalse(不正解)になります。
                    if set(student_ans_list) == set(correct_ans):
                        correct_count += 1
                    else:
                        # 誤答の場合、詳細を記録する
                        wrong_answers.append({
                            "question": q_key,
                            "student_ans": ",".join(student_ans_list) if student_ans_list else "未回答",
                            "correct_ans": ",".join(correct_ans)
                        })
            
            # 正答率(パーセント)の算出
            score_pct = (correct_count / total_questions * 100) if total_questions > 0 else 0
            
            # 6. フィードバック画像の描画
            _is_master = True if not model_answers_map else False
            annotated_img = draw_feedback(aligned_img, decoded, layout_config, bubbles_flat, is_master=_is_master, model_answer=model_answer)
            
            # 結果を一つの Dictionary としてリストに追加する
            results.append({
                "Filename": sub_name,
                "Student_ID": decoded["student_id"],
                "Pattern": pattern,
                "Score": score_pct,
                "Correct_Count": correct_count,
                "Total_Questions": total_questions,
                "Detected_Data": decoded,
                "Wrong_Answers": wrong_answers,
                "Aligned_Image": aligned_img,
                "Annotated_Image": annotated_img
            })

        except Exception as e:
            err_msg = f"Error processing page {sub_name} in {file_path}: {e}"
            print(err_msg)
            errors.append(err_msg)
            continue
            
    return results, errors

def main():
    """
    CLI（コマンドプロンプトやPowerShell）からこのスクリプトを直接実行した場合のエントリーポイントです。
    （※今回のexe化アプリではブラウザ画面から操作するため、基本的には呼ばれませんが、
    デバッグ用途で残してあります。Javaでいうところの public static void main() のようなものです。）
    """
    parser = argparse.ArgumentParser(description="Mark Sheet Grading System")
    parser.add_argument("--scan_dir", required=True, help="Directory containing scanned PDFs/Images")
    parser.add_argument("--master_layout", default="master_layout_v2.json", help="Path to flat layout JSON")
    parser.add_argument("--layout_config", default="layout_config.json", help="Path to structured layout JSON")
    parser.add_argument("--master_img", default="NewMaster.png", help="Path to Master Image")
    parser.add_argument("--output", default="results.csv", help="Output CSV file")
    
    args = parser.parse_args()
    
    print("Loading Master Template...")
    if args.master_img.lower().endswith('.pdf'):
        from analyze_master import pdf_to_image
        if os.path.exists(args.master_img):
            master_img = pdf_to_image(args.master_img)
        else:
            master_img = None
    else:
        master_img = cv2.imread(args.master_img)
        
    if master_img is None:
        print(f"Error: Master image {args.master_img} not found or could not be loaded.")
        return
    
    with open(args.master_layout, "r") as f:
        bubbles_flat = json.load(f)
    with open(args.layout_config, "r") as f:
        layout_config = json.load(f)
        
    mock_answer = {str(i): ["a"] for i in range(1, 81)}
    model_answers_map = {
        "A": mock_answer, "B": mock_answer, "C": mock_answer, "D": mock_answer, "?": mock_answer, "Default": mock_answer
    }
        
    extensions = ['*.pdf', '*.png', '*.jpg', '*.jpeg']
    files = []
    for ext in extensions:
        files.extend(glob.glob(os.path.join(args.scan_dir, ext)))
        
    results = []
    print(f"Found {len(files)} files to process.")
    
    for file_path in files:
        filename = os.path.basename(file_path)
        print(f"Processing {filename}...")
        
        file_results, file_errors = process_scan_file(file_path, master_img, bubbles_flat, layout_config, model_answers_map)
        
        if file_errors:
            for err in file_errors:
                print(f"  [WARN] {err}")
        
        if file_results:
            for res in file_results:
                res_csv = {
                    "Filename": res["Filename"],
                    "Student_ID": res["Student_ID"],
                    "Pattern": res["Pattern"],
                    "Score": f"{res['Score']:.1f}",
                    "Correct": f"{res['Correct_Count']}/{res['Total_Questions']}"
                }
                print(f"  ID:{res['Student_ID']} Type:{res['Pattern']} Score: {res['Score']:.1f}% ({res['Filename']})")
                results.append(res_csv)

    if results:
        keys = results[0].keys()
        with open(args.output, "w", newline='') as f:
            dict_writer = csv.DictWriter(f, keys)
            dict_writer.writeheader()
            dict_writer.writerows(results)
        print(f"Results saved to {args.output}")
    else:
        print("No results generated.")

if __name__ == "__main__":
    main()
