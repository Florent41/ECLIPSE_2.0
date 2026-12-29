# Étude tradespace (DoE) : méthode et équations

*Rapport descriptif, écrit le 29 décembre 2026 à partir du code de la branche `florent-tradespace` (pull request #3). Chaque règle renvoie au fichier qui l'applique. Mode d'emploi : `docs/TRADESPACE.md` ; historique et décisions : `docs/TRADESPACE_PLAN.md`.*

## 1. Objet

Pour un scénario donné, l'étude répond à la question : **quelle combinaison de modèles de la bibliothèque, à raison d'un modèle par type de module, donne le meilleur compromis entre deux indicateurs de mission, en respectant les exigences ?**

La méthode est un **plan d'expériences factoriel complet sur des facteurs qualitatifs**, suivi d'un **tri de Pareto à deux critères**. Au-delà d'une taille limite, le plan complet est remplacé par un échantillon aléatoire. Chaque point du plan est une simulation complète du DES, faite exactement comme Run DES.

L'étude se déroule en six étapes :

1. élaguer les modèles (exigences statiques) ;
2. énumérer les combinaisons ;
3. écarter celles dont les liens ne peuvent pas exister (compatibilité) ;
4. simuler les autres ;
5. vérifier les exigences de résultat ;
6. classer (critères, Pareto).

## 2. Notations

| Symbole | Sens |
|---|---|
| $T = \{t_1, \dots, t_k\}$ | types de module actifs du scénario (`sysml_active_nodes` du dernier Run DES) |
| $A_t$ | modèles acceptés de la bibliothèque pour le type $t$, chacun à sa dernière version (`model_id@vN`) |
| $C_t \subseteq A_t$ | candidats retenus pour $t$ après élagage (§ 3) |
| $c = (m_{t_1}, \dots, m_{t_k})$ | une combinaison : un modèle $m_t \in C_t$ par type |
| $v_m(a)$ | valeur de l'attribut $a$ dans le modèle $m$ |
| $R_s$, $R_r$ | exigences statiques et exigences de résultat du SysML du scénario |
| $f_1, f_2$ | les deux critères (indicateurs du DES, à maximiser ou à minimiser) |

Dans la terminologie des plans d'expériences, chaque type $t$ est un **facteur** et chaque modèle de $C_t$ est un **niveau** de ce facteur. Les facteurs sont qualitatifs : on ne fait pas varier un paramètre continu, on choisit un produit dans un catalogue.

## 3. Élagage des modèles (avant toute simulation)

Fichier : `S24/tradespace/factors.py` (`build_factors`).

Un modèle $m \in A_t$ est retenu si et seulement s'il passe les quatre tests suivants, appliqués dans l'ordre :

$$
m \in C_t \iff \text{sélectionné}(m) \;\wedge\; \neg\,\text{exclu}(m) \;\wedge\; \text{complet}(m) \;\wedge\; \forall r \in R_s(t) :\; v_m(a_r) \;\mathrm{op}_r\; b_r
$$

- **sélectionné** : l'utilisateur ne l'a pas décoché dans la page (`--select` en ligne de commande). Un type qu'il ne mentionne pas garde tous ses modèles.
- **exclu** : il est nommé dans `--exclude`.
- **complet** : il fournit toutes les valeurs que le DES exige pour son type (`required_values` de l'index de la bibliothèque, vérifié par `check_library_models`).
- **exigences statiques** : une exigence statique a la forme `<type>.<attribut> op nombre`, avec op ∈ {`>=`, `<=`, `>`, `<`, `==`, `!=`} (`S24/sysml/requirements.py`, `check_static`). Exemple : `ISRUPlant.processingRate >= 1600` kg/h. Les unités sont converties avant la comparaison (`S24/library/units.py`).

Un modèle écarté est conservé dans `study.json` (`factors.<type>.pruned`) avec la raison. Dans une simulation isolée, une exigence statique non tenue est seulement **signalée** (décision du 23 décembre). Dans une étude, le modèle est **écarté**, pour ne pas dépenser de simulations sur des combinaisons qu'on sait déjà hors exigences.

**Tailles de l'espace :**

$$
N_{\text{all}} = \prod_{t \in T} |A_t| \qquad\qquad N_{\text{static}} = \prod_{t \in T} |C_t|
$$

(`count_all`, `count_kept`). Les types qui n'ont qu'un seul candidat ($|C_t| = 1$) n'ajoutent rien au produit. Ils sont listés à part (`fixed`).

## 4. Plan d'expériences : énumération des combinaisons

Fichier : `S24/tradespace/enumerate.py`.

### 4.1 Plan factoriel complet

Si $N_{\text{static}} \le N_{\max}$ (2 000 par défaut, 5 000 au plus pour une requête de la page), l'étude prend **toutes** les combinaisons, c'est-à-dire le produit cartésien

$$
\mathcal{D} = C_{t_1} \times C_{t_2} \times \dots \times C_{t_k}, \qquad |\mathcal{D}| = N_{\text{static}}
$$

(`FullFactorial`, `itertools.product`). Les candidats d'un type sont triés par identifiant de modèle, et les types suivent l'ordre des modules actifs. L'ordre des combinaisons est donc reproductible, et l'identifiant `c0001`, `c0002`… d'une combinaison est stable d'une étude à l'autre tant que la bibliothèque ne change pas.

### 4.2 Échantillon aléatoire (au-delà de $N_{\max}$)

Si $N_{\text{static}} > N_{\max}$, l'étude tire $n = N_{\max}$ indices **sans remise**, uniformément dans $\{0, \dots, N_{\text{static}} - 1\}$. Elle utilise le générateur de Python initialisé par une graine (0 par défaut), ce qui rend l'échantillon reproductible. Les indices tirés sont ensuite triés (`RandomSample`).

Chaque indice $i$ est décodé en combinaison par **numération en base mixte**, le dernier type variant le plus vite. Avec $n_j = |C_{t_j}|$ :

$$
i = \sum_{j=1}^{k} d_j \prod_{l=j+1}^{k} n_l, \qquad 0 \le d_j < n_j, \qquad m_{t_j} = C_{t_j}[d_j]
$$

Concrètement, on divise successivement : $d_k = i \bmod n_k$, puis $i \leftarrow \lfloor i / n_k \rfloor$, et ainsi de suite. Cette bijection entre indices et combinaisons évite de construire la liste complète des combinaisons quand l'espace est grand.

Le plan utilisé est écrit dans `study.json` (`design` : `full_factorial` ou `random_sample`, `max_runs`, `seed`). L'interface `Enumerator` permet d'ajouter un autre plan (hypercube latin, combinaisons non ordonnées pour des emplacements identiques) sans changer le reste.

## 5. Compatibilité : combinaisons bloquées

Fichier : `S24/library/compatibility.py`, appelé par `study.py` (`_compatibility`). Ce sont les mêmes règles que dans la page (Phase 0) et avant Run DES.

Pour chaque combinaison, le réseau du scénario est construit avec les modèles de la combinaison : modules placés, liens d'interface et routes de rover d'Urban Planning (`scenario_logic`). Chaque lien reçoit un statut. Une combinaison est **bloquée**, et n'est pas simulée, si au moins un lien a un statut de l'ensemble

$$
\text{BLOCKING} = \{\texttt{missing\_port},\ \texttt{mismatch}\}
$$

Les autres statuts sont gardés comme **signalements** dans `runs[].compatibility.flags` et n'empêchent pas la simulation.

### 5.1 Débits : offre contre besoin

Les débits sont des intervalles $S = [s_{lo}, s_{hi}]$ (offre) et $D = [d_{lo}, d_{hi}]$ (besoin), dans la même unité après conversion. Plusieurs fournisseurs ou plusieurs consommateurs d'un même flux sont additionnés. La fonction `compare` donne :

$$
\text{statut}(S, D) =
\begin{cases}
\texttt{insufficient} & \text{si } s_{hi} < d_{lo} \\
\texttt{uncertain} & \text{sinon, si } s_{lo} < d_{hi} \\
\texttt{surplus} & \text{sinon, si } s_{lo} \ge \rho \, d_{hi} \text{ et } s_{lo} > d_{hi} \\
\texttt{compatible} & \text{sinon}
\end{cases}
\qquad \rho = 2
$$

Sans valeur de débit connue, le statut est `unrated`. Un port d'entrée qu'aucun lien n'alimente est `unconnected`, et le signalement propose les modules qui pourraient le fournir.

Le long d'une route de rover, le débit se **propage**. Une règle `limited_by` plafonne ce qu'un module produit par ce qu'il reçoit d'un autre flux : par exemple, une usine qui manque de régolithe produit moins de LOX.

### 5.2 Propriétés partagées : la tension

Pour une propriété que les deux extrémités d'un lien doivent partager (aujourd'hui la tension d'un lien de puissance, `flows.json`), l'intervalle fourni $S$ doit rester **dans** l'intervalle accepté $D$ (décision du 28 décembre) :

$$
\text{statut} =
\begin{cases}
\texttt{compatible} & \text{si } d_{lo} \le s_{lo} \text{ et } s_{hi} \le d_{hi} \\
\texttt{mismatch} & \text{si } s_{hi} < d_{lo} \text{ ou } s_{lo} > d_{hi} \quad \text{(disjoints : bloquant)} \\
\texttt{uncertain} & \text{sinon (recouvrement partiel, ou } S \text{ plus large que } D\text{)}
\end{cases}
$$

Exemple tiré de l'étude de référence : le champ solaire PB-300 fournit 270–290 V, alors que l'habitat accepte 110–130 V. Les intervalles sont disjoints, d'où `mismatch`, et les 60 combinaisons avec PB-300 qui touchent un module déclarant une tension sont bloquées.

**Condition.** La vérification demande le scénario logique d'Urban Planning (`scenario_logic.instances`). S'il manque, aucune combinaison ne peut être bloquée : l'étude simule tout et l'écrit dans `warnings`.

## 6. Simulation de chaque combinaison

Fichier : `S24/tradespace/runner.py` (`ScenarioRunner.run`).

Chaque combinaison non bloquée passe dans le DES **dans les mêmes conditions qu'un Run DES** :

1. **Entrées.** Ce sont les entrées du dernier Run DES du scénario (`outputs/scenarios/<scénario>/des_results.json`) : durée, nombres de rovers, routes, réglages de la section 5. Seuls les modèles changent d'une combinaison à l'autre.
2. **Écriture des modèles.** Chaque modèle est écrit dans une copie des fichiers du module (`write_model_to_scenario`, comme Run DES, mais sans le journal de la bibliothèque). Ce calcul est fait une seule fois par couple (type, modèle) et réutilisé. Le SysML et les fichiers JSON du scénario ne sont jamais modifiés.
3. **Normalisation.** Comme dans `run_des.yml`, l'usine ISRU reprend le coefficient d'énergie d'excavation de l'excavation (`excavationEnergyCoeff`) quand elle n'en a pas.
4. **Valeurs du modèle.** Elles remplacent les réglages correspondants de la page (`apply_library_values`) : capacité et énergie des rovers, usine, panneaux, habitat, zone d'atterrissage.
5. **Simulation.** Le moteur ISRU (`ISRU_DES_Model_V5_2_PV`) tourne. Les simulations se font l'une après l'autre dans un seul processus, parce que le moteur écrit ses résultats dans un fichier à nom fixe.

Une simulation que le moteur arrête est gardée avec le statut `error` et son message. Exemple : `POWER FAILURE: Insufficient power! Needed 167.85 kWh, but only 141.10 kWh available`.

### 6.1 Indicateurs utilisés comme critères

Les critères sont lus dans les `MoEs` du moteur. Définitions (`ISRU_DES_Model_V5_2_PV.py`) :

$$
\text{LOX produit} = \sum_{p \in \text{usines}} \text{LOX}^{\text{prod}}_p
\qquad
\text{LOX livré} = \text{LOX}^{\text{stock}}_{\text{zone d'atterrissage}} + \sum_{q \in \text{dépôts}} \text{LOX}^{\text{stock}}_q
$$

$$
\text{Demande d'énergie totale} =
\begin{cases}
\sum_{\tau} \text{demande}(\tau) & \text{avec gestionnaire d'énergie (série de demande à chaque pas de temps)} \\
E_{\text{ISRU}} + E_{\text{rovers régolithe}} + E_{\text{rovers LOX}} & \text{sinon}
\end{cases}
$$

Six autres indicateurs peuvent servir de critère : LOX restant dans les usines, régolithe reçu, énergie ISRU, énergie des rovers de régolithe, énergie des rovers de LOX, et LOX livré.

### 6.2 Cache

Une simulation est identifiée par une empreinte de tout ce qu'elle lit :

$$
h(c) = \mathrm{SHA256}\big(\mathrm{JSON}_{\text{trié}}(\text{entrées DES},\ \text{fichiers des modules},\ \text{exigences})\big)\ \text{tronqué à 16 caractères hexadécimaux (64 bits)}
$$

Le chemin temporaire des fichiers est retiré des entrées avant le calcul : il change à chaque étude. Si $h(c)$ est déjà dans `outputs/tradespace/<scénario>/cache.json`, le résultat est repris sans simuler. **Hypothèse :** à entrées identiques, le moteur donne des résultats identiques. C'est ce qu'on a constaté le 29 décembre : les 156 résultats repris du cache sur GitHub Actions sont identiques à ceux calculés en local.

## 7. Exigences de résultat et faisabilité

Fichier : `S24/sysml/requirements.py` (`check_results`), résumé par `requirement_summary`.

Une exigence de résultat a la même forme qu'une exigence statique, mais elle porte sur une sortie de simulation. Exemple : `isruPlant.totalEnergyConsumed <= 300`. Elle est évaluée sur le **total de la flotte** du type (décision du 25 décembre) :

$$
r \text{ tenue} \iff \Big( \sum_{i \in \text{instances}(t_r)} y_i \Big) \;\mathrm{op}_r\; b_r
$$

La correspondance entre la variable de l'exigence et la sortie du moteur est dans `clean_database/library/requirements/result_outputs.json`, avec conversion d'unité. Chaque exigence reçoit le statut `met`, `not_met` ou `no_output` (pas de sortie correspondante, ou unités non convertibles).

Une combinaison simulée avec succès est **faisable** si aucune exigence de résultat n'est `not_met` :

$$
\text{faisable}(c) \iff \#\{r \in R_r : \text{statut}_r(c) = \texttt{not\_met}\} = 0
$$

Une exigence `no_output` ne rend pas la combinaison infaisable : elle n'a pas pu être vérifiée. Elle est comptée à part.

## 8. Critères et front de Pareto

Fichier : `S24/tradespace/study.py` (`pareto`).

Chaque critère $f_j$ a un sens $g_j \in \{\max, \min\}$. On ramène tout à une maximisation avec un signe :

$$
\sigma_j = \begin{cases} +1 & g_j = \max \\ -1 & g_j = \min \end{cases}
\qquad
\tilde f_j(c) = \sigma_j \, f_j(c)
$$

Par défaut : $f_1$ = LOX produit (max), $f_2$ = demande d'énergie totale (min).

**Dominance.** Une combinaison $a$ domine $b$ si elle est au moins aussi bonne sur tous les critères, et strictement meilleure sur au moins un :

$$
a \succ b \iff \big(\forall j:\ \tilde f_j(a) \ge \tilde f_j(b)\big) \;\wedge\; \big(\exists j:\ \tilde f_j(a) > \tilde f_j(b)\big)
$$

**Front de Pareto.** C'est l'ensemble des combinaisons qu'aucune autre ne domine :

$$
\mathcal{P}(S) = \{ a \in S \;:\; \nexists\, b \in S,\ b \succ a \}
$$

Il est calculé deux fois :

- sur $S$ = toutes les simulations réussies dont les deux critères sont des nombres (`pareto`) ;
- sur les seules simulations faisables (`pareto_feasible`).

Deux combinaisons aux valeurs identiques ne se dominent pas : elles sont toutes deux sur le front. Le calcul compare chaque paire, en $O(n^2)$, ce qui suffit pour quelques milliers de simulations.

Le front est trié par $\tilde f_1$ décroissant, puis par $\tilde f_2$ décroissant. Chaque simulation porte les marqueurs `pareto` et `pareto_feasible`.

**Lecture.** Sur le front, on ne peut pas améliorer un critère sans dégrader l'autre. Le choix entre les points du front est un arbitrage d'ingénieur ; l'étude ne pondère pas les critères.

## 9. Présentation dans la page

Fichier : `ScenarioIndex.html` (section 5, bloc « Tradespace Study »). Ces règles ne changent que l'affichage, pas les résultats.

**Estimation de durée** affichée avant le lancement, avec $N = N_{\text{static}}$ :

$$
\text{minutes} = \max\Big(1,\ \mathrm{round}\Big(\frac{60 + \min(N, N_{\max}) \times 0{,}05}{60}\Big)\Big)
$$

Les 60 s comptent le démarrage du workflow. Les 0,05 s par simulation ont été mesurées sur GitHub Actions (270 simulations en 12,5 s). Une simulation reprise du cache est plus rapide, ce que l'estimation ignore.

**Classement du tableau** (simulations réussies seulement) : d'abord le front de Pareto, puis par $f_1$ dans son sens, puis par $f_2$ dans son sens.

**Nuage de points :**

- **Regroupement.** Les simulations dont les deux critères sont égaux à 6 chiffres significatifs forment un seul point. Le rayon grandit avec leur nombre $n$ : $r = \min\big(11,\ r_0 + 1{,}4\sqrt{n-1}\big)$, avec $r_0 = 5$ sur le front et $3{,}5$ ailleurs. L'étiquette « ×n » s'affiche quand il y a la place.
- **Remplissage.** Un point est plein si au moins une de ses simulations est faisable, creux sinon.
- **Axes.** Une marge de 6 % de l'étendue est ajoutée de chaque côté.
- **Front en escalier.** Les points du front sont triés par $f_1$ croissant. Entre deux points consécutifs $p$ et $q$, le tracé passe par le coin $\big(\text{pire}_1(p_1, q_1),\ \text{pire}_2(p_2, q_2)\big)$, où « pire » est le minimum pour un critère à maximiser et le maximum pour un critère à minimiser. C'est la limite de la zone dominée par le front.

## 10. Application à la mission de référence (ISRU_Mission, 29 décembre)

Entrées : un Run DES du 5 novembre. Bibliothèque du 28 décembre, qui contient 15 modèles de test fictifs. Étude : `outputs/tradespace/ISRU_Mission/20261229T021410Z-ISRU_Mission/study.json`.

| Type | $\lvert A_t \rvert$ | $\lvert C_t \rvert$ | Modèle écarté (exigence statique) |
|---|---|---|---|
| HabitationModule | 3 | 2 | RD-8 : `constantPowerRate` = 7 kW > 5 kW (LSP1_8_1) |
| ISRUPlant | 4 | 3 | IX-1200 : `processingRate` = 1 200 kg/h < 1 600 (LSP1_1_1) |
| LOXRover | 4 | 3 | ML Cryo Light 3 : `maxCapacity` = 3 000 kg < 5 000 kg (LSP1_3_1) |
| SolarPowerSystem | 4 | 3 | HL-80 : `powerOutput` = 80 kW < 100 (LSP1_6_1) |
| RegolithRover | 6 | 4 | LML Hauler R-35 (3 500 kg) et SR Light 3 (3 000 kg) < 5 000 kg (LSP1_2_1) |
| LaunchLandingZone, PropellantDepot, ISRUExcavation | 1 | 1 | (modèle de base, fixe) |

$$
N_{\text{all}} = 3 \times 4 \times 4 \times 4 \times 6 = 1\,152
\qquad
N_{\text{static}} = 2 \times 3 \times 3 \times 3 \times 4 = 216 \le 2\,000 \;\Rightarrow\; \text{plan factoriel complet}
$$

| Étape | Combinaisons |
|---|---|
| Après exigences statiques | 216 |
| Bloquées (tension PB-300, `mismatch`) | 60 |
| Simulées | 156 (toutes reprises du cache) |
| Arrêtées par le moteur (panne d'énergie) | 54 |
| Réussies | 102 |
| Faisables | 0 : toutes ratent LSP1_1_4 (énergie de l'usine ≤ 300), LSP1_2_3 (énergie des rovers de régolithe ≤ 5) et LSP1_8_2 (énergie de l'habitat ≤ 50) |

**Choix du critère $f_1$.** Sur les 102 simulations réussies, le LOX livré ne prend que **2** valeurs (0 et 202,2 kg), alors que le LOX produit en prend **7** (de 80,9 à 293,2 kg). Avec le LOX livré, le front n'a que deux points et départage presque rien. D'où le passage au LOX produit le 29 décembre.

**Front de Pareto** (LOX produit max, énergie min), 12 combinaisons sur 3 points distincts :

| LOX produit | Demande d'énergie | Ce qui caractérise ces combinaisons |
|---|---|---|
| 293,2 kg | 8 438 kWh | usine de base, panneaux HL-150 (3 combinaisons) |
| 144,0 kg | 4 330 kWh | usine OF-3200, HL-150, rover ML Sprint 5 (3) |
| 96,0 kg | 2 789 kWh | usine OF-3200, rover SR Hauler 6 (6) |

Le front est vide sur les simulations faisables, puisqu'aucune ne l'est. Plusieurs combinaisons partagent chaque point : sur ce scénario, le modèle de rover LOX ne change pas les deux critères.

## 11. Hypothèses et limites de la méthode

- **Facteurs.** Un seul modèle par type. Les nombres de rovers et les réglages continus (vitesse, charge…) ne varient pas : ils sont fixés par le dernier Run DES.
- **Plan.** Le plan complet n'estime pas d'effets ni d'interactions entre facteurs (pas d'ANOVA ni d'analyse de sensibilité). Il explore l'espace et le trie. L'échantillon aléatoire est uniforme : il ne garantit pas que chaque niveau de chaque facteur soit couvert de manière équilibrée.
- **Déterminisme.** Une seule simulation par combinaison, sans répétition. Le cache et la comparaison des combinaisons supposent un moteur déterministe à entrées identiques.
- **Compatibilité.** Seules les combinaisons physiquement impossibles sont exclues (port manquant, flux ou sens incompatible, tension disjointe). Un débit insuffisant est seulement signalé : c'est au DES d'en mesurer l'effet. Sans scénario logique, rien n'est vérifié.
- **Faisabilité.** Elle est binaire (aucune exigence non tenue) et ne mesure pas de marge. Une exigence sans sortie correspondante ne compte pas contre la combinaison.
- **Critères.** Deux critères, sans pondération ni seuil. Le choix des critères reste une question ouverte pour l'équipe.
- **Exemple.** Les chiffres du § 10 viennent d'une bibliothèque qui contient des modèles fictifs. Ils illustrent la méthode ; ce ne sont pas des résultats de conception.
