# 続きのメモ（2026-12-21 時点）

## 今の状態

- 本番サーバー（`start-jarvis.ps1`）は**止まっている**。話すときは `.\start-jarvis.ps1` で起動し、http://127.0.0.1:8080 の Talk タブへ。
- ComfyUI を同時に動かすと VRAM が足りず、会話が遅れて止まる。haru を使う間は GPU を空ける。
- 声は `voice\jarvis-ref-24k.wav`（Q8_0 ＋整えた WAV、ユーザーが聞き比べて決定）。

## 取りかかっていたこと: haru の返事が会話にならない問題

分かったこと（`tools\ab-card.ps1` と `tools\ab-script.ps1` の結果から）:

1. **今のカード（`character-card.json`）はセリフ例を丸読みする。** 「明日傘いる？」にも「自己紹介して」にも「承知しました。念のため申し上げますと、その操作は取り消しができません」で返す。persona に入れたセリフ例が決まり文句になっている。
2. 短いカードは話題には沿うが、天気をでっち上げる（「明日は曇りですが、傘をさすことはありません」）。
3. カードなしは口調も内容も崩れる。

次にやること:

1. `tools\ab-script.ps1` を最後まで回す（8セリフ × 今のカード／`cards\v2-no-examples.json`／v2＋temperature 0.5／v2＋F16）。結果は `samples\ab-script\results.md`。途中で止めたので、results.md はまだ無い。今のカードで5件回った時点で、5件とも「承知しました。念のため申し上げますと…」で始まっていた（「ただいま」だけは「こんばんは。マスター、またですか？」）。
2. 結果のいちばん良い設定を `character-card.json` と `start-jarvis.ps1` に反映する（temperature を変えるなら `--temperature` を足す）。
3. `conversation-test-script.md` の場面で、人が Talk タブで確かめる。
4. それでも会話にならなければ、設計書 Phase 1（ASR → Claude → Irodori で答えを読む）に進む。haru は相槌と受け付け担当に下げる。

## 次にやること（頭脳つき、2026-12-21 追加）

`start-agent.ps1` と `agent/` で、haru に頭脳（Qwen3.5-9B）の答えを差し込んで読ませる形を作った（README の「頭脳つきジャービス」）。まだ実機で動かしていない。

1. GitHub の Actions で `build-speech` を実行し、`bin\speech-jarvis\` に展開する。llama.cpp の Vulkan 版を `bin\llama\` に置く。
2. `.\start-agent.ps1` で起動し、タスクマネージャーで VRAM を見る（見積もり 約14GB）。haru が遅れて止まるなら `-BrainGpuLayers` を下げる。
3. 雑談で、差し込んだ答えを haru が自然に読むか聞く。読み飛ばし・言い間違い・途中で黙るなどがあれば、どの文でどうなったかを控える（司令塔のウィンドウに `say:` と出る）。
4. 検索を使ってよければ `agent\config.toml` の `[web_search] enabled = true` にして、「明日の東京の天気は？」などで試す。
5. haru が頭脳の答えの前に自分で答えをでっち上げる場合は、カードに「分からないことは調べると言う」旨を足すか、相槌だけにするカードを試す。

## 既知の小さな不具合

- `ab-script.ps1` の結果テキストに、speech の「♪ ファイル名…」の行が混ざる（文字コードの関係で除外のパターンに引っかからない）。results.md を読むときは無視してよい。
