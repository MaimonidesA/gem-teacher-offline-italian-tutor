# Lire et écouter en anglais avec Parliamo

Sur **Android 10 ou plus récent**, les menus sont en français. Vous pouvez commencer avec le téléphone seul, sans compte ni ordinateur.

## 1. Installer l’application

[**Télécharger Parliamo Reader pour Android**](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/raw/refs/heads/main/resources/reader/Parliamo-Reader.apk)

Ouvrez **Parliamo-Reader.apk** dans **Téléchargements**, puis touchez **Installer** ou **Mettre à jour**. Si WhatsApp bloque le téléchargement, ouvrez ce guide dans votre navigateur.

Android peut demander l’autorisation d’installer une application hors du Play Store. Vérifiez que le téléchargement vient de ce dépôt GitHub. Si vous choisissez de continuer, autorisez uniquement ce navigateur pour cette installation, puis retirez l’autorisation. Gardez Play Protect activé.

## 2. Choisir un livre et écouter

- **Harry Potter and the Methods of Rationality**. Ouvrez Parliamo Reader, choisissez **English** et touchez **Télécharger les 6 tomes · 1,7 Mo**. Le premier chapitre s’ouvre. Touchez **▶ Écouter**.
- **The Hitchhiker’s Guide to the Galaxy** ou un autre roman en anglais. Touchez **+ Importer un EPUB en anglais** et choisissez votre exemplaire numérique sans DRM. Il reste sur le téléphone. Les PDF et les livres protégés ne sont pas pris en charge par cet import.

Pour écouter **hors connexion**, installez une voix anglaise sur le téléphone si nécessaire via **Aa → Voix du téléphone**. Touchez un mot pour reprendre à cet endroit. Pour traduire, sélectionnez une phrase avec un appui long puis choisissez **Partager** et votre application de traduction. Sous une couverture, **Gérer → Supprimer** libère de l’espace.

## En option · Ajouter le professeur Gemma et les livres de l’ordinateur

Pour les leçons, les explications en français et [les enregistrements à plusieurs voix](docs/READER.md#if-a-book-or-recording-is-missing), utilisez un PC Intel ou AMD 64 bits avec **16 Go de mémoire**, **25 Go libres** et Internet pour le premier lancement.

1. Installez et démarrez [Docker Desktop pour Windows](https://docs.docker.com/desktop/setup/install/windows-install/) avec WSL 2 et les conteneurs Linux. Sous [Ubuntu](https://docs.docker.com/engine/install/ubuntu/) ou [Debian](https://docs.docker.com/engine/install/debian/), installez Docker Engine et le module Compose 2.24.4 ou plus récent. Vérifiez que `docker info` et `docker compose version` fonctionnent avec votre compte.
2. Connectez les deux appareils au même **Wi-Fi privé de confiance**. [Téléchargez le ZIP du projet](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip) et extrayez-le. Dans le dossier extrait, sous **Windows**, double-cliquez sur **`start_phone.cmd`**. Sous **Linux**, ouvrez un terminal dans ce dossier et lancez **`bash start_phone.sh`**. Laissez la fenêtre ouverte pendant le premier téléchargement de plusieurs Go.
3. Scannez le **QR téléphone** qui s’ouvre sur le PC. Si vous avez déjà l’application, touchez directement **Relier cet ordinateur** sur la page du téléphone. Sinon, installez-la puis revenez sur cette page. **Confirmez uniquement si les codes du PC et de l’application sont identiques.** Vous pouvez alors télécharger du texte, de l’audio ou les deux selon les fichiers disponibles.

**Pour discuter avec Gemma** ou utiliser un **iPhone**, ouvrez le QR du professeur dans les préférences du PC. Suivez les instructions HTTPS de votre propre ordinateur avant d’utiliser le micro dans le navigateur. Choisissez **English** puis **Français**. Gardez le PC allumé pour les leçons. Les livres déjà téléchargés restent disponibles quand il est éteint.

Le partage donne accès aux profils sur le réseau local. Utilisez-le uniquement chez vous sur un réseau de confiance. Pour arrêter le professeur, lancez `stop_windows.cmd` ou `bash stop_portable.sh`. [Aide à la connexion et désactivation du partage](INSTALL.md#use-your-phone) · [Guide du lecteur](docs/READER.md)
