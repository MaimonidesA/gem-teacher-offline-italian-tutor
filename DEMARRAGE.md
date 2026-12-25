# Apprendre l’anglais avec Parliamo Reader

**Français** · [Italiano](AVVIO.md) · [English](QUICKSTART.md)

**[Télécharger uniquement l’application Android](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/raw/refs/heads/main/resources/reader/Parliamo-Reader.apk)** · Android 10 ou plus récent

Lisez et écoutez *Harry Potter and the Methods of Rationality* **en anglais**, avec les menus et les explications **en français**. Votre téléphone suffit, sans ordinateur ni compte.

1. Ouvrez **Parliamo-Reader.apk** dans **Téléchargements**, puis touchez **Installer** ou **Mettre à jour**. Si WhatsApp bloque le téléchargement, ouvrez ce guide dans votre navigateur.
2. Choisissez **English** en haut comme langue du livre. Dans le menu juste en dessous, **Langue d’aide** ou **Lingua di supporto**, choisissez **Français**. La voix du livre reste en anglais.
3. Touchez **Télécharger les 6 tomes · 1,7 Mo**. Gardez l’application ouverte pendant le téléchargement des 122 chapitres. Dès que le premier chapitre s’ouvre, touchez **▶ Écouter**.

## Avant de partir hors connexion

Essayez d’écouter une page. Si la voix manque, touchez **Installer une voix** et téléchargez une voix **anglaise** hors ligne dans les réglages Android. Revenez au livre et touchez de nouveau **Écouter**. Vous pouvez aussi passer par **Aa → Voix du téléphone**.

## Pendant la lecture

- Touchez un mot pour reprendre à cet endroit. L’application mémorise votre position.
- Ouvrez **Point d’anglais** sous le titre du chapitre pour découvrir un mot ou une expression anglaise avec une explication en français. Ces notes fonctionnent hors connexion.
- Pour traduire un autre passage, sélectionnez-le avec un appui long puis touchez **Partager** et choisissez votre application de traduction. Elle peut nécessiter ses propres packs de langues hors ligne.
- Pour changer la langue des explications, utilisez **Aa → Langue d’aide → Enregistrer**.

**Autres livres.** Pour *The Hitchhiker’s Guide to the Galaxy*, touchez **+ Importer un EPUB en anglais** dans l’onglet **English** et choisissez votre exemplaire sans DRM. Pour écouter *Il piccolo principe* en italien, passez à l’onglet **Italiano**, puis touchez **Télécharger Il piccolo principe**.

**Installation sécurisée.** Vérifiez que l’APK vient de ce projet GitHub. Si Android demande l’autorisation d’installer une application depuis votre navigateur, vous pouvez la retirer après l’installation. Gardez Play Protect activé.

## En option · Ajouter le professeur Gemma et les livres de l’ordinateur

Pour poser vos propres questions à Gemma et accéder aux [enregistrements à plusieurs voix](docs/READER.md#if-a-book-or-recording-is-missing), utilisez un PC Intel ou AMD 64 bits avec **16 Go de mémoire**, **25 Go libres** et Internet pour le premier lancement.

1. Installez et démarrez [Docker Desktop pour Windows](https://docs.docker.com/desktop/setup/install/windows-install/) avec WSL 2 et les conteneurs Linux. Sous [Ubuntu](https://docs.docker.com/engine/install/ubuntu/) ou [Debian](https://docs.docker.com/engine/install/debian/), installez Docker Engine et le module Compose 2.24.4 ou plus récent. Vérifiez que `docker info` et `docker compose version` fonctionnent avec votre compte.
2. Connectez les deux appareils au même **Wi-Fi privé de confiance**. [Téléchargez le ZIP du projet](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip) et extrayez-le. Dans le dossier extrait, sous **Windows**, double-cliquez sur **`start_phone.cmd`**. Sous **Linux**, ouvrez un terminal dans ce dossier et lancez **`bash start_phone.sh`**. Laissez la fenêtre ouverte pendant le premier téléchargement de plusieurs Go.
3. Scannez le **QR téléphone** qui s’ouvre sur le PC. Si vous avez déjà l’application, touchez directement **Relier cet ordinateur** sur la page du téléphone. Sinon, installez-la puis revenez sur cette page. **Confirmez uniquement si les codes du PC et de l’application sont identiques.** Vous pouvez alors télécharger du texte, de l’audio ou les deux selon les fichiers disponibles.

**Pour discuter avec Gemma** ou utiliser un **iPhone**, ouvrez le QR du professeur dans les préférences du PC. Suivez les instructions HTTPS de votre propre ordinateur avant d’utiliser le micro dans le navigateur. Pour obtenir une explication, sélectionnez un passage dans le livre, touchez **Gemma ↗**, puis **Expliquer**. Gardez le PC allumé pour les leçons. Les livres déjà téléchargés restent disponibles quand il est éteint.

Le partage donne accès aux profils sur le réseau local. Utilisez-le uniquement chez vous sur un réseau de confiance. Pour arrêter le professeur, lancez `stop_windows.cmd` ou `bash stop_portable.sh`. [Aide à la connexion et désactivation du partage](INSTALL.md#use-your-phone) · [Guide du lecteur](docs/READER.md) · [Sources et crédits](THIRD_PARTY_NOTICES.md)
