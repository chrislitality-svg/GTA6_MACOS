<div align="center">

<h1>MacBox GDK</h1>

<p><strong>让主机游戏开发者在 Mac 上也能追到每一帧。</strong></p>

<p><strong>中文</strong> · <a href="README.en.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.fr.md">Français</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></p>

</div>

---

我们从一个具体的问题出发：当手柄已经连上、画面却停在「按键开始」，开发者能否沿着一次按键，找到它在哪一步丢了？MacBox GDK 是为这种追问而建的开源兼容层。它在 Apple 芯片 Mac 上加载 Xbox Series X|S 的 GDK 程序，把图形工作交给 Metal，也接管输入、声音和存储。项目源自上游 MacBox GDK，并结合 Apple Silicon 实测性能与稳定性优化，同时保留 Windows 路径。

```mermaid
flowchart LR
    P["GDK 程序"] --> R["加载与运行 · MacBox"]
    R --> G["图形转换 · Metal"]
    G --> D["Apple 显卡"]
```

## 我们要走多远

让同一段程序在不同代的 Mac 上画出一致的像素，让连续穿过多个场景时的内存占用趋于稳定，让每一个已经修过的问题都能用一个小测试重现。我们希望开发者只用自己写的几行输入和一块测试纹理，就能验证下一次改动。

## 已经验证

本地玩家登录后，输入设备查询能返回对应玩家。手柄断开、键盘接替的过程已通过模拟输入验证。

整数纹理清除后的像素值已在 Mac 上读回核对。无需苹果移植工具包的 73 项图形测试已通过。具体游戏的画面、帧率和长时间游玩表现仍需逐项实测。

## 从这里开始

在装有 macOS 15 或更高版本的 Apple 芯片 Mac 上准备好 Rosetta 2、Xcode 命令行工具和 Homebrew。在仓库根目录执行：

```sh
./setup.sh --without-toolkit
tools/macos/test-metal.sh --without-toolkit
```

### 要运行程序

完整运行环境还需要苹果的 Game Porting Toolkit。准备好工具包后执行下列命令，把示例路径换成你有权使用的未加密程序，并将程序、游戏数据、缓存和存档放在仓库外：

```sh
GPTK_DMG=/path/to/Game_Porting_Toolkit.dmg ./setup.sh
MACBOX_GPU=metal \
MACBOX_METAL_RETINA=0 \
MACBOX_METAL_RT_COMPRESS=1 \
MACBOX_WINDOW_MAX=1280x720 \
MACBOX_METAL_MAX_TEX_DIM=256 \
  tools/macos/run.sh run --execute /path/to/title.exe
```

---

[开发手册 (EN)](docs/runtime-guide.md) · [Mac 设置与手柄 (EN)](docs/macos.md) · [架构 (EN)](docs/architecture.md) · [参与开发 (EN)](CONTRIBUTING.md) · [上游项目](https://github.com/0xjohnnydev/macbox-gdk) · [许可 · GPL-3.0-or-later](LICENSE)
