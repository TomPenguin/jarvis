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

## 頭脳つきジャービス（start-agent.ps1）

haru が声と受け答えの間（ま）を受け持ち、別の言語モデル（頭脳）が答えの中身を考える。頭脳の答えを haru に差し込んで、ジャービスの声で読ませる。頭脳は道具（今はウェブ検索だけ）を使える。

```
マイク ─┬─> speech serve /v1/dialogue（haru-4b）──> ヘッドホン
        └─> speech serve /v1/realtime（haas-ja-v1.5）──> 文字起こし
                                                          │
            司令塔（agent/）<─────────────────────────────┘
              │  直近の会話と一緒に頭脳へ
              v
            llama-server（Qwen3.5-9B）──（必要なら）ウェブ検索
              │  答えを一文ずつ
              └──> /v1/dialogue に {"type":"say"} ──> haru が自分の声と間で読む
```

### 用意するもの（Windows）

1. **差し込みに対応した speech.cpp**: GitHub の Actions タブで `build-speech` を実行し（Run workflow）、できた `speech-jarvis-windows-x64-vulkan` を `bin\speech-jarvis\` に展開する。中身は `speech.exe` と DLL。インストール済みの speech.cpp 0.20.0 はそのまま残してよい（`start-jarvis.ps1` は今までどおりそちらを使う）。
2. **llama.cpp**: https://github.com/ggml-org/llama.cpp/releases から Windows の Vulkan 版（`llama-…-bin-win-vulkan-x64.zip`）を取り、`bin\llama\` に展開する。
3. **頭脳のモデル**: Qwen3.5-9B の Q4_K_M（5.68GB、https://huggingface.co/unsloth/Qwen3.5-9B-GGUF ）。`models\` に `Qwen3.5-9B-Q4_K_M.gguf` を置くか、置かなければ初回起動時に llama-server が自動で取ってくる。
4. **Python 3.11 以上**（`py` コマンドが使えること）。初回起動時に `agent\.venv` を作って必要なものを入れる。
5. haru-4b、haas-ja-v1.5、silero-vad は初回起動時に speech が自動でダウンロードする。

### 起動

```powershell
.\start-agent.ps1
```

speech serve と llama-server が別ウィンドウで立ち上がり、このウィンドウで司令塔が動く。**ヘッドホンで**話す。Ctrl+C で全部止まる。

- 設定は `agent\config.toml` ひとつ。頭脳への指示（`system_prompt`）、相槌として無視する言葉、会話を覚えておく長さなど。
- **ウェブ検索は最初は切ってある。** 使うときは `agent\config.toml` の `[web_search]` で `enabled = true` にする。検索語だけが DuckDuckGo に送られる。会話の音声や文字起こしの全文は外に出ない。
- 頭脳が道具を使い始めると、haru に先に「少々お待ちください。お調べします。」と言わせる（`tool_filler`）。

### VRAM の目安（16GB）

| 使うもの | 目安 |
|---|---|
| haru-4b Q8_0（重み 6.62GB、600秒分の会話の記憶、計算用） | 約 8.4GB |
| haas-ja-v1.5 Q8_0（0.68GB と計算用）、silero-vad | 約 1GB |
| Qwen3.5-9B Q4_K_M（32層のうち 24層を GPU、文脈 8192） | 約 4.8GB |
| 合計 | 約 14.2GB |

- 残り約 2GB は Windows の画面などの分。ComfyUI などは止めておく。
- 余裕があれば `.\start-agent.ps1 -BrainGpuLayers 99` で頭脳を全部 GPU に載せると速くなる（合計 約 15.8GB でぎりぎり）。haru の返事が遅れて止まるようなら数を下げる。
- 上の数字は計算上の見積もりで、まだ実機で測っていない。タスクマネージャーの「専用 GPU メモリ」で確かめる。

### 確かめていないこと

- 差し込んだ文を haru がどれくらい自然に読むか。haru は自分で考えた言葉を話すよう学習していて、外から渡した文を読む学習はしていない。
- haru と haas と頭脳を同時に GPU で動かしたときに、haru の 133ms ごとの計算が間に合うか。
