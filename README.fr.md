<div align="center">

<h1>MacBox GDK</h1>

<p><strong>Suivre chaque image jusqu’à l’écran du Mac.</strong></p>

<p><a href="README.md">中文</a> · <a href="README.en.md">English</a> · <a href="README.ru.md">Русский</a> · <strong>Français</strong> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></p>

</div>

---

La manette est connectée, mais le programme attend toujours qu’on appuie sur un bouton. Où le signal s’est-il perdu ? MacBox GDK est une couche de compatibilité libre qui permet d’examiner ce genre de problème. Sur un Mac à puce Apple, elle charge les programmes GDK pour Xbox Series X|S, traduit leurs commandes graphiques pour Metal et prend en charge les entrées, le son et le stockage. Cette version s’appuie sur le projet MacBox GDK et conserve sa prise en charge de Windows.

```mermaid
flowchart LR
    P["Programme GDK"] --> R["Chargement et exécution · MacBox"]
    R --> G["Traduction graphique · Metal"]
    G --> D["GPU Apple"]
```

## Notre ambition

Obtenir les mêmes pixels sur plusieurs générations de Mac et stabiliser la consommation de mémoire au fil des changements de scène. Chaque correction doit laisser un petit test qu’un autre développeur pourra rejouer avec ses propres données et une texture synthétique.

## Ce que nous avons vérifié

Après la connexion du joueur local, le programme peut retrouver ce joueur à partir du périphérique actif. Des tests simulent le débranchement de la manette et le passage au clavier.

Après un effacement, nous avons relu sur le GPU les valeurs des pixels de textures entières. Les 72 tests graphiques exécutables sans la boîte à outils d’Apple ont réussi sur Mac. Le rendu, la cadence et la stabilité sur de longues sessions restent à mesurer jeu par jeu.

## Premiers pas

Sur un Mac à puce Apple équipé de macOS 15 ou ultérieur, installez Rosetta 2, les outils en ligne de commande de Xcode et Homebrew. Depuis la racine du dépôt, lancez :

```sh
./setup.sh --without-toolkit
tools/macos/test-metal.sh --without-toolkit
```

### Lancer un programme

L’environnement complet nécessite aussi le Game Porting Toolkit d’Apple. Une fois celui-ci disponible, indiquez le chemin d’un exécutable non chiffré que vous avez le droit d’utiliser. Conservez programmes, données de jeu, caches et sauvegardes en dehors du dépôt.

```sh
GPTK_DMG=/path/to/Game_Porting_Toolkit.dmg ./setup.sh
tools/macos/run.sh run --execute /path/to/title.exe
```

---

[Guide de développement (EN)](docs/runtime-guide.md) · [Configuration du Mac et commandes (EN)](docs/macos.md) · [Architecture (EN)](docs/architecture.md) · [Contribuer (EN)](CONTRIBUTING.md) · [Projet amont](https://github.com/0xjohnnydev/macbox-gdk) · [Licence · GPL-3.0-or-later](LICENSE)
