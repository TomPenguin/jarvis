# 家ジャービス — Phase 0

設計: DESIGN.md（2026-12-18 初稿）の Phase 0。haru-4b ＋ Irodori ＋ ジャービスの声で、`speech serve` の Talk タブで会話が成立するかを確かめる。頭脳はまだ繋がない。

## 構成

| ファイル | 中身 |
|---|---|
| `start-jarvis.ps1` | `speech serve haru-4b:q8_0 irodori-tts-v5-mf` をカード・声つきで起動する |
| `character-card.json` | haru のキャラクターカード（character-card-draft.md の内容そのまま） |
| `voice/jarvis-ref.wav` | ジャービスの参照音声の原本（2026-12-21 に `D:\出力.wav` から配置、48kHz ステレオ約76秒） |
| `voice/jarvis-ref-24k.wav` | **実際に使う参照音声**。原本をモノラル 24kHz にし、長い無音を詰めて音量を揃えたもの（約52秒） |
| `tools/ab-talk.ps1` | 声の聞き比べ。`speech talk` で haru に先に喋らせ、声ごとの WAV を `samples/ab-<type>/` に書く |
| `tools/make-haru-voices.ps1` | haru 専用の声ファイル（`.voice.gguf`）を作る |

## 使い方

1. speech.cpp 0.20.0 はインストール済み（`%LOCALAPPDATA%\Programs\speech.cpp`、ユーザー PATH に追加済み。新しいターミナルで `speech --help`）。
2. `voice\jarvis-ref.wav` を置く。
3. 起動（初回は haru-4b Q8_0 6.62GB と Irodori 1.65GB を自動ダウンロード）:

   ```powershell
   .\start-jarvis.ps1
   ```

4. 開いたページ（http://127.0.0.1:8080）の Talk タブで、**ヘッドホンで**話す（AEC がまだないため、スピーカーだとモデルが自分の声を聞く）。

## 設計書からの変更点

- **声ファイルは WAV を直接渡す。** speech.cpp の voice file（`.voice.gguf`）はモデル専用で、別モデルのものは拒否される。Mac で作った `jarvis.voice.gguf` は haru と Irodori の片方にしか使えないため、両方に効く `jarvis-ref.wav` を `--add-voice` に渡す（起動ごとにエンコードされるだけ）。起動を速くしたくなったら、モデル別に `speech voice haru-4b voice\jarvis-ref.wav voice\jarvis-haru.voice.gguf` で作る。
- **haru-4b は `:q8_0` を明示。** カタログの既定は F16（10.56GB）なので、設計どおり Q8_0 を指定している。会話が遅れて止まる（`device` エラー）なら `-HaruType q4_k`。

## 声の決定（2026-12-21）

原本の WAV をそのまま haru-4b Q8_0 に渡すと、声が高い方へぶれて「男性が女声を出している」ように聞こえた（F0 中央値 162Hz、上位四分位 197Hz、参照音声は 150Hz）。原本を整えた `jarvis-ref-24k.wav` を Q8_0 で使う形に決めた（126Hz、ぶれは 144Hz まで）。F16 でもぶれは収まったが、VRAM を約14GB 使うため採らなかった。

- 原本を F16 に渡すと「この放送は AI にて生成しました」と喋り出した。原本に入っている注意書きの音声を拾っているとみられる。整えた版では出ていない。
- 運用上の注意: ComfyUI などが VRAM を使っていると、haru が GPU に収まらずメインメモリにあふれ、会話が1秒遅れて止まる。haru を使う間は GPU を空けておくこと。

## 確認スクリプト（character-card-draft.md より）

1. 相槌: こちらが長めに話し、途中で「うん」「そうそう」。AI が止まらず混乱しないか
2. 被せ: AI の発話中に相槌 → 止まらないか。内容のある割り込み → 止まって譲るか
3. 皮肉の頻度: 1〜2分雑談して、皮肉が毎回出て嫌味になっていないか
4. 人格の持続: 話題を2〜3回変えて、執事の形式が崩れないか
5. 声: 再現度と平板な読みの相性

カードの調整は `character-card.json` を書き換えて再起動（相槌が多すぎ／少なすぎなら `backchannel` を `low` / `high`）。
