# Marksheet Grader (マークシート自動採点システム)

Python（Flask + OpenCV）を用いたマークシート自動採点Webアプリケーションです。

## 概要

このシステムは、スキャンしたマークシート画像から自動的にマーク箇所を検出し、模範解答と照らし合わせて採点を行うシステムです。

### 主な機能
- **模範解答の登録:** 基準となるマスター画像に記入済みの模範解答をアップロードし、正解データを記憶させます。
- **自動採点:** 複数の生徒のマークシート画像を一括でアップロードし、自動で採点・丸付け結果の画像（ビジュアルフィードバック）を出力します。
- **配布用パッケージ化:** PyInstallerを使用して、Python環境がないPCでも実行できる単一の実行ファイル（`.exe`）として書き出すことが可能です。非IT職員向けの配布に最適化されています。

## 技術スタック
- **バックエンド:** Python 3, Flask
- **画像処理エンジン:** OpenCV (`cv2`), NumPy
- **フロントエンド:** HTML, CSS, Vanilla JavaScript

## 重要なファイルと役割
- `app.py`: Webサーバー（Flask）およびメインのAPIルーティング処理
- `grade.py` / `analyze_master.py`: OMR（Optical Mark Recognition）による画像解析・採点ロジック
- `master_layout.json`: マークシートの設問ごとの座標データ定義
- `layout_config.json`: 読み取りしきい値やグリッド間隔などの採点設定
- `Master.pdf`: 基準となる白紙のマスター画像
- `app.spec`: PyInstaller用のビルド設定ファイル
- `templates/` / `static/`: 画面UIのテンプレートと静的ファイル群

## 開発環境での起動方法

1. Python 3系の環境と、必要なパッケージ（Flask, opencv-python, numpy等）をインストールします。
2. コマンドラインでアプリケーションを起動します。
   ```bash
   python app.py
   ```
3. ブラウザが自動的に立ち上がり、`http://127.0.0.1:5000/` にアクセスできるようになります。

## 他校展開・非IT職員向けのパッケージ化（ビルド）

PyInstallerを使用して、Python環境が不要な実行ファイル化（`.exe`）することができます。

1. コマンドラインでビルドを実行します。
   ```bash
   pyinstaller app.spec
   ```
2. `dist/` フォルダ内に生成された `app.exe` を取り出します。
3. **【重要】配布時の注意:** 
   `app.exe` は起動時に外部の設定ファイルを参照します。そのため、exe単体ではなく**必ず以下の3つの設定ファイルを同じフォルダに同梱**してZIP等で配布してください。
   - `master_layout.json`
   - `layout_config.json`
   - `Master.pdf`
