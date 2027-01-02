# Monconky

Ton humeur change, tes Conky aussi, en deux clics.

Monconky regarde ton fond d'écran et habille tes Conky avec ses couleurs. L'aperçu montre ton bureau en petit : ce sont de vrais
Conky qui y dessinent, sur un écran invisible.

**L’atelier graphique est en essai sur la branche `codex/atelier-conky`.** Il fonctionne même sans Conky déjà lancé.

![L’atelier de Monconky et le modèle Orbite](docs/atelier.png)

## Créer ou modifier un Conky

```sh
sudo apt install python3-gi python3-gi-cairo gir1.2-adw-1 conky-all xvfb
git clone --branch codex/atelier-conky --single-branch https://github.com/ToFpon/monconky.git monconky-atelier
cd monconky-atelier
./bin/monconky-atelier
```

Le bouton **Atelier** depuis Monconky ouvre le même éditeur. Tu peux aussi passer directement un fichier
à l’exécutable, par exemple `./bin/monconky-atelier exemples/heure/heure.conf`.

1. Clique sur **Modèles**. Choisis une surface vierge, **Constellation** pour les six jauges ou **Tempo** pour un Conky sans script Lua. **Surface** règle la taille, l’ancrage, les marges et la fréquence de mise à jour.
2. Glisse les objets de gauche sur le dessin. Un clic les ajoute au centre. Sélectionne une jauge pour régler son centre, son rayon, les angles, l’épaisseur, les couleurs, les seuils et sa donnée. **Calques** permet de masquer, verrouiller ou réordonner les objets.
3. Choisis **Démo** ou **Direct** pour alterner entre données fictives et mesures locales disponibles. **Essayer** lance le dessin compatible dans un vrai Conky sur un écran X11 temporaire. Fermer cet essai arrête sa copie. Tes Conky du bureau restent en place.
4. **Ctrl+S** conserve le projet modifiable dans un fichier `.monconky`. **Exporter** crée un nouveau dossier privé, même si tu réutilises le nom. Le bouton **Copier la commande** fournit la commande à lancer depuis un terminal. Elle se place dans le bon dossier pour les chemins relatifs.

Le [guide de l’atelier](docs/atelier.md) détaille les raccourcis, la création de formes et la reprise d’un fichier existant.

## Changer d’humeur

- Il part des Conky déjà en marche, sans rien demander.
- Quatre humeurs : accordée au fond, contrastée, douce, sobre. L'écriture devient claire ou foncée selon ce qu'il y a derrière.
- Le rouge, l'orange et le jaune restent réservés aux alertes.
- L'humeur choisie est retenue pour chaque fond d'écran.
- Il signale ce qui cloche sur la machine : carte réseau ou batterie qui porte un autre nom, police ou fichier absent.
- **Tes fichiers ne sont jamais modifiés** : il travaille sur des copies, et « Revenir à mes Conky » relance les tiens.

## Essayer le gestionnaire d’humeurs

```sh
sudo apt install conky-all xvfb python3-gi python3-gi-cairo gir1.2-adw-1
git clone https://github.com/ToFpon/monconky ~/monconky
~/monconky/bin/monconky
```

Pas de Conky sous la main ? Deux exemples : `cd ~/monconky/exemples/anneaux && conky -c anneaux.conf &`

Conky vit sur X11, Monconky aussi. Sous Wayland, rien n'est promis.

## Limites de la maquette

- L'humeur dure jusqu'à la fermeture de la session : au démarrage suivant, ce sont tes Conky d'origine qui reviennent.
- Les couleurs des images (icônes, photos) ne changent pas.
- Un seul écran, et la syntaxe de Conky 1.10 ou plus récente.

Licence GPL-3.0.
