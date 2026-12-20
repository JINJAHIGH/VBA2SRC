# Codex 2026 recap の水中背景調査

調査日: 2026-12-19。公式公開ソースを GitHub コネクターで取得して確認した。利用者の認証情報・会話履歴は読んでいない。

## 対象と版

対象は [PR #68050](https://github.com/openai/codex/pull/68050)「Add an animated 2026 Codex recap to the TUI」。2026-12-14 に commit `4c4bec5c32c12735445d54f3a6e9117ef55aa791` でマージされた。これは年度の利用統計を水中映像で表示する機能であり、会話要約の GenerateRecap とは別の YearRecap アクション。

[rust-v0.179.0 の ocean.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/ocean.rs) は導入 commit と全文一致した。一方 [display.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/display.rs) には文字を覆わない Overlay が追加されている。移植の参照版はこのリリースタグで固定する。

## 終幕の背景

[film.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/film.rs) の最後のカードは Farewell、長さ6秒。背景の計算は ocean.rs の `render(scene, t, progress)`。Farewell に生物を描く処理はなく、表面光、光芒、浮遊粒子、左側の文字用暗部で構成する。

- 元画像は 320×144 の RGB。Farewell の太陽係数は1。
- 深さ減衰は `ambient = exp(-y/81)`、光芒の横座標は `u=(x-188)/(73+1.14*y)`。分母が深さで広がるので上から斜めに差す光になる。
- 光芒は `max(cos(21*u + 0.47*t + sin(8*u-0.3*t)), 0)^5`。表面の複合正弦波には `exp(-y/12)` を掛けて上端だけ強くする。
- RGB は `[3+44*light, 13+113*light, 26+93*light+13*ambient]`。水中の緑青から深い紺へ変わる。
- 固定 seed 61317 の LCG (`1664525*seed+1013904223`, uint32 wrap) で138粒子を再現可能に配置する。円形 glow の重みは半径内の `(1-d)^2`。
- 最後に左190画素を段階的に暗くする。文字の読みやすさのための処理で、水面の模様そのものとは別。

以上の式・定数は [ocean.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/ocean.rs) に対応する。再現には背景全体をこれらの式で描き、独自の海面線や大きな波形を加えない。

## 端末への表示と点滅対策

[display.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/display.rs) は画像対応端末では PNG、通常端末では各セルを2×2に分けた Unicode quadrant を使う。4色を面積平均で求め、7種類の二色分割を比較して `2*dr²+3*dg²+db²` の誤差が最小の文字を選ぶ。文字配列は空白、四分角、半角ブロック、全角ブロックの16種類。元画像の1画素は横3:縦4で表示する設計。

同ファイルの Overlay は文字が占有する列を記録し、背景更新時にそこをカーソル移動で飛ばす。同期描画非対応の遅い端末でも文字を背景で消さないための対策。VBA側の固定ラベル保護にも対応する。

viewport の縦横比は `(320*3)/(144*4)=5/3`、標準セルの横/縦比は0.5。プレイヤーは端末の最下行を操作ヒントに残す。Overlay の行・列は1始まり、占有列は開始を含み終端を含まない範囲。各行の範囲開始で範囲長だけカーソルを右へ進める。

[player.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/player.rs) は場面間を0.72秒で混ぜ、終幕後に6秒かけて動きを減速させる。ロゴは背景画像と独立し、[display.rs の Blossom](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/display.rs) で0.72秒後から2秒の smoothstep でフェードインする。VBAのロゴを保持したまま背景だけ移植できる。

再生時の描画 tick は `floor(time*15)` で約15fps。ocean に渡る時刻は場面の先頭からの経過秒 `time-card.start`。アニメーション無効時は場面の中間時刻。終幕後の6秒は追加時刻 `elapsed*(1-0.5*elapsed/6)` が加算されるため、Farewell の背景は時刻6秒から9秒まで進んで静止する。単体ループはこの停止処理を用途に合わせて変更できる。

## 独立実行と検証

公開入口として確認できたのは起動時の案内と `/usage` からの再生。[mod.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/mod.rs) と [player.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/player.rs) の再生は ChatWidget、Tui、履歴集計に結びつくため、調査したファイルには認証・履歴なしの standalone CLI フックは見つからなかった。

一方 `ocean::render` は場面と時刻から RGB を返す独立した計算であり、公式の [recap_tests.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/recap/recap_tests.rs) も直接呼び出している。したがって Farewell 部分を小さな比較用レンダラーに切り出し、固定時刻の画像を移植版と比べる方法が適している。このノート作成では Codex 本体の再生は実行していない。

## VBA2SRC 1.49.5 への反映と検証

`vba2src_app/assets/launcher.ps1` のC#描画部に、Farewell全体と通常端末向けquadrant変換を移植した。独自の水面・光芒・粒子処理は置き換えた。元の停止処理は起動待ち用途に合わせて継続再生とし、ロゴ形状・案内文・EXE起動完了通知はVBA2SRC用を使う。端末セルの横/縦比は元の既定値0.5を使う。文字と同一内容のセルを更新から除外して、ちらつきと転送量を抑える。

添付動画（6.76秒）の0〜4秒を再確認し、水面・光芒・暗部・粒子の構成を照合した。公式の式から独立に作成した倍精度の比較用実装と、移植版の0、0.5、1.5、3、12、32秒の320×144 RGBを比較し、各時刻で99.98%以上のチャンネル値が一致した。差は最大1/255で、単精度と倍精度の丸めによる範囲だった。これは公式Rustバイナリとのビット単位一致を測定したものではない。

58×16から220×90まで4種類の端末サイズを検証。12秒分の差分描画59回で案内文字の領域が上書きされないこと、同じ時刻なら描画出力が空になることを確認した。32秒間のプロセス生成待ちを挿入した実行では456フレームを描画し、起動完了通知を受けた33.45秒時点で終了した。通常の起動完了通知による早期終了も確認した。

## 配布時の表記

公式 [LICENSE](https://github.com/openai/codex/blob/rust-v0.179.0/LICENSE) は Apache-2.0、[NOTICE](https://github.com/openai/codex/blob/rust-v0.179.0/NOTICE) は OpenAI Codex / Copyright 2025 OpenAI と Ratatui 由来の告知を含む。同タグから取得した全文は [LICENSE.txt](licenses/codex-2026-recap/LICENSE.txt) と [NOTICE.txt](licenses/codex-2026-recap/NOTICE.txt) に保存した。

[Apache License 2.0 第4条](https://www.apache.org/licenses/LICENSE-2.0) に従い、移植コードを配布する際はライセンス全文、関係する著作権・帰属表記、変更した旨を同梱する。1.49.8からはコードの読みやすさのため、これらを `vba2src_app/assets/launcher-notices.txt` にまとめ、ビルド・リリース時に `VBA2SRC_START.NOTICE.txt` としてCMDと同じフォルダへ配置する。CMDには変更済みである旨と同梱文書の参照だけを残す。変更内容には参照タグ、元ファイル、RustからC#への移植、VBAのロゴ・文字・実行制御への変更を記載している。アニメーション自体は引き続きCMD内に収録し、文書の読込みは起動処理に必要ない。
