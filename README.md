# Monconky

Ton humeur change, tes Conky aussi, en deux clics.

Monconky regarde ton fond d'écran et habille tes Conky avec ses couleurs. L'aperçu montre ton bureau en petit : ce sont de vrais
Conky qui y dessinent, sur un écran invisible.

**C'est une maquette (0.0.1).**

- Il part des Conky déjà en marche, sans rien demander.
- Quatre humeurs : accordée au fond, contrastée, douce, sobre. L'écriture devient claire ou foncée selon ce qu'il y a derrière.
- Le rouge, l'orange et le jaune restent réservés aux alertes.
- L'humeur choisie est retenue pour chaque fond d'écran.
- Il signale ce qui cloche sur la machine : carte réseau ou batterie qui porte un autre nom, police ou fichier absent.
- **Tes fichiers ne sont jamais modifiés** : il travaille sur des copies, et « Revenir à mes Conky » relance les tiens.

## Essayer

```sh
sudo apt install conky-all xvfb python3-gi gir1.2-adw-1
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
