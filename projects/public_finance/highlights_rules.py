"""The thresholds, exclusions and labels of the highlights, each with its reason.

`docs/highlights_rules.md` is the specification: it gives the source of each figure and the number
of entries that other thresholds would give. "More than" is strict everywhere: a figure equal to a
threshold gives no entry. The threshold of rule 4, more than 1 euro, is not here: the check of the
totals applies it (`TOLERANCE_EUR` of `totals_check`), and rule 4 reads its mark.
"""

from decimal import Decimal

from projects.public_finance.revenue_balance import NON_TAX_TOTAL
from projects.public_finance.totals_check import TAX_LINES

#: The number of each rule in the specification.
FAR_FROM_VOTE = 1
REVENUE_FAR_FROM_FORECAST = 2
RULES_DISAGREE = 3
TOTAL_UNLIKE_LINES = 4
NO_VOTED_CREDITS = 5
#: The order of the entries. Rule 4 comes last, because it finds errors of a file and not facts of
#: the budget, so the site shows it in a block of its own.
RULE_ORDER = (
    FAR_FROM_VOTE,
    REVENUE_FAR_FROM_FORECAST,
    RULES_DISAGREE,
    NO_VOTED_CREDITS,
    TOTAL_UNLIKE_LINES,
)

#: Rules 1 and 2 (a line of revenue), in per cent of the voted amount. The LOLF lets the government
#: move 2 % of the credits of a programme and carry over 3 % (articles 12 and 15), so a gap of 5 %
#: can come from ordinary management; 10 % is twice that. Both sides of the budget use one figure.
GAP_PERCENT = 10.0
#: Rules 1 and 5, in euros. A percent alone lists small programmes: this floor leaves out half of
#: the gaps above 10 %, but only 4 % of their euros. Rule 5 has no percent and takes the same
#: floor, so that no number is chosen after its results are seen.
GAP_EUR = Decimal(100_000_000)
#: Rule 1, in years running. One year can have one cause, such as a crisis or a late payment; a
#: gap in each of three years does not come from one year alone.
SERIES_YEARS = 3
#: Rule 1. The two reserves of the mission « Crédits non répartis »: the LOLF (article 7, I) makes
#: them to be spread over the other programmes, so their gap is their normal use.
RESERVE_PROGRAMMES = ("551", "552")

#: Rule 2, the total of a year, in points of GDP: the size that the LOLF calls important for the
#: balance of one year (article 62, II). Its use for revenue is a choice of the project.
REVENUE_TOTAL_POINTS = 0.5
#: Rule 2, the lines: those that the file gives, with a forecast, for each year. The fonds de
#: concours have a voted amount of 0 before 2024, and the levies are money that the State passes on.
REVENUE_LINES = (*TAX_LINES, NON_TAX_TOTAL)

#: Rule 3, in points: one figure above it and one below its opposite. The same size of article 62,
#: because a sign alone says nothing (a gap of 0.02 point has one).
DISAGREEMENT_POINTS = 0.5

#: Rule 5, by year: the budget parts for which the tables have no voted amount, so that « no row »
#: does not say that the law gave no credits.
PARTS_WITH_NO_VOTE_IN_SOURCE = {2015: ("CAS", "BA")}
#: Rule 5, by year: the programmes that the voted amounts lack or give under another code, because
#: those of 2010 come from the file of the law for 2011.
PROGRAMMES_WITH_NO_VOTE_IN_SOURCE = {
    2010: ("171", "210", "213", "311", "312", "315", "316", "317", "318", "722")
}

#: Labels of a programme whose credits do not measure a service that costs more or less than its
#: vote: the accounts that hold the loans and advances of the State (LOLF, article 24), and the
#: programme of its guarantees. The entry stays in the list, with its label.
LOANS_AND_ADVANCES = "loans_and_advances"
GUARANTEES = "guarantees"
LOANS_PART = "CCF"
GUARANTEES_PROGRAMME = "114"

#: The page of the site that shows the figures of each rule: its path without `.html`.
PAGES = {
    FAR_FROM_VOTE: "depenses",
    REVENUE_FAR_FROM_FORECAST: "recettes-et-solde",
    RULES_DISAGREE: "budget-execute",
    TOTAL_UNLIKE_LINES: "recettes-et-solde",
    NO_VOTED_CREDITS: "depenses",
}
