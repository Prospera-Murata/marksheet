from flask import Flask, render_template, request, jsonify
import os
import json
import cv2            # OpenCV (画像処理ライブラリ)
import numpy as np    # 数値計算用ライブラリ
import base64         # 画像データを文字列化するためのライブラリ
import uuid           # ランダムなIDを生成するライブラリ
import shutil         # ファイルやフォルダを削除するためのライブラリ
import sys            # システムの実行環境を取得するためのライブラリ
import webbrowser     # ブラウザを自動で立ち上げるライブラリ
from threading import Timer # マルチスレッド処理用のタイマー機能

# ---------------------------------------------------------
# メインアプリケーション（Webサーバー）
# 
# 【概要】
# このスクリプトは、Javaにおける Spring Boot (Tomcat内蔵) と全く同じ役割を持ちます。
# Flaskという軽量Webフレームワークを使い、画面(HTML/CSS/JS)を配信（ルーティング）し、
# ユーザーからアップロードされた画像を受信して、Pythonの画像処理エンジン(grade.py)に渡します。
# ---------------------------------------------------------

# OMR（マークシート採点）用の自作メインロジックをインポート
from grade import process_scan_file
from analyze_master import pdf_to_image

# =========================================================
# Webアプリケーションの初期化 (Spring Bootの @SpringBootApplication に相当)
# =========================================================
# sys.frozen は、PyInstallerによって「exe化」されているかどうかを判定します。
if getattr(sys, 'frozen', False):
    # exe化されている場合、HTMLやCSSは特殊な一時フォルダ(_MEIPASS)に解凍されるため、その一時フォルダのパスを指定します。
    template_folder = os.path.join(sys._MEIPASS, 'templates')
    static_folder = os.path.join(sys._MEIPASS, 'static')
    app = Flask(__name__, template_folder=template_folder, static_folder=static_folder)
else:
    # 開発環境（VSCode等での通常のPython実行）の場合
    app = Flask(__name__)

# 一時ファイルの保存フォルダ定義
UPLOAD_FOLDER = 'uploads'
RESULTS_FOLDER = 'static/results'
HISTORY_FOLDER = 'static/history'
os.makedirs(HISTORY_FOLDER, exist_ok=True)
# exist_ok=True は、フォルダが既に存在していてもエラーにしない設定 (Javaの mkdirs() 相当)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULTS_FOLDER, exist_ok=True)

# =========================================================
# アプリケーション全体で共有する状態 (グローバル変数 / Javaの static定数)
# =========================================================
MASTER_PDF_PATH = "Master.pdf"
LAYOUT_FLAT_PATH = "master_layout.json"
LAYOUT_CONFIG_PATH = "layout_config.json"
MODEL_ANSWERS_FILE = "model_answers.json"
MODEL_METADATA_FILE = "model_metadata.json"
MODEL_METADATA = {"filename": "未登録"}

print("Loading assets...")

# 1. 模範解答用マスター画像の読み込み（オンメモリ化）
# Spring Bootの @PostConstruct のように、サーバー起動時に1回だけ実行されます。
if os.path.exists(MASTER_PDF_PATH):
    MASTER_IMG = pdf_to_image(MASTER_PDF_PATH)
else:
    if os.path.exists("Master.pdf"):
         MASTER_IMG = pdf_to_image("Master.pdf")
    else:
         print("CRITICAL: Master.pdf not found.")
         MASTER_IMG = None

# 2. 座標レイアウトのJSONをメモリにロード
# with open(...) as f: は、Javaの try-with-resources と同じで、変数のスコープを抜けたら自動でCloseします。
with open(LAYOUT_FLAT_PATH, "r") as f:
    BUBBLES_FLAT = json.load(f)
with open(LAYOUT_CONFIG_PATH, "r") as f:
    LAYOUT_CONFIG = json.load(f)
    
# 3. 過去に登録された模範解答データ(Map)のロード
if os.path.exists(MODEL_ANSWERS_FILE):
    with open(MODEL_ANSWERS_FILE, "r") as f:
        MODEL_ANSWERS_MAP = json.load(f) # JSON文字列を Pythonの辞書 (Javaの HashMap<String, Object>) に変換
else:
    MODEL_ANSWERS_MAP = {} # 登録されていない場合は空のHashMapを作成して初期化

if os.path.exists(MODEL_METADATA_FILE):
    with open(MODEL_METADATA_FILE, "r") as f:
        MODEL_METADATA = json.load(f)
    
print("Assets loaded.")

# =========================================================
# ルーティング設定（APIエンドポイント）
# Java/Spring Bootの @RestController と @RequestMapping に相当します。
# =========================================================

@app.route('/')
def index():
    """
    ユーザーがブラウザで http://localhost:5000/ にアクセスした時に呼ばれます。
    templates フォルダの中の index.html を返します (画面表示)。
    """
    return render_template('index.html')

@app.route('/api/status', methods=['GET'])
def get_status():
    """Returns current system status"""
    is_registered = len(MODEL_ANSWERS_MAP) > 0
    return jsonify({
        "model_answer_registered": is_registered,
        "patterns": list(MODEL_ANSWERS_MAP.keys()),
        "visual_urls": MODEL_METADATA.get("visual_urls", {}),
        "filename": MODEL_METADATA.get("filename", "未登録")
    })

@app.route('/api/register_answer', methods=['POST'])
def register_answer():
    """
    [POST] 模範解答の登録API
    マルチパートリクエスト(Multipart/form-data)で画像ファイルを受け取ります。
    """
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400 # 400 Bad Request
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400
        
    ext = os.path.splitext(file.filename)[1]
    temp_filename = f"temp_master_{uuid.uuid4()}{ext}"
    temp_path = os.path.join(UPLOAD_FOLDER, temp_filename)
    
    try:
        file.save(temp_path)
        
        results, errors = process_scan_file(
            temp_path, 
            MASTER_IMG, 
            BUBBLES_FLAT, 
            LAYOUT_CONFIG, 
            {}, 
            threshold_mode="fixed", 
            fixed_threshold=0.40
        )
        
        if not results:
            error_details = "; ".join(errors) if errors else "Unknown processing error"
            return jsonify({"error": f"Could not read the answer sheet. Details: {error_details}"}), 400
            
        result = results[0]
        
        decoded_data = result.get('Detected_Data', {})
        extracted_answers = decoded_data.get('answers', {})
        
        if not extracted_answers:
             return jsonify({"error": "No answers detected in the file."}), 400
        
        extracted_answers = {k: v for k, v in extracted_answers.items() if v}
        
        detected_pattern = result.get('Pattern', '?')
        if not detected_pattern or detected_pattern == '?' or detected_pattern.strip() == '':
             detected_pattern = "Default"
             
        annotated = result.get('Annotated_Image')
        img_b64 = ""
        visual_url = ""
        if annotated is not None:
            safe_pattern = "".join([c for c in detected_pattern if c.isalnum()]) or "Default"
            filename = f"model_answer_{safe_pattern}.png"
            static_img_path = os.path.join(app.root_path, 'static', filename)
            cv2.imwrite(static_img_path, annotated)
            
            visual_url = f"/static/{filename}"
            
            _, buffer = cv2.imencode('.png', annotated)
            img_b64 = base64.b64encode(buffer).decode('utf-8')
             
        MODEL_ANSWERS_MAP[detected_pattern] = extracted_answers
        MODEL_METADATA["filename"] = file.filename
        
        if "visual_urls" not in MODEL_METADATA:
            MODEL_METADATA["visual_urls"] = {}
        if visual_url:
            MODEL_METADATA["visual_urls"][detected_pattern] = visual_url
        
        with open(MODEL_ANSWERS_FILE, "w") as f:
            json.dump(MODEL_ANSWERS_MAP, f)
        with open(MODEL_METADATA_FILE, "w") as f:
            json.dump(MODEL_METADATA, f)
            
        return jsonify({
            "message": "Model answer registered successfully.",
            "pattern": detected_pattern,
            "count": len(extracted_answers),
            "filename": file.filename,
            "visual_feedback": f"data:image/png;base64,{img_b64}",
            "visual_url": visual_url
        })
        
    except Exception as e:
        print(f"Error in register_answer: {e}")
        return jsonify({"error": f"Processing failed: {str(e)}"}), 500
        
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception as e:
                print(f"Warning: Could not delete temp file {temp_path}: {e}")

@app.route('/api/reset_answer', methods=['POST'])
def reset_answer():
    """
    [POST] 登録されている模範解答データをすべて消去するAPI
    """
    global MODEL_ANSWERS_MAP, MODEL_METADATA
    
    # 物理ファイル(JSON)も削除する前に関連画像を削除
    if "visual_urls" in MODEL_METADATA:
        for pat, url in MODEL_METADATA["visual_urls"].items():
            filename = os.path.basename(url)
            static_img_path = os.path.join(app.root_path, 'static', filename)
            if os.path.exists(static_img_path):
                try:
                    os.remove(static_img_path)
                except:
                    pass

    # 旧形式互換
    old_img_path = os.path.join(app.root_path, 'static', 'model_answer.png')
    if os.path.exists(old_img_path):
        try: os.remove(old_img_path)
        except: pass

    MODEL_ANSWERS_MAP = {}
    MODEL_METADATA = {"filename": "未登録", "visual_urls": {}}
    
    if os.path.exists(MODEL_ANSWERS_FILE):
        os.remove(MODEL_ANSWERS_FILE)
    if os.path.exists(MODEL_METADATA_FILE):
        os.remove(MODEL_METADATA_FILE)
            
    return jsonify({"message": "Model answer reset successfully."})

@app.route('/api/grade', methods=['POST'])

@app.route('/api/history', methods=['GET'])
def get_history_list():
    import glob
    history_files = glob.glob(os.path.join(HISTORY_FOLDER, 'history_*.json'))
    history_list = []
    for hf in history_files:
        try:
            with open(hf, 'r', encoding='utf-8') as f:
                data = json.load(f)
                history_list.append({
                    "id": data.get("id"),
                    "date": data.get("date"),
                    "count": data.get("count")
                })
        except Exception as e:
            print(f"Error reading {hf}: {e}")
    # Sort by date descending
    history_list.sort(key=lambda x: x["date"], reverse=True)
    return jsonify({"history": history_list})

@app.route('/api/history/<history_id>', methods=['GET'])
def get_history_detail(history_id):
    history_file = os.path.join(HISTORY_FOLDER, f"history_{history_id}.json")
    if not os.path.exists(history_file):
        return jsonify({"error": "History not found"}), 404
    try:
        with open(history_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return jsonify(data)
    except Exception as e:
        return jsonify({"error": f"Failed to load history: {e}"}), 500

def grade_files():
    """
    [POST] 生徒の回答画像を採点するAPI（複数ファイル同時対応）
    """
    if not MODEL_ANSWERS_MAP:
         return jsonify({"error": "No model answers registered! Please register one first."}), 400

    if 'files' not in request.files:
        return jsonify({"error": "No files provided"}), 400
    
    # getlist() により、複数アップロードされたファイル(MultipartのList)を取得します。
    files = request.files.getlist('files')
    results = []
    
    # 複数ファイルを一時的に保存するための専用フォルダ（UUIDでユニーク名）を作成
    batch_id = str(uuid.uuid4())
    batch_dir = os.path.join(UPLOAD_FOLDER, batch_id)
    os.makedirs(batch_dir, exist_ok=True)
    
    try:
        for file in files:
            if file.filename == '':
                continue
                
            # アップロードされたファイルを一時フォルダに保存
            file_path = os.path.join(batch_dir, file.filename)
            file.save(file_path)
            
            try:
                # 生徒の解答用紙採点では、環境（影やインクの濃さ）に影響されにくいように
                # threshold_mode="adaptive" (相対的しきい値モード) を使って OMR エンジンを呼び出します。
                batch_results, batch_errors = process_scan_file(
                    file_path, 
                    MASTER_IMG, 
                    BUBBLES_FLAT, 
                    LAYOUT_CONFIG, 
                    MODEL_ANSWERS_MAP,
                    threshold_mode="adaptive"
                )
                
                if batch_errors:
                    for err in batch_errors:
                        print(f"Grade Error for {file.filename}: {err}")

                if batch_results:
                    for res in batch_results:
                        # 採点結果の赤丸/緑丸が描画済みの画像配列(Annotated_Image)をBase64変換してレスポンスに乗せる
                        annotated = res.get('Annotated_Image')
                        if annotated is not None:
                            history_images_dir = os.path.join(HISTORY_FOLDER, batch_id)
                            os.makedirs(history_images_dir, exist_ok=True)
                            img_filename = f"{uuid.uuid4()}.png"
                            img_path = os.path.join(history_images_dir, img_filename)
                            cv2.imwrite(img_path, annotated)
                            res["visual_feedback"] = f"/static/history/{batch_id}/{img_filename}"
                        
                        # OpenCVの巨大な多次元配列オブジェクトはJSONに直接変換(Serialize)できないため、
                        # 不要になったら Dictionary(Map) から削除(delete)しておきます。
                        if "Aligned_Image" in res:
                            del res["Aligned_Image"]
                        if "Annotated_Image" in res:
                            del res["Annotated_Image"]
                        
                        results.append(res)
            except Exception as e:
                print(f"Error processing {file.filename}: {e}")
                continue
        
        
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        history_file = os.path.join(HISTORY_FOLDER, f"history_{timestamp}_{batch_id}.json")
        history_data = {
            "id": f"{timestamp}_{batch_id}",
            "date": datetime.datetime.now().strftime("%Y/%m/%d %H:%M:%S"),
            "count": len(results),
            "results": results
        }
        with open(history_file, "w", encoding='utf-8') as f:
            json.dump(history_data, f, ensure_ascii=False)
            
        return jsonify({"results": results})
        
    finally:
        # ディレクトリごと中のファイルをすべて再帰的(recursive)に削除
        if os.path.exists(batch_dir):
            try:
                shutil.rmtree(batch_dir)
            except Exception as e:
                print(f"Warning: Could not delete batch dir {batch_dir}: {e}")

def open_browser():
    """
    アプリケーション起動時に、自動で規定のWebブラウザ(ChromeやEdgeなど)を立ち上げる関数です。
    """
    webbrowser.open_new("http://127.0.0.1:5000/")

if __name__ == '__main__':
    # Javaにおける main メソッドです。
    
    # サーバーの立ち上がりに数秒かかるため、バックグラウンドスレッド(Timer)で
    # 指定秒数(1.25秒)遅延させてからブラウザを開く関数を非同期に実行します。
    # Javaの new Timer().schedule(new TimerTask(){...}, 1250); に等しい処理です。
    Timer(1.25, open_browser).start()
    
    # FlaskのWebサーバーを指定されたPortで起動 (実行するとスレッドはここでブロック・待機状態になります)
    app.run(host='127.0.0.1', port=5000, debug=False)
