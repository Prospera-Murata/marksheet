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
    # 現在、模範解答が1つでも登録されているかを判定 (Mapのサイズが0より大きいか)
    is_registered = len(MODEL_ANSWERS_MAP) > 0
    # Pythonの辞書(Map)などのオブジェクトは、jsonify関数を通すことで
    # 自動的にレスポンスヘッダ(Content-Type: application/json)を付与したJSON文字列に変換されます。
    return jsonify({
        "model_answer_registered": is_registered,
        "patterns": list(MODEL_ANSWERS_MAP.keys()),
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
        
    # 同時に複数登録されても競合しないよう、ランダムなUUID (Javaの UUID.randomUUID()) を作って一時保存
    ext = os.path.splitext(file.filename)[1]
    temp_filename = f"temp_master_{uuid.uuid4()}{ext}"
    temp_path = os.path.join(UPLOAD_FOLDER, temp_filename)
    
    try:
        file.save(temp_path) # InputStreamからファイルへの書き込みをFlaskが自動でやってくれます
        
        # OMR採点エンジン (grade.py の process_scan_file 関数) を呼び出し
        # 模範解答の登録時は「確実に黒いマークだけを読みたい」ため、fixed_threshold(固定しきい値) を使います。
        results, errors = process_scan_file(
            temp_path, 
            MASTER_IMG, 
            BUBBLES_FLAT, 
            LAYOUT_CONFIG, 
            {}, # まだ模範解答はないので空のMapを比較用として渡す
            threshold_mode="fixed", 
            fixed_threshold=0.40
        )
        
        if not results:
            error_details = "; ".join(errors) if errors else "Unknown processing error"
            return jsonify({"error": f"Could not read the answer sheet. Details: {error_details}"}), 400
            
        result = results[0]
        
        # 読み取ったデータ (深い階層のMapから取り出す)
        decoded_data = result.get('Detected_Data', {})
        extracted_answers = decoded_data.get('answers', {})
        
        if not extracted_answers:
             return jsonify({"error": "No answers detected in the file."}), 400
        
        # python特有の「辞書内包表記」(Dict Comprehension)。
        # Java 8 の Stream API で filter() をかけるのと同じです。
        # 「マークが空白(vが空リスト)ではない問題だけ」を抽出して新しい辞書を作っています。
        extracted_answers = {k: v for k, v in extracted_answers.items() if v}
        
        detected_pattern = result.get('Pattern', '?')
        if not detected_pattern or detected_pattern == '?' or detected_pattern.strip() == '':
             detected_pattern = "Default"
             
        # ===== 画像データの「Base64エンコード」処理 =====
        # Javaにおける byte[] to Base64 エンコードと同じです。
        # OpenCVの画像(numpy多次元配列)をPNGフォーマットのバイト列(buffer)に変換します。
        annotated = result.get('Annotated_Image')
        img_b64 = ""
        if annotated is not None:
            # 静的ファイルとして表示用に保存 (ブラウザのURLから参照させるため)
            static_img_path = os.path.join(app.root_path, 'static', 'model_answer.png')
            cv2.imwrite(static_img_path, annotated)
            # さらにフロントエンドに直接返す用のBase64文字列にも変換
            _, buffer = cv2.imencode('.png', annotated)
            # UTF-8の文字列に変換
            img_b64 = base64.b64encode(buffer).decode('utf-8')
             
        # メモリ上のグローバル辞書(Map)に模範解答データを保存
        MODEL_ANSWERS_MAP[detected_pattern] = extracted_answers
        MODEL_METADATA["filename"] = file.filename
        
        # 次回起動時にも記憶しておくため、ディスク上のJSONファイルに書き込み (永続化)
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
            "visual_url": "/static/model_answer.png"
        })
        
    except Exception as e:
        print(f"Error in register_answer: {e}")
        return jsonify({"error": f"Processing failed: {str(e)}"}), 500
        
    finally:
        # Javaにおける finally 句と同じく、エラーの有無に関わらず実行される。
        # 処理が終わった画像の一時ファイルを確実に削除（ゴミを残さない）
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
    # global 宣言をすることで、関数内から外側（グローバルスコープ）の変数を書き換えることができます。
    global MODEL_ANSWERS_MAP, MODEL_METADATA
    
    # 内容を空っぽのインスタンスに初期化
    MODEL_ANSWERS_MAP = {}
    MODEL_METADATA = {"filename": "未登録"}
    
    # 物理ファイル(JSON)も削除する
    if os.path.exists(MODEL_ANSWERS_FILE):
        os.remove(MODEL_ANSWERS_FILE)
    if os.path.exists(MODEL_METADATA_FILE):
        os.remove(MODEL_METADATA_FILE)
        
    static_img_path = os.path.join(app.root_path, 'static', 'model_answer.png')
    if os.path.exists(static_img_path):
        try:
            os.remove(static_img_path)
        except:
            pass
            
    return jsonify({"message": "Model answer reset successfully."})

@app.route('/api/grade', methods=['POST'])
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
                            _, buffer = cv2.imencode('.png', annotated)
                            img_b64 = base64.b64encode(buffer).decode('utf-8')
                            res["visual_feedback"] = f"data:image/png;base64,{img_b64}"
                        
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
