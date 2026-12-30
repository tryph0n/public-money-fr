# Wording rules

The pages of the site are in French, for readers who do not know the vocabulary of the budget. This
page gives the words that the site uses for project 2, public finances, the words that it does not
use, and the reason of each. Every page follows it, so one thing has one name on the whole site.

Three rules come before the lists:

- **A figure comes with its unit, its sign in words and its year.** Example: « En 2024, l’État a
  dépensé pour la police nationale 510,5 millions d’euros de plus que le budget voté. » A sign alone
  is read in two ways ([signs](tests_common_rules.md#signs)).
- **An abbreviation does not replace a name.** The reader who knows « LFI » understands « budget
  voté », and the reverse is not true.
- **A sentence says what the figure shows and no more.** The site gives a cause only with the source
  that states it, because the tests measure gaps and not their causes.

## Names of the budget

| Do not write | Write | Reason |
| --- | --- | --- |
| LFI, loi de finances initiale | « budget voté » | the reader looks for the vote, not for the name of the law |
| LFR, loi de finances rectificative | « budget rectifié en cours d’année » | it is a second vote, so it never has the name « budget voté » |
| PLF, projet de loi de finances | « projet de budget » | it is what the government proposes, before the vote |
| exécution, RAP, loi de règlement | « budget exécuté », or « dépensé » and « encaissé » in a sentence | the last two say what the State did |
| CP, crédits de paiement | « crédits de paiement (ce que l’État peut payer dans l’année) » at the first use of the page, then « crédits de paiement » | the name alone does not say that it is a limit for one year |
| AE | « autorisations d’engagement », with the reason why the page uses them | the tests use payment credits only |
| BG, BA, CAS, CCF | « budget général », « budgets annexes », « comptes d’affectation spéciale », « comptes de concours financiers » | an abbreviation of the files is not a name |
| PSR | « prélèvements sur les recettes au profit des collectivités territoriales », or « de l’Union européenne » | the State collects this money and does not spend it itself |
| FDC | « fonds de concours et attributions de produits (argent versé à l’État pour un usage précis, ou en paiement d’un service) » at the first use | it explains a part of the gaps of test 1 |
| ETPT | « emplois en équivalent temps plein travaillé (ETPT) » at the first use, then « ETPT » | the abbreviation is on the axis of the chart, so the page explains it |
| plafond d’emplois, for one programme | « emplois votés du programme » | Parliament votes a ceiling by ministry, not by programme ([staff](test_1_vote_and_execution.md#staff)) |

Exception: page 7 keeps « exécution » in its name (« Cohérence de l’exécution »), in its question
(« L’exécution est-elle cohérente avec les finances publiques ? ») and in the title of its file of
rows. « Exécution » is the word of the official documents for what the State did after the vote, and
the name of the page answers the name of page 6, « Cohérence du budget voté ».

« Mission » and « programme » keep their name, because they are the words of the vote. The site
explains them at their first use, with the definitions of the
[State budget model](state_budget_model.md#0-grain-and-columns).

## Names of the balances, the debts and the rates

One word has a different value in each
[accounting world](tests_common_rules.md#accounting-worlds), so the name on the site says the world.

| Do not write | Write | Reason |
| --- | --- | --- |
| solde or déficit, alone | « solde budgétaire de l’État » for `Solde budgétaire`, or « déficit budgétaire de l’État » for its size when it is below zero; « solde public (ensemble des administrations publiques) » or « déficit public » for `net_lending` of `S13` | two figures of two worlds: −155.9 and −169.1 billion euros in 2024 ([example](tests_common_rules.md#accounting-worlds)) |
| dette de l’État, for general government | « dette publique (ensemble des administrations publiques) » for `gross_debt` of `S13` | it also holds the debt of the local authorities and social security |
| dette de l’État, alone | « dette négociable de l’État » for `state_debt`, never « en valeur nominale »; « dettes financières de l’État » for the balance sheet | two figures at the same date, with two rules; in the budget documents, « valeur nominale » is the amount without the indexation, and the series includes it |
| emprunt or besoin de financement, for the balance of the State | « solde budgétaire de l’État » or « déficit budgétaire de l’État » | the State also borrows to repay the debt that falls due |
| taux payé par l’État, for the market rate | « taux de marché à long terme » for `long_term_rate` | it is the price of a new loan |
| taux d’intérêt, for the `r` of rule B | « taux apparent de la dette (intérêts de l’année rapportés à la dette de l’année précédente) » | it is an average over all the loans that are not repaid |
| solde stabilisant, alone | « solde primaire qui stabiliserait la dette », with « solde primaire (solde hors intérêts) » at the first use | the page of rule B compares the two |

The names of the three worlds are « comptabilité budgétaire de l’État », « comptabilité générale de
l’État » and « comptabilité nationale ». The title or the source line of each chart holds one of
them, or the name of one of [the two series in no world](tests_common_rules.md#accounting-worlds).

## Names of the results

| Do not write | Write | Reason |
| --- | --- | --- |
| N/A, –, 0, for a result with no input | « non calculable », and the reason | an empty sign does not say why, and 0 is a result |
| the same, for an amount that the source does not give | « pas de valeur », and the producer and the file | the reader must know who can fix it ([origin of each limit](tests_common_rules.md#origin-of-each-limit)) |
| erreur, for a gap | « écart » | an error is a mistake; a gap is a difference |
| erreur de prévision | « écart à la prévision » | same reason |
| respecté, non respecté | « déficit plus élevé que prévu de 0,97 point de PIB » | the figure says by how much, and the reader decides |
| % for a difference between two percentages | « point », « point de PIB » or « point de croissance » | a debt ratio that goes from 100 % to 103 % rises by 3 points |
| « points de PIB » for a level: a debt, a balance, a threshold | « % du PIB » | a level is a share of GDP; a point is the unit of a difference between two of them |
| the name of a government or a minister | the year of the budget | [no government is on the charts](tests_common_rules.md#no-government-on-the-charts) |

A label that comes from a table (a programme, a mission, a revenue line, a document) stays as the
source publishes it, also when it holds a word of these lists, because the reader must find the same
label in the file.

## Names of the columns of the CSV files

A reader who downloads a file sees the names of its columns without the page, so they follow the
words above, without accents and with underscores: « budget voté » gives `budget_vote_eur`, « écart
en % » gives `ecart_pct`. One thing has one name in all the files. The build takes the names from
`web/file_columns.py` ([Site framework](develop.md#download-of-the-rows)). Some names
differ from the words of the page, or say more:

| Column | What the page writes | Reason |
| --- | --- | --- |
| `budget_execute_eur` | « dépensé » or « encaissé » | one name for the two, because « Écarts marquants » holds spending and revenue in one column |
| `partie` | « budget général », « budgets annexes » and the other parts | the values stay the published codes (`BG`, `BA`, `CAS`, `CCF`), so a reader joins the file with the files of the State |
| `regle_a_points_pib`, `regle_b_points_pib`, `regle_c_points_croissance` | « Écart (points de PIB) », « Écart (points de croissance) » | « Écarts marquants » holds the three in one file, so the name says the rule |
| `entrees_moins_sorties_eur` | the note on the budget that does not balance | it is a difference between the two sides of the chart, and `ecart_eur` is the gap between the vote and the execution |
| `total_moins_somme_des_lignes_eur` | « Écart : total moins somme » | same reason; in the file of the three amounts, it is `montant_eur` minus `montant_avec_somme_des_lignes_eur` |
| `total_different_de_ses_lignes` | the mark on a total | the mark has no meaning outside the page; the cell is empty when the source does not give the lines, because nothing was compared |
| `budget_de_la_ligne` | « budget voté », « budget exécuté », « dernière loi rectificative ou de gestion » | the only labels of a source that the files change: two of the three (`LFI`, `Dernière LFR/LFG`) are acronyms, and the pages write these words |
| `taux_apparent_de_la_dette_fraction`, `croissance_du_pib_prix_compris_fraction` | a rate in % | the file keeps the values of the mart, where 0.02 is 2 % |

(judging-words)=
## Words that judge

These words say that a fact is good or bad, or give an intention to a person. The site does not use
them. The list goes in both directions, because a word that praises judges as much as a word that
blames. It is one block with one entry for each form, because the check of the texts of the site
reads it as one list and compares whole words, without regard to upper or lower case. An apostrophe,
`’` or `'`, separates two words: the check finds « effondrent » in « s’effondrent » and « échec » in
« l’échec ». It reads `JUDGING_WORDS` of `projects/public_finance/judging_words.py`, and a test
fails when that constant and this block differ.

```text
dérapage, dérapages, déraper, dérape, dérapent, dérapé, dérive, dérives, dériver, dérivé,
mensonge, mensonges, mensonger, mensongers, mensongère, mensongères, mentir, menti,
insincère, insincères, insincérité, trahison, trahir, trahi, promesse, promesses,
échec, échecs, échouer, échoué, fiasco, faillite, faillites, banqueroute,
gaspillage, gaspillages, gaspiller, gaspillé, gabegie, gâchis, laxisme, laxiste, laxistes,
irresponsable, irresponsables, scandale, scandales, scandaleux, scandaleuse, scandaleuses,
catastrophique, catastrophiques, désastre, désastres, désastreux, désastreuse, désastreuses,
explosion, explosions, exploser, explose, explosent, explosé, flambée, flambées,
envolée, envolées, envoler, envole, envolent, effondrement, effondrer, effondre, effondrent,
effondré, vertueux, vertueuse, vertueuses, meilleur, meilleure, meilleurs, meilleures,
pire, pires, mauvais, mauvaise, mauvaises, succès,
inquiétant, inquiétante, inquiétants, inquiétantes, alarmant, alarmante, alarmants, alarmantes,
rassurant, rassurante, rassurants, rassurantes, hélas, malheureusement, heureusement,
cadeau, cadeaux, énorme, énormes, colossal, colossale, colossales, colossaux,
abyssal, abyssale, abyssales, abyssaux, spectaculaire, spectaculaires, dramatique, dramatiques
```

Write the amount, the unit, the sign in words and the rule in their place. Examples:

| Do not write | Write |
| --- | --- |
| « Le déficit dérape en 2025. » | « En 2025, le déficit public est plus élevé de 0,97 point de PIB que dans le programme de stabilité d’avril 2024. » |
| « Une prévision de croissance mensongère. » | « Le projet de budget pour 2025 prévoyait une croissance de 1,1 %. Elle a été de 0,8 %. » |
| « Les recettes s’effondrent. » | « En 2024, les recettes nettes encaissées sont inférieures de 6,0 % aux recettes votées. » |

Two words that judge are not in the list, because official labels hold them, so a check would refuse
a text that only quotes its source: `catastrophe` (a tax of `state_revenue_lines` on natural
disasters) and `réussite` (the programme « Internats de la réussite » of `nomenclature`). No word of
the list is in a label of the tables that the site shows. Outside a label, the site does not use
these two either.
