"""The French words that judge, which the texts of project 2 do not use."""

JUDGING_WORDS = frozenset(
    """
    dérapage dérapages déraper dérape dérapent dérapé dérive dérives dériver dérivé mensonge
    mensonges mensonger mensongers mensongère mensongères mentir menti insincère insincères
    insincérité trahison trahir trahi promesse promesses échec échecs échouer échoué fiasco
    faillite faillites banqueroute gaspillage gaspillages gaspiller gaspillé gabegie gâchis
    laxisme laxiste laxistes irresponsable irresponsables scandale scandales scandaleux
    scandaleuse scandaleuses catastrophique catastrophiques désastre désastres désastreux
    désastreuse désastreuses explosion explosions exploser explose explosent explosé flambée
    flambées envolée envolées envoler envole envolent effondrement effondrer effondre
    effondrent effondré vertueux vertueuse vertueuses meilleur meilleure meilleurs meilleures
    pire pires mauvais mauvaise mauvaises succès inquiétant inquiétante inquiétants
    inquiétantes alarmant alarmante alarmants alarmantes rassurant rassurante rassurants
    rassurantes hélas malheureusement heureusement cadeau cadeaux énorme énormes colossal
    colossale colossales colossaux abyssal abyssale abyssales abyssaux spectaculaire
    spectaculaires dramatique dramatiques
    """.split()
)
"""The list « Words that judge » of `docs/wording_rules.md`, one entry for each form.

A check compares whole words in lower case, and an apostrophe separates two words. A label that the
source publishes stays as it is, also when it holds one of them.
"""
