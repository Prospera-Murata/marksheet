import json
import numpy as np

# ---------------------------------------------------------
# OMR（光学式マーク認識）用 座標定義ジェネレーター
# 
# 【概要】
# Master.pdf のレイアウトが変わった際、手作業で800個近くの丸の座標を
# 入力するのは不可能なため、このスクリプトがループ処理で数学的に
# すべての座標（40x40pxの四角形）を生成し、JSONファイルに書き出します。
# 
# 他言語（例：JavaやC#）でいうところの「List<BoundingBox> 等のオブジェクトリストを作成し、
# 最後にJSONファイルとして Serialize(直列化・保存) する」役割を担うプログラムです。
# ---------------------------------------------------------

# bubbles: すべての判定ボックスの座標を格納するリスト (Javaの ArrayList<int[]> に相当)
# 各要素は [x, y, width, height] の4つの整数を持つ配列です。
bubbles = []

# layout: 問題と学籍番号をグループ化して管理する辞書 (Javaの HashMap<String, Object> に相当)
layout = {"version": "5.0", "sections": []}

def add_bubble(x, y, w=40, h=40):
    """
    指定された(x, y)座標に判定用の四角形(幅w, 高さh)を追加し、
    その四角形のインデックス（リストの何番目に追加されたか）を返します。
    """
    bubbles.append([int(x), int(y), int(w), int(h)])
    return len(bubbles) - 1

# =========================================================
# カスタマイズ・エリア（他校対応時など、行のスタート位置が変わったらここを測って書き換える）
# =========================================================
# ※座標はすべて 300 DPI の解像度に変換されたPDFを前提としたピクセルサイズです。

# col1_x_start: 左側の列（第1列）のマーク「0」の中心X座標
col1_x_start = 901.0
# col2_x_start: 右側の列（第2列）のマーク「0」の中心X座標
col2_x_start = 1537.0
# x_step: 隣のマーク（0と1など）までのX軸の距離（間隔）
x_step = 53.0

# y_blocks_centers: 問題ブロックごとのY座標のリスト
# np.linspace(start, stop, num) は、指定した範囲を num 等分する配列を作ります。
# 他言語のイメージ: double[] y_coords = new double[10]; for(...) { y_coords[i] = start + step * i; } と同じ処理です。
y_blocks_centers = [
    np.linspace(585, 1055, 10),   # ブロック0: 第1群（Q1〜Q10など, 10行分）
    np.linspace(1159, 1629, 10),  # ブロック1: 第2群（Q11〜Q20など, 10行分）
    np.linspace(1733, 2203, 10),  # ブロック2: 第3群（Q21〜Q30など, 10行分）
    np.linspace(2307, 2777, 10)   # ブロック3: 第4群（Q31〜Q40など, 10行分）
]

# q_indices: 問題ごとのマークのインデックスを保持する二次元リスト (Javaの List<List<Integer>>)
q_indices = []

def generate_block(col_center_x, block_indices):
    """
    指定された列(X軸)とブロック(Y軸)に基づいて、10行×10列のマーク群を生成します。
    """
    block_q = []
    # 他言語における foreach文: for(int b_idx : block_indices)
    for b_idx in block_indices:
        for center_y in y_blocks_centers[b_idx]:
            row_indices = []
            for opt in range(10): # 選択肢 0〜9 の10個分ループ
                cx = col_center_x + opt * x_step
                # 中心座標から -20 することで、40x40ピクセルの四角形の「左上のX,Y座標」を算出しています。
                idx = add_bubble(cx - 20, center_y - 20, 40, 40)
                row_indices.append(idx)
            block_q.append(row_indices)
    return block_q

# =========================================================
# 問題順序の定義（段組みルール）
# =========================================================
# Q1〜Q80まで順番に、どの列・どのブロックを読むかを指定します。
# もし他校のPDFが「縦に1〜20まで進んでから右列の21〜40に行く」形式なら、この追加順序を書き換えます。
# 現在は「左(10問)→右(10問)」とZ型に進む仕様です。
q_indices.extend(generate_block(col1_x_start, [0]))  # Q1-10 (左列・ブロック0)
q_indices.extend(generate_block(col2_x_start, [0]))  # Q11-20 (右列・ブロック0)
q_indices.extend(generate_block(col1_x_start, [1]))  # Q21-30 (左列・ブロック1)
q_indices.extend(generate_block(col2_x_start, [1]))  # Q31-40 (右列・ブロック1)
q_indices.extend(generate_block(col1_x_start, [2]))  # Q41-50 (左列・ブロック2)
q_indices.extend(generate_block(col2_x_start, [2]))  # Q51-60 (右列・ブロック2)
q_indices.extend(generate_block(col1_x_start, [3]))  # Q61-70 (左列・ブロック3)
q_indices.extend(generate_block(col2_x_start, [3]))  # Q71-80 (右列・ブロック3)

# 構築した80問分のインデックス情報をlayout辞書に追加
layout["sections"].append({
    "type": "questions",
    "name": "Questions",
    "indices": q_indices
})

# =========================================================
# 学籍番号ブロックの生成
# =========================================================
id_indices = []
for c in range(6): # 学籍番号は6桁（6列）
    col_idx = []
    # 学籍番号の列スタート位置はX=422ピクセル
    col_center_x = 422.0 + c * x_step
    for r in range(10): # 各桁ごとに0〜9の10行
        # ★特殊ルール: 学籍番号の3列目（配列インデックスは"2"）のみ、B（0行目）とX（1行目）の2マークしか存在しない
        # もし2行目以降(数値2〜9の部分)を読もうとした時は、continueで処理をスキップ(無視)する
        if c == 2 and r > 1:
            continue
            
        center_y = y_blocks_centers[0][r] # Y軸は問題ブロックのブロック0と同じ高さを流用
        idx = add_bubble(col_center_x - 20, center_y - 20, 40, 40)
        col_idx.append(idx)
    id_indices.append(col_idx)

layout["sections"].append({
    "type": "student_id",
    "name": "Student ID",
    "indices": id_indices
})

# =========================================================
# データのファイル出力処理 (JSONへの Serialization)
# =========================================================
# with open(...) as f: は、Javaの try-with-resources (try(FileWriter fw = new ...)) と同義で
# 処理が終わったら自動的にファイルを close してくれます。
with open("master_layout.json", "w") as f:
    json.dump(bubbles, f) # bubblesリストをJSON形式に変換してファイル書き込み

with open("layout_config.json", "w", encoding="utf-8") as f:
    json.dump(layout, f, indent=2) # indent=2は整形出力(Pretty Print)の指定

print(f"Generated {len(bubbles)} bubbles across {len(q_indices)} questions.")
