<div align="center">

<h1>MacBox GDK</h1>

<p><strong>버튼을 누르는 순간부터 Mac 화면에 한 프레임이 뜰 때까지.</strong></p>

<p><a href="README.md">中文</a> · <a href="README.en.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.fr.md">Français</a> · <a href="README.ja.md">日本語</a> · <strong>한국어</strong></p>

</div>

---

컨트롤러를 연결했는데도 프로그램은 계속 버튼을 누르라고 합니다. 입력은 어디서 끊겼을까요? MacBox GDK는 개발자가 이런 문제를 직접 추적할 수 있게 해 주는 오픈 소스 호환 계층입니다. Apple Silicon Mac에서 Xbox Series X|S용 GDK 프로그램을 불러오고 그래픽 명령을 Metal로 변환하며 입력, 오디오, 저장 장치를 처리합니다. 원본 MacBox GDK를 바탕으로 개발하며 Windows용 실행 경로도 유지합니다.

```mermaid
flowchart LR
    P["GDK 프로그램"] --> R["로드 및 실행 · MacBox"]
    R --> G["그래픽 명령 변환 · Metal"]
    G --> D["Apple GPU"]
```

## 우리가 만들고 싶은 것

세대가 다른 Mac에서도 같은 픽셀이 그려지고, 여러 장면을 연이어 불러와도 메모리 사용량이 안정되는 환경을 목표로 합니다. 버그를 고칠 때마다 작은 테스트를 남겨 다음 개발자가 직접 만든 입력과 테스트용 텍스처로 결과를 확인할 수 있게 합니다.

## 지금까지 확인한 결과

로컬 플레이어가 로그인하면 연결된 입력 장치로 플레이어를 찾을 수 있습니다. 컨트롤러를 분리한 뒤 키보드가 입력을 이어받는 경우도 모의 입력으로 검증했습니다.

정수 텍스처를 지운 뒤 GPU에서 픽셀 값을 다시 읽어 확인했습니다. Apple의 포팅 도구 없이 실행할 수 있는 그래픽 테스트 72개가 Mac에서 모두 통과했습니다. 실제 게임의 화질과 프레임 속도, 장시간 플레이 성능은 게임별로 검증해야 합니다.

## 시작하기

macOS 15 이상을 사용하는 Apple Silicon Mac에 Rosetta 2, Xcode 명령줄 도구, Homebrew를 준비하고 저장소의 최상위 폴더에서 실행하세요.

```sh
./setup.sh --without-toolkit
tools/macos/test-metal.sh --without-toolkit
```

### 프로그램 실행

전체 실행 환경에는 Apple의 Game Porting Toolkit도 필요합니다. 준비한 뒤 사용 권한이 있는 암호화되지 않은 실행 파일의 경로를 지정하세요. 프로그램, 게임 데이터, 캐시, 저장 파일은 저장소 밖에 보관하세요.

```sh
GPTK_DMG=/path/to/Game_Porting_Toolkit.dmg ./setup.sh
tools/macos/run.sh run --execute /path/to/title.exe
```

---

[개발 안내서 (EN)](docs/runtime-guide.md) · [Mac 설정과 조작법 (EN)](docs/macos.md) · [아키텍처 (EN)](docs/architecture.md) · [기여하기 (EN)](CONTRIBUTING.md) · [원본 프로젝트](https://github.com/0xjohnnydev/macbox-gdk) · [라이선스 · GPL-3.0-or-later](LICENSE)
