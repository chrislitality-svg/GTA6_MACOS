<div align="center">

<h1>MacBox GDK</h1>

<p><strong>入力の一押しから、Mac に映る一枚まで追いかける。</strong></p>

<p><a href="README.md">中文</a> · <a href="README.en.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.fr.md">Français</a> · <strong>日本語</strong> · <a href="README.ko.md">한국어</a></p>

</div>

---

コントローラーはつながっているのに、「ボタンを押してください」から先へ進めない。入力はどこで途切れたのか。MacBox GDK は、こうした疑問を開発者が自分で検証できるオープンソースの互換レイヤーです。Apple シリコン搭載 Mac で Xbox Series X|S 向けの GDK プログラムを読み込み、描画命令を Metal に変換し、入力・音声・ストレージを扱います。上流の MacBox GDK を基に、Windows 向けの実装も引き継いでいます。

```mermaid
flowchart LR
    P["GDK プログラム"] --> R["読み込み・実行 · MacBox"]
    R --> G["描画命令の変換 · Metal"]
    G --> D["Apple GPU"]
```

## 目指すもの

世代の違う Mac でも同じ画素が描かれ、シーンを何度切り替えてもメモリ使用量が安定すること。修正のたびに小さなテストを残し、次の開発者が自作の入力データやテスト用のテクスチャで結果を確かめられるようにします。

## 確認できたこと

ローカルプレイヤーのサインイン後は、接続中の入力機器からプレイヤーを取得できます。コントローラーを外してキーボード操作に戻る経路も、模擬入力で確認しました。

整数テクスチャをクリアした直後の画素値を GPU から読み戻して確認しました。Apple の移植ツールキットを使わずに実行できる描画テストは、Mac 上で全 72 件が通っています。実際の画質、フレームレート、長時間動作はタイトルごとの検証が必要です。

## 試してみる

macOS 15 以降の Apple シリコン搭載 Mac に Rosetta 2、Xcode コマンドラインツール、Homebrew を用意し、リポジトリのルートで実行します。

```sh
./setup.sh --without-toolkit
tools/macos/test-metal.sh --without-toolkit
```

### プログラムを実行する

完全な実行環境には Apple の Game Porting Toolkit も必要です。用意できたら、利用する権限のある暗号化されていない実行ファイルのパスを指定します。プログラム、ゲームデータ、キャッシュ、セーブデータはリポジトリの外に置いてください。

```sh
GPTK_DMG=/path/to/Game_Porting_Toolkit.dmg ./setup.sh
tools/macos/run.sh run --execute /path/to/title.exe
```

---

[開発ガイド (EN)](docs/runtime-guide.md) · [Mac の設定と操作 (EN)](docs/macos.md) · [アーキテクチャ (EN)](docs/architecture.md) · [開発に参加 (EN)](CONTRIBUTING.md) · [上流プロジェクト](https://github.com/0xjohnnydev/macbox-gdk) · [ライセンス · GPL-3.0-or-later](LICENSE)
