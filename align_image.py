import cv2 # OpenCV: 画像処理ライブラリ
import numpy as np # 行列・多次元配列の数値計算用ライブラリ
import fitz # PyMuPDF (PDFファイルを読み込んで画像化するライブラリ)

# ---------------------------------------------------------
# 画像の位置合わせ（アライメント）用スクリプト
# 
# 【概要】
# スマートフォン等で撮影されたマークシート画像は、回転したり斜めになったり
# 縮尺が変わったりしています。そのままでは指定した座標を定規のように当てて
# マークシートのスキャンをすることができないため、
# 「模範解答（Master.pdf）」と「撮影画像」の共通の特徴点（角や文字のカスレなど）を
# 何百個も探し出し、ピッタリ重なるように撮影画像を
# 「引っ張ったり縮めたり変形させる（射影変換）」という高度な数学的処理を行います。
# ---------------------------------------------------------

def load_master_image():
    """
    Master.pdf を高解像度（300 DPI）の画像オブジェクトとしてメモリ上に読み込みます。
    Javaにおける ImageIO.read(new File(...)) のような処理です。
    """
    doc = fitz.open("Master.pdf")
    page = doc.load_page(0) # 1ページ目を取得
    pix = page.get_pixmap(dpi=300) # 300dpiの高画質でピクセルデータ(Pixmap)を取得
    
    # ピクセルバイト列を OpenCV用の多次元配列(np.ndarray / Javaにおけるint[][][])に変換
    img_data = np.frombuffer(pix.samples, dtype=np.uint8)
    img = img_data.reshape(pix.h, pix.w, pix.n)
    
    # PDFがRGBA（透明度ありの4チャンネル）の場合は、OpenCVが扱いやすいRGBの3チャンネルに変換
    if pix.n == 4:
        img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
    return img

def align_images(img_scan, img_template):
    """
    img_scan (スマートフォン等で撮影された学生の画像) を、
    img_template (Master.pdf画像) とピッタリ同じサイズ・角度になるように
    補正（アライメント）して返します。
    """
    # 1. 処理を軽くするため、比較する両方の画像を白黒（グレースケール）に変換
    gray_scan = cv2.cvtColor(img_scan, cv2.COLOR_BGR2GRAY)
    gray_template = cv2.cvtColor(img_template, cv2.COLOR_BGR2GRAY)
    
    # 2. 特徴点抽出器（AKAZEアルゴリズム）の生成
    # AKAZEは、画像の中の「カド」や「文字の曲がり角」「特徴的な模様」を
    # 虫眼鏡のように見つけるための強力なアルゴリズムです。
    akaze = cv2.AKAZE_create()
    
    # それぞれの画像から Keypoints(特徴の場所) と Descriptors(その特徴を数値化した配列) を計算
    kp1, des1 = akaze.detectAndCompute(gray_scan, None)
    kp2, des2 = akaze.detectAndCompute(gray_template, None)
    
    if des1 is None or des2 is None:
        print("AKAZE: No descriptors found (特徴点が見つかりませんでした).")
        return img_scan

    # 3. 2つの画像の特徴点をくっつける（マッチング）
    # KNN (K-Nearest Neighbors) という手法を使い、「画像Aの点」に一番似ている「画像Bの点」を
    # 念のため 2つ（k=2）探します。
    matcher = cv2.DescriptorMatcher_create(cv2.DESCRIPTOR_MATCHER_BRUTEFORCE_HAMMING)
    knn_matches = matcher.knnMatch(des1, des2, k=2)
    
    # 4. 信頼できるマッチング結果だけを残すフィルター処理 (Lowe's Ratio Test)
    good_matches = []
    # 他言語の拡張forループ（foreach）: for (Match[] matchPair : knn_matches) に相当
    for m, n in knn_matches:
        # 1番似ている点(m)が、2番目に似ている点(n)よりも「圧倒的に似ている」場合のみ採用する
        # （似たような点が複数ある紛らわしいカスレなどは、誤判定を防ぐために除外する）
        if m.distance < 0.75 * n.distance:
            good_matches.append(m)
            
    if len(good_matches) < 10:
        # 共通のドット痕（特徴点）が少なすぎる場合は変形計算ができないため、補正を諦めてそのまま返す
        print(f"AKAZE: Not enough good matches ({len(good_matches)}).")
        return img_scan
        
    # 5. 特徴点の座標データ(X, Y)だけを抽出して新しく配列(Matrix)に格納
    points1 = np.zeros((len(good_matches), 2), dtype=np.float32)
    points2 = np.zeros((len(good_matches), 2), dtype=np.float32)
    
    for i, match in enumerate(good_matches):
        points1[i, :] = kp1[match.queryIdx].pt
        points2[i, :] = kp2[match.trainIdx].pt
        
    # 6. ホモグラフィ行列（変形させるための計算式）を求める
    # RANSACという統計的な手法を使い、一部の「間違ってマッチングされた点」を無視して、
    # 最も妥当な変形の法則（行列）を計算します。
    h_matrix, mask = cv2.findHomography(points1, points2, cv2.RANSAC)
    
    if h_matrix is None:
        print("AKAZE: Homography could not be computed (変形行列が計算できませんでした).")
        return img_scan
        
    # 7. 計算した変形行列を使って、学生の画像(img_scan)をマスター画像(img_template)と
    #    全く同じ枠に引き伸ばす(Warp = 射影変換)
    height, width, channels = img_template.shape
    img_aligned = cv2.warpPerspective(
        img_scan, 
        h_matrix, 
        (width, height), 
        flags=cv2.INTER_LINEAR, 
        borderMode=cv2.BORDER_CONSTANT, 
        borderValue=(255, 255, 255) # 変形して生じた余白は白で塗りつぶす
    )
    
    return img_aligned
