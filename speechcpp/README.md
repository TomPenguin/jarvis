# speech.cpp の差し込みパッチ

`haru-say.patch` は speech.cpp **v0.20.0**（`f1e4765`、`PIN` に記載）に当てる。会話中の Haru に、ほかのプログラムから言わせたい文を渡せるようにする。

- `/v1/dialogue` の WebSocket に送る: `{"type":"say","text":"…","mode":"append"}`（`"replace"` で、まだ言っていない分を差し替え）と `{"type":"say_cancel"}`
- 返ってくる: 差し込んだ文字の `{"type":"text","text":"…","forced":true}`、言い終えたときの `{"type":"said"}`
- C API: `speech_dialogue_say()`、`speech_dialogue_say_cancel()`、`speech_dialogue_frame_forced()`、`speech_dialogue_say_pending()`

Haru が言葉を出すフレームでだけ、差し込んだ文の次のトークンに置き換える。間（PAD）は Haru のまま。Haru が黙っているときは、3フレーム（約0.4秒）以内に話し始めさせる。

ビルドは GitHub Actions の `build-speech`（手動実行、または `speechcpp/` を変えたとき）。できた `speech-jarvis-windows-x64-vulkan` を `bin\speech-jarvis\` に展開する。

手元で確かめる（Linux、CPU）:

```sh
git clone https://github.com/nyosegawa/speech.cpp && cd speech.cpp && git checkout v0.20.0
git submodule update --init --depth 1 ggml
git apply ../jarvis/speechcpp/haru-say.patch
cmake -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j
./build/haru-say-check
```
