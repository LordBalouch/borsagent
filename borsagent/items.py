"""The figures the agent can look up, with their IFRS names, and the ratios built from them.

An annual report in ESEF format tags each number with a concept from the IFRS taxonomy, such
as `ifrs-full:Revenue`. Companies do not all use the same concept for the same thing, so each
item lists the concepts we accept, in order of preference. The concept actually used is kept
with every number, so any figure can be traced back to the report.

`kind` says what the number is: a flow over the year (`year`) or a balance on the last day
(`end`). That decides which exchange rate converts it to NOK: the year's average for flows,
the rate on the last day for balances.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    key: str
    label: str
    kind: str  # "year" or "end"
    concepts: tuple[str, ...]
    note: str = ""


ITEMS = [
    Item("driftsinntekter", "Driftsinntekter (omsetning)", "year",
         ("Revenue", "RevenueFromContractsWithCustomers", "RevenueAndOperatingIncome"),
         "Banker og forsikring har ofte ikke dette tallet; de har renteinntekter og premier. "
         "Noen selskaper merker omsetningen med et eget begrep; da mangler tallet her."),
    Item("driftsresultat", "Driftsresultat", "year", ("ProfitLossFromOperatingActivities",)),
    Item("resultat_for_skatt", "Resultat før skatt", "year", ("ProfitLossBeforeTax",)),
    Item("skatt", "Skattekostnad", "year",
         ("IncomeTaxExpenseContinuingOperations", "IncomeTaxExpense")),
    Item("aarsresultat", "Årsresultat", "year", ("ProfitLoss",)),
    Item("resultat_eiere", "Årsresultat til eierne av morselskapet", "year",
         ("ProfitLossAttributableToOwnersOfParent",)),
    Item("lonnskostnad", "Lønnskostnad", "year", ("EmployeeBenefitsExpense",)),
    Item("avskrivninger", "Av- og nedskrivninger", "year",
         ("DepreciationAndAmortisationExpense",
          "DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss",
          "DepreciationExpense")),
    Item("finanskostnader", "Finanskostnader", "year", ("FinanceCosts",)),
    Item("renteinntekter", "Renteinntekter (banker)", "year",
         ("RevenueFromInterest", "InterestRevenueCalculatedUsingEffectiveInterestMethod")),
    Item("netto_renteinntekter", "Netto renteinntekter (banker)", "year",
         ("InterestRevenueExpense",)),
    Item("eps", "Resultat per aksje", "year",
         ("BasicEarningsLossPerShare", "BasicAndDilutedEarningsLossPerShare"),
         "Per aksje, ikke i millioner."),
    Item("eiendeler", "Sum eiendeler", "end", ("Assets",)),
    Item("omlopsmidler", "Omløpsmidler", "end", ("CurrentAssets",)),
    Item("kontanter", "Kontanter og kontantekvivalenter", "end", ("CashAndCashEquivalents",)),
    Item("egenkapital", "Sum egenkapital", "end", ("Equity",)),
    Item("gjeld", "Sum gjeld", "end", ("Liabilities",),
         "Mange selskaper merker ikke sum gjeld; da regnes den ut som eiendeler minus egenkapital."),
    Item("kortsiktig_gjeld", "Kortsiktig gjeld", "end", ("CurrentLiabilities",)),
    Item("langsiktig_gjeld", "Langsiktig gjeld", "end", ("NoncurrentLiabilities",)),
    Item("kontantstrom_drift", "Kontantstrøm fra drift", "year",
         ("CashFlowsFromUsedInOperatingActivities",)),
    Item("kontantstrom_investering", "Kontantstrøm fra investeringer", "year",
         ("CashFlowsFromUsedInInvestingActivities",)),
    Item("utbytte_betalt", "Utbetalt utbytte", "year",
         ("DividendsPaidClassifiedAsFinancingActivities", "DividendsPaid",
          "DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities")),
]  # fmt: skip

BY_KEY = {item.key: item for item in ITEMS}
CONCEPTS = {c for item in ITEMS for c in item.concepts} | {"EquityAndLiabilities"}


@dataclass(frozen=True)
class Ratio:
    key: str
    label: str
    top: str
    bottom: str
    note: str = ""


RATIOS = [
    Ratio("driftsmargin", "Driftsmargin", "driftsresultat", "driftsinntekter"),
    Ratio("resultatmargin", "Resultatmargin", "aarsresultat", "driftsinntekter"),
    Ratio("egenkapitalandel", "Egenkapitalandel", "egenkapital", "eiendeler"),
    Ratio("gjeldsgrad", "Gjeldsgrad", "gjeld", "egenkapital", "Gjeld delt på egenkapital."),
    Ratio("egenkapitalavkastning", "Egenkapitalavkastning", "aarsresultat", "egenkapital",
          "Årsresultat delt på egenkapitalen ved årets slutt."),
    Ratio("likviditetsgrad", "Likviditetsgrad 1", "omlopsmidler", "kortsiktig_gjeld"),
    Ratio("kontantandel_av_resultat", "Kontantstrøm fra drift / årsresultat",
          "kontantstrom_drift", "aarsresultat"),
]  # fmt: skip

RATIO_BY_KEY = {r.key: r for r in RATIOS}
