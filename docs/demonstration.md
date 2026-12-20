# Démonstration client

Durée : environ 10 minutes. Les cinq positions sont proposées sous l'échiquier quand il est vide
(**Nouvelle partie** pour les faire réapparaître). Les réponses du coach varient d'une fois à l'autre : les questions
ci-dessous ont été testées, mais garder un œil sur le texte affiché.

## Avant la démonstration

La veille :

- [ ] `git pull`, puis `docker compose up -d --build --wait`
- [ ] Dérouler tout le scénario une fois : les vidéos restent en cache 7 jours et ne consommeront plus de quota
- [ ] Vérifier le crédit du compte Anthropic (moins de 0,01 $ par question)

Une demi-heure avant :

- [ ] Fermer les autres conteneurs Docker, brancher l'ordinateur, couper les notifications
- [ ] `docker compose up -d --wait`
- [ ] `docker compose exec backend python -m scripts.check_stack` → « Tous les services répondent. »
- [ ] Ouvrir http://localhost:4200 en plein écran

## Scénario

### 1. Partie italienne : la théorie et le coach (3 min)

Coups : 1.e4 e5 2.Cf3 Cc6 3.Fc4

1. Jouer les cinq coups à la souris : le nom de l'ouverture et les conseils suivent chaque coup.
2. Montrer les coups de maîtres : 3...Fc5 (52 %) et 3...Cf6 (44 %), sur plus de 51 000 parties.
3. Cliquer sur **Quel est le plan des deux camps ?**. Pendant les 10 secondes d'attente, expliquer que l'agent consulte
   Lichess, Wikichess (Milvus) et YouTube avant d'interroger Claude.
4. Montrer la source Wikichess citée et les vidéos sous la réponse.

### 2. Sicilienne Najdorf : s'adapter à l'élève (2 min)

Bouton **Sicilienne Najdorf** (l'échiquier se retourne : l'élève a les Noirs)

1. Demander : « Pourquoi jouer a6 ? ». Attendu : contrôle de b5, préparation de ...b5 et de ...e5.
2. Onglet **Vidéos** : en lancer une, elle se lit dans la page.

### 3. Gambit dame : une vraie question de débutant (1 min)

Bouton **Gambit dame**

Demander : « Est-ce que je peux prendre le pion c4 ? ». Attendu : oui, c'est le Gambit dame accepté (12 % des parties),
mais le pion est difficile à garder.

### 4. Piège de Blackburne : hors théorie, Stockfish prend le relais (2 min)

Bouton **Piège de Blackburne**

1. Les Noirs laissent le pion e5 sans défense. Jouer **4.Cxe5** à la souris : on passe à « Hors théorie · Stockfish », qui
   donne l'avantage aux Noirs avec 4...Dg5.
2. Dérouler le piège : 4...Dg5 5.Cxf7 Dxg2 6.Tf1 Dxe4+ 7.Fe2 Cf3 mat.
3. Revenir avec la flèche ← : le bon coup était 4.Cxd4.

Ici, s'appuyer sur l'échiquier plutôt que sur le coach : lors des essais, ses explications de ce piège contenaient des erreurs.

### 5. Mat de Légal : le bouquet final (2 min)

Bouton **Mat de Légal**

1. Stockfish conseille **5.Cxe5**, qui laisse la dame en prise. Le jouer.
2. Jouer **5...Fxd1** pour les Noirs : la dame est perdue.
3. Demander : « Les Noirs ont pris ma dame ! Que dois-je jouer ? ». Attendu : mat en 2.
4. Jouer 6.Fxf7+ Re7 7.Cd5 mat : l'application annonce la victoire des Blancs.

## Questions probables

| Question | Réponse |
|----------|---------|
| Le coach peut-il se tromper ? | Oui. Les coups et les scores viennent de Lichess et de Stockfish ; le texte, rédigé par un modèle de langage, contient parfois des imprécisions. Une relecture par des entraîneurs est à prévoir avant usage réel. |
| Combien ça coûte ? | Moins de 0,01 $ par question au coach. Le reste est gratuit, dans les limites de YouTube (100 recherches par jour). |
| Les données sont-elles conservées ? | Oui, dans des volumes Docker, sur la machine. Les questions et les positions sont envoyées à Anthropic pour générer les réponses. |
| Pourquoi les noms d'ouvertures sont-ils en anglais ? | Ils viennent de Lichess. Les traduire fait partie des améliorations possibles. |

## Si quelque chose tombe en panne

| Panne | Réaction |
|-------|----------|
| Plus d'Internet | Stockfish, l'échiquier et les positions fonctionnent toujours : faire les scénarios 4 et 5 sans le coach. Prévoir un partage de connexion. |
| Le coach répond mal ou tarde | **Annuler**, puis reposer la question, ou passer à la position suivante |
| Un service est arrêté | `docker compose up -d --wait` (environ 35 s) |
| Tout est bloqué | Montrer une vidéo du scénario enregistrée la veille |
