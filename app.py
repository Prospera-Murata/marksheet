from flask import Flask, render_template, request, jsonify, send_from_directory
import os
import json
import cv2            # OpenCV (画像処理ライブラリ)
import numpy as np    # 数値計算用ライブラリ
import base64         # 画像データを文字列化するためのライブラリ
import uuid           # ランダムなIDを生成するライブラリ
import shutil         # ファイルやフォルダを削除するためのライブラリ
import sys            # システムの実行環境を取得するためのライブラリ
import glob
import datetime
import socket
import webbrowser     # ブラウザを自動で立ち上げるライブラリ
from threading import Timer # マルチスレッド処理用のタイマー機能

# OMR（マークシート採点）用の自作メインロジックをインポート
from grade import process_scan_file
from analyze_master import pdf_to_image

APP_VERSION = "0.2.4"

# =========================================================
# Webアプリケーションの初期化
# =========================================================
if getattr(sys, 'frozen', False):
    # exe化されている場合、HTML/CSS/JSは一時フォルダ(_MEIPASS)から配信し、
    # 永続データ(模範解答・履歴・アップロード一時ファイル)は exe と同じフォルダに保存する。
    template_folder = os.path.join(sys._MEIPASS, 'templates')
    static_folder = os.path.join(sys._MEIPASS, 'static')
    app = Flask(__name__, template_folder=template_folder, static_folder=static_folder)
    BASE_DIR = os.path.dirname(sys.executable)
else:
    app = Flask(__name__)
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 永続ファイル・一時ファイルの保存フォルダ定義
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
RESULTS_FOLDER = os.path.join(BASE_DIR, 'static', 'results')
HISTORY_FOLDER = os.path.join(BASE_DIR, 'static', 'history')
MODEL_IMAGES_FOLDER = os.path.join(BASE_DIR, 'static', 'models')

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULTS_FOLDER, exist_ok=True)
os.makedirs(HISTORY_FOLDER, exist_ok=True)
os.makedirs(MODEL_IMAGES_FOLDER, exist_ok=True)

def save_image_unicode(path, img):
    """日本語を含むパスでも確実に画像を保存するヘルパー関数"""
    ext = os.path.splitext(path)[1] or '.png'
    ok, buffer = cv2.imencode(ext, img)
    if not ok:
        raise ValueError(f"Failed to encode image: {path}")
    with open(path, 'wb') as f:
        f.write(buffer.tobytes())

# =========================================================
# キャッシュ無効化（更新後に古いJS/CSSが残るのを防ぐ）
# =========================================================
@app.after_request
def add_no_cache_headers(response):
    if request.path == '/' or request.path.startswith('/static/') or request.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response

# =========================================================
# アプリケーション全体で共有する状態
# =========================================================
MASTER_PDF_PATH = os.path.join(BASE_DIR, "Master.pdf")
LAYOUT_FLAT_PATH = os.path.join(BASE_DIR, "master_layout.json")
LAYOUT_CONFIG_PATH = os.path.join(BASE_DIR, "layout_config.json")
MODEL_ANSWERS_FILE = os.path.join(BASE_DIR, "model_answers.json")
MODEL_METADATA_FILE = os.path.join(BASE_DIR, "model_metadata.json")
MODEL_METADATA = {"filename": "未登録", "visual_urls": {}}

print("Loading assets...")

if os.path.exists(MASTER_PDF_PATH):
    MASTER_IMG = pdf_to_image(MASTER_PDF_PATH)
elif os.path.exists("Master.pdf"):
    MASTER_IMG = pdf_to_image("Master.pdf")
else:
    print("CRITICAL: Master.pdf not found.")
    MASTER_IMG = None

with open(LAYOUT_FLAT_PATH, "r", encoding="utf-8") as f:
    BUBBLES_FLAT = json.load(f)
with open(LAYOUT_CONFIG_PATH, "r", encoding="utf-8") as f:
    LAYOUT_CONFIG = json.load(f)

if os.path.exists(MODEL_ANSWERS_FILE):
    with open(MODEL_ANSWERS_FILE, "r", encoding="utf-8") as f:
        MODEL_ANSWERS_MAP = json.load(f)
else:
    MODEL_ANSWERS_MAP = {}

if os.path.exists(MODEL_METADATA_FILE):
    with open(MODEL_METADATA_FILE, "r", encoding="utf-8") as f:
        MODEL_METADATA = json.load(f)

print("Assets loaded.")

# =========================================================
# ルーティング設定（APIエンドポイント）
# =========================================================

@app.route('/')
def index():
    return render_template('index.html', version=APP_VERSION)

@app.route('/media/models/<filename>', methods=['GET'])
def serve_model_image(filename):
    safe_file = os.path.basename(filename)
    return send_from_directory(MODEL_IMAGES_FOLDER, safe_file)

@app.route('/media/history/<batch_id>/<filename>', methods=['GET'])
def serve_history_image(batch_id, filename):
    safe_batch = os.path.basename(batch_id)
    safe_file = os.path.basename(filename)
    return send_from_directory(os.path.join(HISTORY_FOLDER, safe_batch), safe_file)

@app.route('/api/status', methods=['GET'])
def get_status():
    """Returns current system status"""
    is_registered = len(MODEL_ANSWERS_MAP) > 0
    return jsonify({
        "version": APP_VERSION,
        "model_answer_registered": is_registered,
        "patterns": list(MODEL_ANSWERS_MAP.keys()),
        "visual_urls": MODEL_METADATA.get("visual_urls", {}),
        "filename": MODEL_METADATA.get("filename", "未登録")
    })

@app.route('/api/shutdown', methods=['POST'])
def shutdown_app():
    """アプリプロセスを安全に終了する"""
    Timer(0.3, lambda: os._exit(0)).start()
    return jsonify({"message": "Shutting down..."})

@app.route('/api/register_answer', methods=['POST'])
def register_answer():
    """
    [POST] 模範解答の登録API
    """
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400

    if MASTER_IMG is None:
        return jsonify({"error": "Master.pdf が見つかりません。アプリと同じフォルダに配置してください。"}), 500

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
            model_img_path = os.path.join(MODEL_IMAGES_FOLDER, filename)
            save_image_unicode(model_img_path, annotated)

            visual_url = f"/media/models/{filename}"

            ok, buffer = cv2.imencode('.png', annotated)
            if ok:
                img_b64 = base64.b64encode(buffer).decode('utf-8')

        MODEL_ANSWERS_MAP[detected_pattern] = extracted_answers
        MODEL_METADATA["filename"] = os.path.basename(file.filename)

        if "visual_urls" not in MODEL_METADATA:
            MODEL_METADATA["visual_urls"] = {}
        if visual_url:
            MODEL_METADATA["visual_urls"][detected_pattern] = visual_url

        with open(MODEL_ANSWERS_FILE, "w", encoding="utf-8") as f:
            json.dump(MODEL_ANSWERS_MAP, f, ensure_ascii=False)
        with open(MODEL_METADATA_FILE, "w", encoding="utf-8") as f:
            json.dump(MODEL_METADATA, f, ensure_ascii=False)

        return jsonify({
            "message": "Model answer registered successfully.",
            "pattern": detected_pattern,
            "count": len(extracted_answers),
            "filename": os.path.basename(file.filename),
            "visual_feedback": f"data:image/png;base64,{img_b64}" if img_b64 else "",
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

    if "visual_urls" in MODEL_METADATA:
        for pat, url in MODEL_METADATA["visual_urls"].items():
            filename = os.path.basename(url)
            for folder in (MODEL_IMAGES_FOLDER, os.path.join(app.root_path, 'static'), os.path.join(BASE_DIR, 'static')):
                img_path = os.path.join(folder, filename)
                if os.path.exists(img_path):
                    try:
                        os.remove(img_path)
                    except Exception:
                        pass

    for folder in (os.path.join(app.root_path, 'static'), os.path.join(BASE_DIR, 'static')):
        old_img_path = os.path.join(folder, 'model_answer.png')
        if os.path.exists(old_img_path):
            try:
                os.remove(old_img_path)
            except Exception:
                pass

    MODEL_ANSWERS_MAP = {}
    MODEL_METADATA = {"filename": "未登録", "visual_urls": {}}

    if os.path.exists(MODEL_ANSWERS_FILE):
        os.remove(MODEL_ANSWERS_FILE)
    if os.path.exists(MODEL_METADATA_FILE):
        os.remove(MODEL_METADATA_FILE)

    return jsonify({"message": "Model answer reset successfully."})

@app.route('/api/history', methods=['GET'])
def get_history_list():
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
    history_list.sort(key=lambda x: x.get("date", ""), reverse=True)
    return jsonify({"history": history_list})

@app.route('/api/history/<history_id>', methods=['GET'])
def get_history_detail(history_id):
    safe_id = os.path.basename(history_id)
    history_file = os.path.join(HISTORY_FOLDER, f"history_{safe_id}.json")
    if not os.path.exists(history_file):
        return jsonify({"error": "History not found"}), 404
    try:
        with open(history_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return jsonify(data)
    except Exception as e:
        return jsonify({"error": f"Failed to load history: {e}"}), 500

@app.route('/api/grade', methods=['POST'])
def grade_files():
    """
    [POST] 生徒の回答画像を採点するAPI（複数ファイル同時対応）
    """
    if not MODEL_ANSWERS_MAP:
        return jsonify({"error": "No model answers registered! Please register one first."}), 400

    if MASTER_IMG is None:
        return jsonify({"error": "Master.pdf が見つかりません。アプリと同じフォルダに配置してください。"}), 500

    if 'files' not in request.files:
        return jsonify({"error": "No files provided"}), 400

    files = request.files.getlist('files')
    results = []

    batch_id = str(uuid.uuid4())
    batch_dir = os.path.join(UPLOAD_FOLDER, batch_id)
    os.makedirs(batch_dir, exist_ok=True)

    try:
        for file in files:
            if file.filename == '':
                continue

            safe_name = os.path.basename(file.filename)
            file_path = os.path.join(batch_dir, safe_name)
            file.save(file_path)

            try:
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
                        print(f"Grade Error for {safe_name}: {err}")

                if batch_results:
                    for res in batch_results:
                        annotated = res.get('Annotated_Image')
                        if annotated is not None:
                            history_images_dir = os.path.join(HISTORY_FOLDER, batch_id)
                            os.makedirs(history_images_dir, exist_ok=True)
                            img_filename = f"{uuid.uuid4()}.png"
                            img_path = os.path.join(history_images_dir, img_filename)
                            save_image_unicode(img_path, annotated)
                            res["visual_feedback"] = f"/media/history/{batch_id}/{img_filename}"

                        if "Aligned_Image" in res:
                            del res["Aligned_Image"]
                        if "Annotated_Image" in res:
                            del res["Annotated_Image"]

                        results.append(res)
            except Exception as e:
                print(f"Error processing {safe_name}: {e}")
                continue

        if results:
            now = datetime.datetime.now()
            timestamp = now.strftime("%Y%m%d_%H%M%S")
            history_file = os.path.join(HISTORY_FOLDER, f"history_{timestamp}_{batch_id}.json")
            history_data = {
                "id": f"{timestamp}_{batch_id}",
                "date": now.strftime("%Y/%m/%d %H:%M:%S"),
                "count": len(results),
                "results": results
            }
            with open(history_file, "w", encoding='utf-8') as f:
                json.dump(history_data, f, ensure_ascii=False)

        return jsonify({"results": results})

    finally:
        if os.path.exists(batch_dir):
            try:
                shutil.rmtree(batch_dir)
            except Exception as e:
                print(f"Warning: Could not delete batch dir {batch_dir}: {e}")

def find_available_port(start_port=5000, max_tries=50):
    """start_port が使用中（旧プロセス残存など）の場合は空きポートを返す"""
    for port in range(start_port, start_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', port))
                return port
            except OSError:
                continue
    return start_port

def open_browser(port):
    webbrowser.open_new(f"http://127.0.0.1:{port}/")

if __name__ == '__main__':
    port = find_available_port(5000)
    Timer(1.25, open_browser, args=[port]).start()
    app.run(host='127.0.0.1', port=port, debug=False)
