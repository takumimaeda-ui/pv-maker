# PV Maker

![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python)
![License](https://img.shields.io/badge/license-MIT-green)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

音声ファイル・画像・歌詞（LRC）から本格的なPV（ミュージックビデオ）を自動生成する CLI ツールです。

A CLI tool that automatically generates a professional-looking music video (PV) from an audio file, images, and LRC lyrics.

---

## 特徴 / Features

- **ビート同期シーン切替** — librosa で拍を検出し、自動でシーンを切り替え
- **クロスフェードトランジション** — シーン間を滑らかにフェード
- **ケン・バーンズ効果** — 画像をゆっくりズーム＋パン
- **歌詞オーバーレイ** — LRC タイムスタンプに同期、フェードイン/アウト付き
- **カラオケモード** — 文字が流れるように色変化（`--karaoke` オプション）
- **シネマティックカラーグレーディング** — ティール＆オレンジ調の映画的フィルター
- **ビートフラッシュ** — 強拍でわずかに画面が明るくなる
- **クロスプラットフォーム** — Windows / macOS / Linux 対応

---

## クイックスタート / Quick Start

```bash
# 1. Clone
git clone https://github.com/YOUR_USERNAME/pv-maker.git
cd pv-maker

# 2. セットアップ (Mac/Linux)
bash setup.sh

# セットアップ (Windows)
setup.bat

# 3. 実行
python pv_maker.py \
  --audio  song.mp3 \
  --images ./images \
  --lyrics song.lrc \
  --output output/pv.mp4
```

> **Note:** 仮想環境を有効化してから実行してください。
> Mac/Linux: `source venv/bin/activate`  
> Windows: `venv\Scripts\activate.bat`

---

## ffmpeg のインストール

moviepy は ffmpeg に依存しています。事前にインストールしてください。

### Windows

```powershell
# winget（推奨）
winget install Gyan.FFmpeg

# または Chocolatey
choco install ffmpeg
```

手動インストールの場合は [ffmpeg.org/download.html](https://ffmpeg.org/download.html) からダウンロードし、`bin\` フォルダを PATH に追加してください。

### macOS

```bash
brew install ffmpeg
```

### Ubuntu / Debian

```bash
sudo apt update && sudo apt install ffmpeg
```

### Fedora / RHEL

```bash
sudo dnf install ffmpeg
```

インストール確認：

```bash
ffmpeg -version
```

---

## 歌詞ファイル（LRC形式）の書き方

```lrc
[ti:曲名]            ← タイトル（省略可）
[ar:アーティスト名]   ← アーティスト（省略可）

[00:05.50]夜が明ける前に
[00:09.80]君の声が聞こえた
[00:14.20]遠い空の向こうに
[01:03.00]               ← 空行：この時刻に歌詞を非表示にする
[01:05.50]誰かの笑顔のために
```

- タイムスタンプ形式：`[mm:ss.xx]`（分:秒.ミリ秒）
- エンコーディング：UTF-8（BOM なし）
- `sample/sample.lrc` にサンプルあり

CSV 形式でも入力できます（`.csv`）：

```csv
5.5,夜が明ける前に
9.8,君の声が聞こえた
14.2,遠い空の向こうに
```

---

## CLI オプション一覧

| オプション | デフォルト | 説明 |
|---|---|---|
| `--audio` | *(必須)* | 音声ファイルパス（.mp3 / .wav）|
| `--images` | *(必須)* | 画像フォルダパス（JPG/PNG）|
| `--lyrics` | なし | 歌詞ファイルパス（.lrc / .csv）省略可 |
| `--output` | `output/pv.mp4` | 出力 MP4 パス |
| `--fps` | `30` | フレームレート |
| `--resolution` | `1920x1080` | 出力解像度（例：`1280x720`）|
| `--transition` | `crossfade` | シーン切替スタイル（`crossfade` / `cut`）|
| `--crossfade-duration` | `0.5` | クロスフェード時間（秒）|
| `--scene-strategy` | `downbeat` | シーン変更タイミング（`downbeat` / `beat` / `onset`）|
| `--min-scene-duration` | `3.0` | 最小シーン長（秒）|
| `--font-size` | `72` | 歌詞フォントサイズ（px）|
| `--karaoke` | off | カラオケ風ハイライトを有効化 |
| `--no-grade` | off | カラーグレーディングを無効化 |
| `--threads` | `2` | moviepy レンダリングスレッド数 |

### 実行例

```bash
# 基本（歌詞なし）
python pv_maker.py --audio bgm.mp3 --images ./photos --output output/pv.mp4

# 歌詞あり + カラオケモード + 720p
python pv_maker.py \
  --audio song.mp3 \
  --images ./images \
  --lyrics song.lrc \
  --output output/pv.mp4 \
  --resolution 1280x720 \
  --karaoke

# ビートに合わせてシーンを細かく切替
python pv_maker.py \
  --audio song.mp3 \
  --images ./images \
  --lyrics song.lrc \
  --output output/pv.mp4 \
  --scene-strategy beat \
  --min-scene-duration 1.5
```

---

## よくあるエラーと対処法

### `ffmpeg not found` / `FileNotFoundError: ffmpeg`

ffmpeg がインストールされていないか、PATH に含まれていません。上記「ffmpeg のインストール」を参照してください。

### `No images found in: ./images`

`--images` で指定したフォルダに JPG または PNG ファイルがありません。画像ファイルを配置してください。

### `ModuleNotFoundError: No module named 'moviepy'`

仮想環境が有効化されていないか、`pip install -r requirements.txt` が未実行です。

```bash
source venv/bin/activate   # Mac/Linux
# または
venv\Scripts\activate.bat  # Windows

pip install -r requirements.txt
```

### 日本語歌詞が豆腐（□□□）になる

システムに日本語フォントが見つかりません。以下のいずれかをインストールしてください：

- **Linux**: `sudo apt install fonts-noto-cjk`
- **macOS**: Noto Sans CJK を [Google Fonts](https://fonts.google.com/noto) からダウンロード
- **Windows**: 通常はメイリオ / 游ゴシックが自動検出されます

### `UnicodeDecodeError` on LRC file

LRC ファイルを UTF-8（BOM なし）で保存してください。Windows のメモ帳で保存する場合は「UTF-8」を選択してください。

### レンダリングが非常に遅い

- `--resolution 1280x720` で解像度を下げる
- `--fps 24` でフレームレートを下げる
- `--threads 4` でスレッド数を増やす（CPU コア数に応じて）

---

## ディレクトリ構成

```
pv-maker/
├── pv_maker.py          # エントリポイント
├── src/
│   ├── audio_analysis.py  # librosa による音楽解析・拍検出
│   ├── effects.py         # ケン・バーンズ、クロスフェード、歌詞描画など
│   └── lyrics.py          # LRC / CSV 歌詞パーサー
├── sample/
│   ├── sample.lrc         # サンプル歌詞ファイル
│   └── README.md
├── requirements.txt
├── setup.sh               # Mac/Linux セットアップ
├── setup.bat              # Windows セットアップ
└── .github/
    └── ISSUE_TEMPLATE.md
```

---

## 動作環境

| 要件 | バージョン |
|---|---|
| Python | 3.10 以上 |
| ffmpeg | 4.x 以上（外部依存）|
| OS | Windows 10/11, macOS 12+, Ubuntu 20.04+ |

---

## ライセンス / License

MIT License — see [LICENSE](LICENSE)

---

## 貢献 / Contributing

バグ報告・機能提案は [Issues](https://github.com/YOUR_USERNAME/pv-maker/issues) へどうぞ。  
Pull Request も歓迎です。

Bug reports and feature requests are welcome via [Issues](https://github.com/YOUR_USERNAME/pv-maker/issues).
