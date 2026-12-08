# Prototype grand strategy diplomatique : brief projet

20 novembre 2026 · Michel

## Contexte et objectif

Projet perso de Michel : prototyper un petit jeu de grand strategy centré sur la diplomatie, sur une sous-région européenne (Italie du Nord, XIVe siècle), avec des agents LLM comme adversaires, pour vérifier vite si c'est amusant.

Point de départ : Europa Universalis V simule la période surtout par l'économie (pops, marchés, contrôle). Michel n'est pas satisfait de cette direction. Son hypothèse : le drama d'une partie de stratégie vient de la trahison et de la surprise, comme à une table de Risk ou de Diplomacy, et pas de l'optimisation de flux.

Ce que les jeux actuels font mal, et que ce design vise :

- une IA passive ou prévisible, et une diplomatie réduite à une jauge d'opinion ;
- le snowball : une bataille perdue entraîne l'effondrement, puis la fin de partie se résume à repeindre la carte.

Ce que le design préfère : des conflits réglés par la force des traités, une soumission fluide (un ennemi battu devient un vassal), et un brouillard d'information qui reproduit la confusion de l'époque.

## Piliers de design

1. **Le drama vient de la trahison et de la surprise**, pas de l'optimisation économique.
2. **Les engagements ne sont pas imposés par le système.** Le moteur enregistre et observe, il ne force jamais. Ce sont les incitations, la mémoire et la réputation qui donnent du poids à une promesse.
3. **Le moteur décide, les LLM interprètent.** Faits, résolution et propagation de l'information sont déterministes. Langage, intention et jugement sont confiés aux LLM.
4. **Le système se consolide en paix et se déstabilise en crise.** C'est le frein naturel au snowball, sans rubber-banding artificiel.
5. **Le choix central oppose pouvoir personnel et pouvoir institutionnel** : rapide et fragile, ou lent et transmissible.
6. **Le monde est scripté, les acteurs ne le sont pas.** Les chocs historiques arrivent, les réactions sont émergentes.
7. **Le LLM ne sert que là où le langage ou l'intention sont irréductibles.** Tout le reste est déterministe, pour le coût et la reproductibilité.

## Architecture

```mermaid
flowchart TB
    M["Moteur (déterministe)<br/>État réel, résolution simultanée des ordres, registre des actes<br/>Propagation de l'information : délais, sources, biais"]
    N["Narrateur (LLM)<br/>Une chronique subjective par siège,<br/>interprète les faits, n'en crée aucun"]
    C["Canal diplomatique<br/>Messages directs entre sièges,<br/>sans narrateur, mensonges compris"]
    subgraph S["Sièges : même interface"]
        A["Agents LLM<br/>posture, journal, ambition"]
        H["Joueur humain<br/>activé sur interruption"]
    end
    X["Acteurs mineurs<br/>compagnies, petites cités<br/>règles fixes, sans LLM"]

    M -->|paquets d'information| N
    N -->|chroniques subjectives| S
    S <-->|messages directs| C
    X <-->|négociation| C
    S -->|ordres et actes| M
    X -->|ordres| M
```

Le moteur est la seule source de vérité : il résout les ordres de tous les sièges simultanément et décide qui apprend quoi, quand et par qui. Le narrateur met en récit ce que le moteur propage, biais compris, sans rien inventer.

Les messages entre sièges passent en direct : un mensonge d'agent à agent est une information de jeu à part entière. Le moteur les enregistre quand même, car une lettre interceptée peut devenir un événement.

Le joueur humain est un siège comme les autres : même chronique biaisée, même canal. N'importe quel siège peut basculer entre humain et LLM, ce qui permet des parties 100 % LLM pour vérifier une dynamique avant de s'y asseoir.

## Systèmes de jeu

### Agents

- Chaque cour majeure est un agent LLM avec une histoire narrative (pas un tableau d'état) et une personnalité.
- La personnalité s'écrit comme des paramètres de décision, pas des adjectifs : ce qu'il veut, ce qu'il craint, ce qu'il refuse, son rapport au risque, la durée de ses rancunes.
- Les intérêts de l'État (Venise reste maritime) sont séparés du caractère du dirigeant. La succession remet le caractère à zéro.
- Chaque agent tient et compacte son propre journal : il se souvient de ce qu'il a compris, pas de ce qui s'est passé.
- Activation sur événement (message, acte qui le concerne, rumeur, bataille proche, échéance), plus une réflexion périodique chaque hiver.
- Le LLM fixe une posture, une IA déterministe la traduit en ordres.
- Les acteurs mineurs (compagnies de mercenaires, petites cités) suivent des règles fixes et ne font appel au LLM que lors d'une négociation directe.
- Commencer avec un seul modèle de base, pour savoir si un comportement vient du design ou du modèle.

### Ambitions

- Chaque dirigeant, joueur compris, a une ambition secrète vérifiable par le moteur : couronne (titre ducal ou vicariat), une cible (cession ou vassalité par traité), dynastie, vengeance, richesse, liberté (pour une petite puissance).
- Les agents déduisent les ambitions des autres à partir de leur comportement.
- Le score principal est l'ambition remplie, graduée.
- La distribution des ambitions est l'outil de conception des scénarios : alliances conditionnelles, triangles instables, un courtier faible, au moins une ambition qui rompt l'équilibre. Exemple : la survie de Mantoue aligne Florence, qui ne veut voir ni Milan ni Venise s'étendre.
- Fin de partie : l'épitaphe écrite par le narrateur, et la révélation des journaux privés des agents.

### Information et réputation

- L'information voyage sur le graphe avec délais, sources et biais. La propagation est déterministe côté moteur, la mise en récit est faite par le LLM.
- Le brouillard doit avoir une cause, pour être lisible après coup. Les hallucinations sont canalisées : le narrateur interprète des faits fournis, il n'en crée jamais.
- La désinformation est une action (payer pour une rumeur), la vérification coûte (émissaire, espion).
- Pas de réputation globale chiffrée : elle n'existe que dans la mémoire de chaque agent. Subjective, manipulable, asymétrique (lente à construire, rapide à perdre), à deux niveaux : la personne et la maison.
- Un registre des actes notables côté moteur (traité rompu, guerre sans prétexte, otage exécuté, tribut impayé) sert de source canonique et de garde-fou contre les oublis des agents.
- Le joueur ne voit aucun chiffre, seulement des signaux : ton des lettres, refus, taux d'un banquier.

### Traités et vassalité

- Les traités se négocient en langage naturel, puis un appel LLM "notaire" les convertit en clauses typées, validées par les deux parties.
- Trois types de clauses : exécutées à la signature (le moteur applique), observables (le moteur détecte les manquements et les propage), promesses (archivées, non vérifiées).
- Dispositifs d'engagement : otages, mariages, garants, gages.
- Clauses volontairement ambiguës, interprétées par chaque agent selon ses intérêts, qui servent de prétextes futurs.
- La vassalité est un traité réciproque et négocié : imposée par le vainqueur, offerte par le faible (Gênes aux Visconti en 1353), ou arbitrée par un tiers. Le suzerain doit protection.
- Le serment est prêté à la personne (facile, s'éteint à la mort) ou au titre (exige une légitimité, survit).
- Le vassal garde son siège, ses unités et son agent. Pas d'appel aux armes automatique : l'appel est un message formel, et le moteur sait si le soutien a été donné.
- Quatre sorties : rupture légitime (le suzerain n'a pas protégé), trahison, mort, absorption (cession, extinction, mariage).
- La loyauté dépend de la force perçue du suzerain : une défaite se propage dans tout le réseau (le "château de cartes").

### Guerre et conquête

- Pas de casus belli mécanique. Une guerre a un motif, un prétexte (qui conditionne la réaction des tiers) et un déclencheur.
- Guerres par erreur de perception (rumeur de mobilisation), et compagnies désœuvrées après une paix.
- La propagande est une action : publier un manifeste, choisir à qui le faire parvenir.
- Les armées sont des coalitions : levées propres, contingents vassaux, compagnies de mercenaires comme sièges à part qui vendent leurs ordres de soutien. La mécanique de soutien de Diplomacy résout déjà la trahison sur le champ de bataille.
- Batailles rarement décisives : le vrai coût d'une défaite est diplomatique.
- Une conquête donne la possession, un traité donne le droit. Une ville "contestée" rapporte peu, exige une garnison, et laisse un prétexte permanent à l'ancien propriétaire. Une cession par traité ou un vicariat la rend "légitime".
- Gradient de solidité : territoire cédé par traité, territoire conquis, vassal, liens dynastiques. Le château de cartes s'effondre sur la couche des vassaux, pas sur le cœur.
- Coût d'attention : chaque possession ajoute des interruptions, et le joueur surexposé rate les signaux faibles.
- Les dépossédés deviennent des agents sans territoire, avec des droits et de la rancune.

### Économie

- Un trésor en stock, alimenté presque uniquement par des relations : tribut (versé par décision du vassal, donc signal de loyauté), privilèges commerciaux comme clauses de traité, embargo, crédit, subsides et pots-de-vin.
- Les banquiers prêtent selon la solvabilité perçue, donc selon les rumeurs : c'est l'accélérateur du château de cartes (référence : faillite des Bardi et Peruzzi, années 1340).
- Fiscalité et politique intérieure réduites à un seul paramètre de consentement par État. Il baisse avec les défaites, les impôts exceptionnels, la guerre sans prétexte et l'excommunication, et monte avec les victoires, la paix et une menace extérieure perçue. Il plafonne le prélèvement sans risque, et sous un seuil la révolte devient possible. Les agents le perçoivent en récit, jamais en chiffre.

### Pouvoir personnel et institutionnel

- Ce qui rend une situation pérenne : des institutions plutôt qu'un homme, une succession claire, une légitimité reconnue de l'extérieur, le consentement des élites, une richesse qui ne dépend pas de la conquête, l'utilité à l'équilibre.
- Mécanisme clé : la latence. Les outils personnels agissent dans le tour, les institutionnels en un à trois tours. En crise, le joueur emprunte à son avenir. En paix, il rembourse en convertissant les fidélités personnelles en titres et en traités.
- Leviers pour faire sentir la tension : la mort présente mais incertaine (santé connue par rumeur), un écran "testament" qui montre ce qui survivrait, l'héritier comme agent avec sa personnalité, des rivaux qui attendent ta mort.
- L'équilibre se règle par la fréquence des crises, pas par le score. Option envisagée : un épilogue simulé de dix ans après la mort, comme révélation finale.

### Temps

- Une partie dure une génération (25 à 30 ans), pas des siècles.
- Une année : hiver (comptes, propagation, chroniques, réflexion, négociation, notaire), printemps et été (deux campagnes, postures traduites en ordres, résolution simultanée), automne (conséquences, nouvelles qui partent).
- Temps élastique : le joueur est lui aussi activé sur interruption. Une année calme se résout seule, une crise se joue saison par saison. Durée de tour variable : un tour vaut une année hors crise, une saison en crise.
- Lecture triée par importance (boîte de réception plutôt que chronique complète). Le seuil d'interruption est un paramètre central.
- Ordres de grandeur estimés : 3 à 5 minutes de calcul par an, 15 à 30 minutes par an avec un humain. Format asynchrone possible (un an par jour).

### Monde scripté

- Chocs exogènes historiques à dates fixes ou probables (peste, descente impériale, arrivée des compagnies, Grand Schisme).
- Ambitions privées historiques par persona, sans rails ni récompense mécanique.
- Événements possibles depuis un catalogue défini par le moteur, habillés par le narrateur.

## Scénario de départ et cadre historique

Région : Italie du Nord, XIVe siècle. Pour le premier test, une période de crise courte, pour que l'enjeu soit dense dès le début.

Candidat recommandé : **la guerre des Huit Saints (1375-1378)**. Florence, alliée à Bernabò Visconti, contre le pape Grégoire XI. Interdit pontifical sur Florence, compagnies de mercenaires (Hawkwood change de camp en 1377), révolte des Ciompi et Grand Schisme en 1378. Cinq ou six sièges, trois à quatre ans joués en saisons, une ou deux soirées de jeu.

Autres scénarios envisagés :

| Période | Crise | Ce qu'elle teste |
| --- | --- | --- |
| 1350-1355 | Visconti achètent Bologne, Gênes se donne aux Visconti (1353), guerre Venise-Gênes, descente de Charles IV | Soumission fluide, vaincu qui choisit son suzerain |
| 1378-1381 | Guerre de Chioggia : Venise contre Gênes, Padoue, la Hongrie | Coalition contre une puissance dominante, flottes |
| 1385-1402 | Gian Galeazzo arrête son oncle, conquiert le Nord, achète le titre ducal, meurt en 1402 et son État se défait | Château de cartes, pouvoir personnel contre institutionnel |
| 1336-1339 | Coalition Venise-Florence contre Mastino II della Scala | Frein naturel au snowball |

Lignes de force de la période à conserver : la légitimité s'achète et se vend (titres impériaux, excommunications), la force militaire est louée donc instable, l'argent et le crédit sont des armes politiques, les chocs exogènes redistribuent les cartes, et les grandes constructions reposent souvent sur un seul homme.

Leçons de la succession Visconti après 1402 : les liens personnels s'éteignent (les condottieri gardent les villes qu'ils tenaient), les dépossédés reviennent (Estorre, fils de Bernabò, prend Milan en 1412), et la réputation de la maison est façonnée par le rival (propagande florentine).

## Base technique

Point de départ : le harness open source [GoodStartLabs/AI_Diplomacy](https://github.com/GoodStartLabs/AI_Diplomacy), qui fait jouer des LLM à Diplomacy en full-press. Il s'appuie sur le moteur Python Diplomacy de Paquette (conforme au DATC). Résultats publiés : un modèle de 24B joue une partie complète sans fine-tuning, pour environ 1 dollar via API.

Constats de lecture du code (non lancé à ce stade) :

- **Taille** : environ 5 000 lignes utiles (`lm_game.py` et le package `ai_diplomacy/`).
- **Boucle** (`lm_game.py`, l. 336 à 493) : négociation, journal de négociation, ordres, `game.process()`, journal de résultat, sauvegarde à chaque phase. `--resume_from_phase` permet de rejouer une même situation avec d'autres prompts : c'est l'outil de playtest.
- **Clients LLM** : tous les appels passent par `BaseModelClient.generate_response(prompt)` (`clients.py`), choisi par puissance via `--models`. Un endpoint compatible OpenAI s'utilise avec `openai:<modèle>@<url>`.
- **Siège humain** : environ six appels par agent et par phase, la plupart en JSON. Approche retenue : un client qui surcharge seulement `get_conversation_reply` et `get_orders` avec une entrée-sortie humaine, et délègue les journaux à un LLM "secrétaire". Aucun timeout global sur les appels.
- **Prompts** : fichiers texte dans `ai_diplomacy/prompts/`, sélectionnables par `--prompts_dir`, un system prompt par pays (actuellement très expansionniste). La consolidation du journal (`diary_logic.py`) existe déjà. L'enum de relations (`ALLOWED_RELATIONSHIPS`, `agent.py`) est parsé à trois endroits.
- **Narrateur embryonnaire** : `narrative.py` génère un résumé de phase omniscient et partagé, désactivé par défaut.
- **Carte** : le moteur gère les variantes et les puissances non jouées (`UNPLAYED` dans `standard_france_austria.map`), mais le harness code en dur les sept puissances classiques à au moins six endroits, et `Game()` est instancié sans carte. Une carte personnalisée demande d'abord ce nettoyage.
- **À éviter** : `--use_unformatted_prompts`, qui envoie un appel de formatage à Gemini Flash dans le cloud.

Inférence auto-hébergée sur le PC perso de Michel (GPU à préciser) :

- vLLM recommandé pour le batching des sept requêtes parallèles (Ollama par défaut les met en file).
- Modèle de référence : Mistral Small 3.2 24B, celui du papier, pour comparer avec les résultats publiés.
- Surveiller : quantization (taux d'ordres invalides dans `overview.jsonl`), cache KV avec des prompts de 8 000 à 15 000 tokens, prefix caching actif.
- Leviers de charge : `--num_negotiation_rounds` 1 ou 2, `--max_tokens` 2 000 à 4 000 (16 000 par défaut), parties courtes (`--max_year 1903`).

Reproductibilité dès le début : prompts versionnés dans git, modèle et version épinglés, logs complets (messages, journaux, ordres, coût par tour).

## Plan par étapes

Ordonné par risque décroissant : chaque étape teste une hypothèse et peut arrêter le projet avant la suivante. La fin de l'étape 2 est estimée à 15 à 25 heures de travail.

1. **Étape 0 : le harness tel quel (3 à 5 h).** Installer, lancer deux ou trois parties courtes entre LLM, lire les logs. Question : les trahisons sonnent-elles juste ?
2. **Étape 1 : prompts seulement (8 à 12 h).** Sur la carte standard : mémoire narrative enrichie, personnalités en paramètres de décision, vassalité encodée dans les prompts, ambitions explicites. Question : après une défaite du suzerain, le vassal hésite-t-il, négocie-t-il, défectionne-t-il ? Un agent avec une ambition explicite reste-t-il cohérent sur une dizaine de tours ?
3. **Étape 2 : le siège humain (4 à 8 h).** Interface minimale (fichier ou CLI), journaux délégués à un LLM secrétaire. Question : Michel s'amuse-t-il face aux agents ? Mesurer aussi la charge de lecture.
4. **Étape 3 : la carte.** Supprimer le codage en dur des puissances, passer la carte en paramètre, créer la variante Italie du Nord avec les personas du scénario.
5. **Étape 4 : narrateur et propagation.** Paquets d'information avec délais et sources côté moteur, chronique subjective par siège. Question : les erreurs de perception produisent-elles des surprises lisibles après coup ?
6. **Étape 5 : les mécaniques, une par une.** Contrats et notaire, puis argent et compagnies comme sièges, puis consentement, puis otages et garants. Quelques parties entre chaque ajout.

L'économie d'appels LLM (activation sur événement, postures exécutées par une IA déterministe) vient avec le moteur propre, une fois qu'on sait ce qui mérite un LLM. Le goulot d'étranglement n'est pas le code mais le temps réel des parties et le temps de lecture et de jeu.

Instrumentation à prévoir dès l'étape 0 : un script qui détecte les promesses rompues et les défections après une défaite, pour mesurer plutôt que juger à l'impression.

## Questions ouvertes

- [ ] La charge de lecture pour le joueur : le jeu risque de devenir une boîte mail. À juger au playtest humain.
- [ ] L'exploitabilité des agents par le dialogue : distinguer la persuasion légitime de la manipulation du modèle.
- [ ] Le seuil d'interruption : ce qui mérite l'attention du joueur sans lui faire rater les signaux faibles.
- [ ] L'équilibre pouvoir personnel et institutionnel, pour que le score ne tranche pas à la place du joueur.
- [ ] La cohérence des agents sur la durée (ambitions, rancunes) malgré la compaction de mémoire.
- [ ] Le déséquilibre entre ambitions en multijoueur.
- [ ] Le GPU du PC perso, pour dimensionner vLLM et le modèle.

## Références

Travaux sur les LLM et Diplomacy :

- [AI_Diplomacy (dépôt)](https://github.com/GoodStartLabs/AI_Diplomacy) et [le papier associé](https://arxiv.org/abs/2508.07485) : tous les modèles convergent vers la même hiérarchie de trahison (promesses de soutien et d'attaque rompues dans 60 à 78 % des cas).
- [How We Made AI Diplomacy Work (Every)](https://every.to/p/how-we-made-ai-diplomacy-work) : raconter une histoire aux modèles plutôt que leur donner des tables.
- CICERO (Meta, 2022) : premier agent à niveau humain en Diplomacy avec négociation en langage naturel.
- Vox Deorum (décembre 2025) : architecture hybride LLM et IA classique pour Civilization V.

Jeux de plateau à étudier :

| Jeu | Ce qu'il apporte au design |
| --- | --- |
| Here I Stand (GMT, 2006) | Le plus proche : six puissances, victoires asymétriques, accords immédiats contraignants et promesses non, événements historiques en cartes |
| Pax Pamir (2e éd., 2019) | Loyauté changeante envers la coalition dominante |
| Diplomacy (1959) | Soutiens, simultanéité, accords sans valeur mécanique |
| So Long Sucker (1950) | Alliance nécessaire, trahison inévitable |
| Twilight Struggle (2005) | L'histoire avance malgré les joueurs |
| Twilight Imperium (4e éd., 2017) | Objectifs secrets, accords immédiats contraignants |
| Le Trône de Fer (2003) | Menace extérieure qui force la coopération |
| Republic of Rome (1990) | Trahir sans faire tomber l'institution |
| Dune (1979) | Chefs traîtres en pleine bataille |
