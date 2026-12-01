# BandStudio

**Prépare ta partie avant la répétition.** Importe un enregistrement, écoute la basse seule pour apprendre sa ligne, puis coupe-la pour jouer avec le reste du groupe. BandStudio rassemble les pistes séparées, le métronome, les paroles et la grille d’accords dans un éditeur local pour Mac et Windows.

**BandStudio est disponible en français et en anglais sur Mac et Windows.**

[Site officiel](https://herve8940.github.io/BandStudio/) · [Télécharger pour Windows](https://github.com/herve8940/BandStudio/releases/latest/download/BandStudio-Setup.exe) · [Guide macOS](docs/BANDSTUDIO.md#macos) · [English](README.en.md)

![L’éditeur de BandStudio avec un projet de démonstration, les pistes et les passages à réécouter](site/assets/editor-review.jpg)

## Installer BandStudio

| Ton ordinateur | Téléchargement | Premier geste |
| --- | --- | --- |
| **Windows 11 x64** | [BandStudio-Setup.exe](https://github.com/herve8940/BandStudio/releases/latest/download/BandStudio-Setup.exe) | Ouvre le fichier EXE. |
| **Mac Apple Silicon** | [BandStudio-Complet-macOS-arm64.dmg](https://github.com/herve8940/BandStudio/releases/latest/download/BandStudio-Complet-macOS-arm64.dmg) | Ouvre le DMG, puis double-clique sur **Installer BandStudio**. |
| **Mac Intel** | [BandStudio-Complet-macOS-x64.dmg](https://github.com/herve8940/BandStudio/releases/latest/download/BandStudio-Complet-macOS-x64.dmg) | Ouvre le DMG Intel, puis double-clique sur **Installer BandStudio**. |

Sur Mac, ouvre **menu Apple  → À propos de ce Mac**. Si la ligne **Puce** indique Apple M1, M2 ou une autre puce de la série M, prends **Mac Apple Silicon**. Si la ligne **Processeur** indique Intel, prends **Mac Intel**. Les deux DMG complets demandent macOS 15 ou ultérieur.

**Première installation.** Connecte-toi à Internet, lis les licences des modèles, puis clique sur **Accepter et installer**. L’assistant prépare chaque moteur et le vérifie. À la fin, choisis **Ouvrir BandStudio**.

**Tu as déjà BandStudio ?** Ouvre **Réglages → Vérifier maintenant**. Après le téléchargement de la mise à jour, quitte et rouvre l’application. Choisis **Réglages → Installer tous les moteurs**. L’assistant vérifie les moteurs présents et conserve tes morceaux. En cas de coupure, ouvre **Journal**, puis **Reprendre**. La version et la révision figurent en bas à droite.

**BandStudio 1.1.1** réunit l’installation des moteurs dans un seul assistant. [Notes de version](docs/RELEASE_2026-12-01.md)

**Déjà disponible depuis le 27 novembre · Zoom et boucles A–B**

Zoome sur un refrain, puis fais glisser le cadre de la vue d’ensemble pour examiner le couplet suivant pendant que la musique continue. **Revenir à la lecture** te ramène à ce que tu entends, au même niveau de zoom.

Dans **Explorer**, rejoins une mesure ou une section, place les points A et B autour d’un passage, puis écoute-le en boucle. Sur Mac, tu peux aussi recaler la grille ou écouter la transition avant de créer une variante avec un refrain en plus ou en moins. L’original reste dans ta bibliothèque. [Notes de version](docs/RELEASE_2026-11-27.md) · [Historique](CHANGELOG.md)

## Préparer ton premier morceau

Pour choisir la langue de l’application, ouvre **Réglages → Langue de l’interface**, choisis **Français** ou **English**, puis quitte et rouvre BandStudio.

1. Dans **Mes morceaux**, importe ton fichier audio. Laisse **Préparer automatiquement après l’import** activé pour utiliser les moteurs installés. Pour plusieurs fichiers, ouvre **Préparer une série** et démarre la file.
2. Dans **Éditeur du morceau**, isole une piste, boucle une section ou ralentis la lecture. Réécoute les passages signalés avant de corriger un repère, une parole ou un accord.
3. Ouvre **Fiche morceau** pour exporter un PDF avec les accords et les paroles par mesure. Dans **Projet REAPER**, exporte les pistes et leurs médias pour poursuivre le travail dans REAPER.

[Guide illustré de l’import à REAPER](https://herve8940.github.io/BandStudio/tutoriel.html) · [Guide de la fiche PDF](https://herve8940.github.io/BandStudio/fiche-morceau.html) · [Manuel complet](docs/BANDSTUDIO.md)

## Pendant la répétition

- **Écoute**. Règle le volume, le panoramique, la vitesse et la transposition. Isole ta partie ou joue avec les autres pistes. Les instruments disponibles dépendent du modèle installé.
- **Boucle à l’oreille**. Ouvre **Explorer**, lance la lecture, appuie sur **I** au début du passage et sur **O** à la fin, puis clique sur **Boucler A–B**.
- **Repères**. Ajuste le tempo, les sections, le métronome et le décompte. Compare les grilles d’accords, choisis ton capo et cale les paroles sur le chant.
- **Exports**. Récupère le mix, les pistes séparées, les paroles LRC/SRT, le MIDI de batterie, la fiche PDF ou le projet REAPER. Les pistes audio exportées individuellement gardent leur vitesse et leur hauteur d’origine.

Les calculs audio s’exécutent sur ton ordinateur. Les recherches de paroles, d’accords et de pochettes utilisent Internet. La qualité des propositions dépend de l’enregistrement et des moteurs installés. [Fonctions et limites](docs/BANDSTUDIO.md#traitement-du-morceau)

## Aide et contribution

BandStudio et BandPilot partagent la même page de soutien. [Offrir un café sur Ko-fi](https://ko-fi.com/bandpilot)

Pour une question de musicien, rejoins le [Discord BandStudio](https://discord.gg/5UnQPdMUpR). Pour un problème reproductible, indique ton système et les étapes suivies. Dans **Aide & Discord**, tu peux relire un diagnostic avant de le partager. [Assistance](SUPPORT.md) · [Signaler un bug](https://github.com/herve8940/BandStudio/issues/new/choose)

Le code est sous [licence MIT](LICENSE). Les moteurs et modèles ont leurs propres licences, dont certaines limitent l’usage commercial. [Crédits et licences des composants](THIRD_PARTY_NOTICES.md) · [Contribuer et lancer les tests](CONTRIBUTING.md) · [Sécurité](SECURITY.md) · [Code de conduite](CODE_OF_CONDUCT.md)

Pour les balances et les retours de scène du groupe, voir [BandPilot](https://herve8940.github.io/BandPilot/). Les scripts REAPER historiques sont documentés dans le [manuel ReaCue](README_REACUE.md).
