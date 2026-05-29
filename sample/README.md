# sample/ フォルダの使い方

このフォルダには動作確認用のサンプルファイルが入っています。

## ファイル

| ファイル | 説明 |
|---|---|
| `sample.lrc` | LRC形式の歌詞サンプル（日本語）|

## 実際に動かすには

音声ファイルと画像を用意してください。

```bash
# images/ フォルダに JPG/PNG を数枚置く
mkdir images
# （画像をコピーして images/ に入れる）

python pv_maker.py \
  --audio  your_song.mp3 \
  --images ./images \
  --lyrics ./sample/sample.lrc \
  --output ./output/test_pv.mp4
```

## LRC形式の書き方

```
[ti:曲名]          ← タイトル（省略可）
[ar:アーティスト]   ← アーティスト名（省略可）

[00:05.50]歌詞テキスト
[00:10.00]次の行
[01:23.45]最後の歌詞
```

- `[mm:ss.xx]` 形式（分:秒.ミリ秒）
- 空行（`[00:23.00]` だけの行）で歌詞を消せます
- BOM なし UTF-8 で保存してください
