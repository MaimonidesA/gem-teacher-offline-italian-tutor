# Parliamo : le guide

**Français** · [Italiano](AVVIO.md) · [English](QUICKSTART.md)

- [L’app sur ton téléphone](#lapp-sur-ton-téléphone) : des livres lus à voix haute, sans ordinateur ni compte
- [Le professeur sur ton ordinateur](#le-professeur-sur-ton-ordinateur) : parler italien ou anglais avec Gemma, sans Internet
- [Les deux ensemble](#les-deux-ensemble)
- [Si quelque chose coince](#si-quelque-chose-coince)

## L’app sur ton téléphone

Il faut Android 10 ou plus récent.

1. **[Télécharge l’app](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/releases/latest/download/Parliamo-Reader.apk)** avec ton téléphone, ouvre le fichier et touche **Installer**. Si Android le demande, autorise ton navigateur à installer des applications.
2. Choisis la langue de l’app, puis celle que tu veux apprendre. Tu peux changer l’une et l’autre à tout moment, en haut de l’écran.
3. Ouvre un livre et touche **▶**. L’audio arrive chapitre par chapitre pendant que tu écoutes.

**Pendant la lecture**

- Le mot prononcé s’allume. **Touche un mot** pour écouter à partir de là.
- **Appuie longuement** sur un mot ou un passage pour l’écouter ou le traduire avec l’application de traduction du téléphone.
- Le nom du personnage qui parle s’affiche au-dessus des boutons. Le bouton **1×** règle la vitesse, la lune arrête la lecture au bout d’un moment.
- Avec un casque Bluetooth, le son peut arriver en retard sur le mot : corrige-le dans **Réglages → Décalage de l’écouteur Bluetooth**.

**Sans connexion.** Sur la page d’un livre, **Tout télécharger** garde l’audio sur le téléphone. Compte environ 170 Mo par tome en italien et 700 Mo en anglais. **Libérer** rend la place, sans perdre l’endroit où tu en es.

**Tes propres livres.** **Ajouter un livre EPUB** ouvre un fichier sans protection (DRM). La voix du téléphone le lit, mot à mot aussi. Si elle manque, l’app te propose de l’installer.

## Le professeur sur ton ordinateur

Sofia et Serena t’écoutent, te répondent à voix haute et corrigent tes phrases avec une explication en français. Tout se passe sur ton ordinateur : pas de compte, rien n’est envoyé sur Internet.

Il faut un ordinateur 64 bits Intel ou AMD, **16 Go de mémoire** et **25 Go libres**. Le premier démarrage télécharge environ 8 Go ; ensuite, plus besoin de connexion.

**Windows**

1. Installe [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) avec les réglages proposés (WSL 2), puis ouvre-le une fois.
2. [Télécharge Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip). Clic droit sur le fichier, **Extraire tout**.
3. Dans le dossier, double-clique sur **`start_windows.cmd`**. Laisse la fenêtre ouverte pendant le téléchargement : ton navigateur s’ouvre quand tout est prêt.

**Linux**

1. Installe Docker Engine et Compose pour [Ubuntu](https://docs.docker.com/engine/install/ubuntu/) ou [Debian](https://docs.docker.com/engine/install/debian/), et [autorise ton compte](https://docs.docker.com/engine/install/linux-postinstall/).
2. [Télécharge Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip) et extrais-le.
3. Dans ce dossier, lance **`bash start_portable.sh`**.

| Ensuite | Windows | Linux |
| --- | --- | --- |
| Démarrer | `start_windows.cmd` | `bash start_portable.sh` |
| Arrêter et libérer la mémoire | `stop_windows.cmd` | `bash stop_portable.sh` |
| Ouvrir la page | [localhost:18765](http://localhost:18765) | [localhost:18765](http://localhost:18765) |

**Pour bien commencer**

- **Parcours** propose des leçons courtes avec trois objectifs, **Café** une conversation libre sur le sujet de ton choix.
- Touche le micro et parle : le professeur entend la fin de ta phrase tout seul. Avec **Mains libres**, le micro se rouvre après chaque réponse.
- Coincé ? **Un indice** te souffle une réponse, **Plus simple** reformule.
- Touche une phrase pour la réécouter, lentement aussi, la traduire ou la garder dans ton **Carnet**. Le carnet te la fait réviser au bon moment.
- Dans les réglages : ta langue, ton niveau, la voix, sa vitesse et tes souhaits pour le professeur. Chaque personne de la maison peut avoir son profil.

**Mettre à jour.** Arrête Parliamo, télécharge et extrais la nouvelle version, puis lance `update_windows.cmd` ou `bash start_portable.sh --update` depuis le nouveau dossier. Tes conversations et tes mots sont conservés. Si l’ancien dossier contient des fichiers `.env`, `.portable-mode` ou `.portable-phone`, copie-les dans le nouveau : ce sont tes réglages.

## Les deux ensemble

Relié à l’ordinateur, le téléphone parle avec le professeur, lui demande d’expliquer un passage et retrouve tes livres personnels. Les livres déjà téléchargés restent lisibles partout.

1. Connecte les deux appareils au même Wi-Fi, chez toi : tous ceux qui l’utilisent pourront ouvrir le professeur et les profils.
2. Sur l’ordinateur, lance **`start_phone.cmd`** (Windows) ou **`bash start_phone.sh`** (Linux). Si un pare-feu le demande, autorise uniquement le réseau privé.
3. Avec l’appareil photo du téléphone, scanne le code affiché. Installe l’app si besoin, puis touche **Relier l’app** et vérifie que les deux codes sont identiques.

Dans un livre, sélectionne un passage et touche **Demander à Gemma**, ou touche **En parler avec Gemma** à la fin d’un chapitre.

**iPhone et iPad.** La même page explique comment ouvrir le professeur et les livres dans Safari, avec le certificat de ton ordinateur pour le micro.

Pour ne plus laisser entrer les téléphones : `start_windows.cmd -ComputerOnly` ou `bash start_portable.sh --computer-only`.

## Si quelque chose coince

| Problème | Solution |
| --- | --- |
| Le téléchargement de l’app est bloqué dans WhatsApp ou une autre messagerie | Ouvre le lien dans Chrome. |
| « Application non installée » | Une version plus ancienne, installée par un autre moyen, est encore là. Désinstalle-la d’abord. |
| Docker ne répond pas | Ouvre Docker Desktop, attends qu’il soit prêt, puis relance. |
| Le premier téléchargement s’est arrêté | Relance : ce qui est déjà arrivé est gardé. |
| Les réponses sont lentes | Ferme les applications lourdes. Avec une carte NVIDIA : `start_windows.cmd -Gpu` ou `bash start_portable.sh --gpu`. |
| Le micro ne marche pas | Ouvre la page par `localhost` et autorise le micro dans le navigateur. Un casque évite que le professeur s’entende lui-même. |
| Le téléphone ne trouve plus l’ordinateur | Son adresse a peut-être changé : relance `start_phone` et scanne à nouveau le code. |
| Plusieurs réseaux sur l’ordinateur | Donne son adresse Wi-Fi : `start_phone.cmd -PhoneHost 192.168.1.20` ou `bash start_phone.sh --phone-host 192.168.1.20`. |

[Réglages avancés, sauvegarde et code](docs/DETAILS.md) (en anglais) · [Sources et licences](THIRD_PARTY_NOTICES.md)
