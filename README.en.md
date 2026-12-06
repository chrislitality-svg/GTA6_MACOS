<div align="center">

<h1>MacBox GDK</h1>

<p><strong>Give developers the tools to follow a frame all the way to the Mac display.</strong></p>

<p><a href="README.md">中文</a> · <strong>English</strong> · <a href="README.ru.md">Русский</a> · <a href="README.fr.md">Français</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></p>

</div>

---

A controller is connected, yet the program still says “Press a button.” Where did the input go? MacBox GDK is an open-source compatibility layer built to make questions like this answerable. On Apple silicon it loads Xbox Series X|S GDK programs, translates graphics work to Metal, and provides input, audio and storage. This fork builds on upstream MacBox GDK and retains its Windows path.

```mermaid
flowchart LR
    P["GDK program"] --> R["Load & execute · MacBox"]
    R --> G["Graphics translation · Metal"]
    G --> D["Apple GPU"]
```

## Where we want to go

We want the same program to draw consistent pixels across generations of Macs and memory use to settle as it streams from scene to scene. Every bug we fix should leave behind a small test that another developer can run with their own input and a synthetic texture.

## Verified so far

After local sign-in, a connected input device resolves to the player. Synthetic input tests cover a controller disconnecting and the keyboard taking over.

We read integer textures back from the GPU to check the values after a clear. All 72 graphics tests in the toolkit-free suite passed on a Mac. Visual quality, frame rate and long-session behaviour still need measurements for each title.

## Start here

On an Apple silicon Mac with macOS 15 or later, install Rosetta 2, Xcode Command Line Tools and Homebrew. From the repository root, run:

```sh
./setup.sh --without-toolkit
tools/macos/test-metal.sh --without-toolkit
```

### Run a program

The full runtime also requires Apple’s Game Porting Toolkit. With the toolkit available, run the following commands with an unencrypted executable you are authorized to use. Keep programs, game data, caches and saves outside the repository.

```sh
GPTK_DMG=/path/to/Game_Porting_Toolkit.dmg ./setup.sh
tools/macos/run.sh run --execute /path/to/title.exe
```

---

[Developer guide (EN)](docs/runtime-guide.md) · [Mac setup & controls (EN)](docs/macos.md) · [Architecture (EN)](docs/architecture.md) · [Contribute (EN)](CONTRIBUTING.md) · [Upstream](https://github.com/0xjohnnydev/macbox-gdk) · [License · GPL-3.0-or-later](LICENSE)
