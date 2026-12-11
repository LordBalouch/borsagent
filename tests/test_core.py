"""Tests that need no downloads: the parsing, the choices of value, the tools and the agent loop
run on small, made-up data."""

import pytest

from borsagent.ask import ask
from borsagent.build import pick, read_filing
from borsagent.sectors import named_sectors, rule
from borsagent.sources import chosen
from borsagent.tools import Store, ToolError, run

Y = "2024-01-01T00:00:00/2025-01-01T00:00:00"
END = "2025-01-01T00:00:00"


def fact(concept, value, period=Y, unit="iso4217:USD", **extra):
    return {"value": value, "dimensions": {"concept": f"ifrs-full:{concept}", "entity": "x",
                                           "period": period, "unit": unit, **extra}}  # fmt: skip


def test_read_filing_keeps_the_report_year_without_breakdowns():
    raw = {"facts": {
        "a": fact("Revenue", "1000"),
        "b": fact("Revenue", "900", period="2023-01-01T00:00:00/2024-01-01T00:00:00"),
        "c": fact("Revenue", "400", **{"ifrs-full:SegmentsAxis": "x:Salmon"}),
        "d": fact("Equity", "300", period=END),
        "e": fact("Equity", "250", period="2024-01-01T00:00:00"),
        "f": fact("Revenue", "250", period="2024-10-01T00:00:00/2025-01-01T00:00:00"),
    }}  # fmt: skip
    parsed = read_filing(raw, "2024-12-31")
    assert parsed["facts"]["Revenue"] == {(1000.0, "iso4217:USD")}
    assert parsed["facts"]["Equity"] == {(300.0, "iso4217:USD")}
    assert parsed["currency"] == "USD"


def test_pick_uses_the_report_currency_the_first_concept_and_derives_debt():
    facts = {
        "RevenueFromContractsWithCustomers": {(80.0, "iso4217:NOK")},
        "Revenue": {(100.0, "iso4217:NOK"), (10.0, "iso4217:USD")},
        "Equity": {(40.0, "iso4217:NOK")},
        "Assets": {(140.0, "iso4217:NOK")},
    }
    out, problems = pick(facts, "NOK")
    assert out["driftsinntekter"] == {"verdi": 100.0, "konsept": "Revenue"}
    assert out["gjeld"]["verdi"] == 100.0 and out["gjeld"]["konsept"].startswith("utledet")
    assert problems == []


def test_pick_reports_two_values_for_one_concept():
    _, problems = pick({"Equity": {(1.0, "iso4217:NOK"), (2.0, "iso4217:NOK")}}, "NOK")
    assert problems == ["Equity: 2 ulike verdier"]


def test_chosen_keeps_one_filing_per_company_and_year_with_fewest_errors():
    def f(i, errors, added, url="u"):
        return {"id": i, "attributes": {"period_end": "2024-12-31", "json_url": url,
                                        "error_count": errors, "date_added": added},
                "relationships": {"entity": {"data": {"id": "1"}}}}  # fmt: skip

    rows = chosen({"filings": [f("1", 3, "2025-05"), f("2", 0, "2025-04"),
                               f("3", 0, "2025-03"), f("4", 0, "2025-06", url=None)]})  # fmt: skip
    assert [r["id"] for r in rows] == ["2"]


def test_sector_rule_uses_the_longest_prefix_and_skips_holding_companies():
    assert rule("03.211") == "Sjømat"
    assert rule("10.201") == "Sjømat"
    assert rule("64.190") == "Bank, finans og forsikring"
    assert rule("64.201") is None
    assert rule(None) is None


@pytest.fixture
def store():
    def row(lei, year, currency, **figures):
        return {
            "lei": lei,
            "aar": year,
            "valuta": currency,
            "kilde": f"https://x/{lei}/{year}",
            "tall": {k: {"verdi": v * 1e6, "konsept": k} for k, v in figures.items()},
        }

    companies = {
        "L1": {"lei": "L1", "navn": "LAKS ASA", "land": "NO", "aar": [2023, 2024]},
        "L2": {"lei": "L2", "navn": "LAKS HOLDING AS", "land": "NO", "aar": [2024]},
        "S1": {"lei": "S1", "navn": "SKIP LTD", "land": "BM", "aar": [2024]},
    }
    rows = [
        row("L1", 2023, "NOK", driftsinntekter=100, driftsresultat=10, egenkapital=50, eiendeler=100),
        row("L1", 2024, "NOK", driftsinntekter=200, driftsresultat=50, egenkapital=60, eiendeler=120),
        row("L2", 2024, "NOK", driftsinntekter=50, driftsresultat=-5, egenkapital=-10, eiendeler=40),
        row("S1", 2024, "USD", driftsinntekter=10, driftsresultat=3, egenkapital=5, eiendeler=20),
    ]  # fmt: skip
    fx = {"USD": {"2024": {"snitt": 10.0, "slutt": 11.0}}}
    short = {
        "oppdatert": "2026-12-07",
        "aksjer": [
            {
                "isin": "X",
                "navn": "SKIP LTD",
                "lei": "S1",
                "historikk": [["2026-01-01", 2.0], ["2026-12-07", 1.5]],
                "aktive": [{"hvem": "FOND", "andel": 1.5, "dato": "2026-12-07"}],
            }
        ],
    }
    sectors = {"L1": {"sektor": "Sjømat"}, "L2": {"sektor": "Sjømat"}, "S1": {"sektor": "Shipping"}}
    store = Store(companies, rows, fx, short, sectors)
    for r in rows:
        store.by_company.setdefault(r["lei"], {})[r["aar"]] = r
    return store  # fmt: skip


def test_company_lookup_takes_part_of_a_name_and_refuses_when_several_fit(store):
    assert run(store, "company_figures", {"company": "skip"})["selskap"] == "SKIP LTD"
    assert run(store, "company_figures", {"company": "laks asa"})["selskap"] == "LAKS ASA"
    with pytest.raises(ToolError, match="flere"):
        run(store, "company_figures", {"company": "laks"})


def test_figures_convert_flows_at_the_average_and_balances_at_the_year_end_rate(store):
    out = run(
        store, "company_figures", {"company": "skip", "items": ["driftsinntekter", "egenkapital"]}
    )
    assert out["tall"]["driftsinntekter"]["mill_usd"] == 10.0
    assert out["tall"]["driftsinntekter"]["mill_nok"] == 100.0
    assert out["tall"]["egenkapital"]["mill_nok"] == 55.0


def test_a_missing_year_or_unknown_argument_is_an_error_not_a_guess(store):
    with pytest.raises(ToolError, match="2023, 2024"):
        run(store, "key_ratios", {"company": "laks asa", "year": 2019})
    with pytest.raises(ToolError, match="Ukjent argument"):
        run(store, "key_ratios", {"company": "laks asa", "price": 1})


def test_ratios_skip_negative_equity_and_compare_ranks_in_nok(store):
    ratios = run(store, "key_ratios", {"company": "LAKS HOLDING"})["nøkkeltall"]
    assert ratios["egenkapitalavkastning"]["verdi"] is None
    assert ratios["driftsmargin"]["verdi"] == -10.0
    top = run(store, "compare", {"metric": "driftsinntekter", "year": 2024, "sector": "alle"})
    assert [r["selskap"] for r in top["rangert"]] == ["LAKS ASA", "SKIP LTD", "LAKS HOLDING AS"]
    sea = run(
        store,
        "compare",
        {"metric": "driftsmargin", "sector": "sjø", "order": "lavest", "year": 2024},
    )
    assert sea["rangert"][0] == {"selskap": "LAKS HOLDING AS", "sektor": "Sjømat", "verdi": -10.0}


def test_history_and_short(store):
    assert run(store, "history", {"company": "laks asa", "metric": "driftsmargin"})["per_år"] == {
        2023: 10.0,
        2024: 25.0,
    }
    s = run(store, "short_interest", {"company": "skip"})
    assert s["sum_shortet_prosent"] == 1.5 and s["høyeste"]["prosent"] == 2.0
    assert run(store, "short_interest", {"company": "laks asa"})["i_registeret"] is False


def test_the_agent_is_sent_back_once_when_it_gives_numbers_without_looking_up(store):
    replies = iter([
        {"content": "LAKS ASA hadde 300 millioner."},
        {"tool_calls": [{"function": {"name": "company_figures",
                                      "arguments": {"company": "laks asa"}}}]},
        {"content": "LAKS ASA hadde 200 millioner i driftsinntekter i 2024."},
    ])  # fmt: skip
    answer = ask("Omsetning LAKS ASA?", store=store, chat=lambda m, t: next(replies))
    assert answer.text.startswith("LAKS ASA hadde 200")
    assert answer.lookups[0].result["tall"]["driftsinntekter"]["mill_nok"] == 200.0


def test_numbers_are_read_as_a_norwegian_writes_them():
    from borsagent.eval_ask import has, numbers, untraced

    assert numbers("1 234,5 mill. og 12,3 % og 1.234 og 3.5 og −7") == [
        1234.5,
        12.3,
        1234.0,
        3.5,
        -7.0,
    ]
    assert has("omsetningen var 5,6 milliarder", 5612.0)
    assert not has("omsetningen var 5,9 milliarder", 5612.0)
    lookups = [{"result": {"verdi": 12.34}}]
    assert untraced(
        "Marginen var 12,3 % i 2024 for 3 selskaper, mot 17,0 før.", lookups, {}, ""
    ) == [17.0]


def test_a_number_still_without_source_after_one_nudge_is_marked(store):
    replies = iter([
        {"tool_calls": [{"function": {"name": "company_figures",
                                      "arguments": {"company": "laks asa", "items": ["eps"]}}}]},
        {"content": "Resultat per aksje var 1,85."},
        {"content": "Resultat per aksje var 1,85 kroner."},
    ])  # fmt: skip
    answer = ask("EPS LAKS ASA?", store=store, chat=lambda m, t: next(replies))
    assert answer.text.endswith("(Merk: 1,85 kunne ikke spores til et oppslag.)")


def test_metric_names_are_understood_the_way_a_model_writes_them(store):
    for name in ("resultat_per_aksje", "Omsetning", "driftsinntekt", "EK-andel"):
        out = run(store, "history", {"company": "laks asa", "metric": name})
        assert out["tall"] in ("eps", "driftsinntekter", "egenkapitalandel")


def test_numbers_with_a_narrow_no_break_space_as_thousands_separator():
    from borsagent.trace import numbers

    assert numbers("5 566,4 mill. EUR og 1 114 880 mill. NOK") == [5566.4, 1114880.0]


def test_dates_are_checked_whole_whatever_the_dash():
    from borsagent.trace import untraced

    results = [{"dato": "2026-12-07", "andel": 3.56}]
    assert untraced("Shortet 3,56 % (2026‑12‑07).", results) == []
    assert untraced("Shortet 3,56 % per 2026‑12‑04.", results) == ["2026-12-04"]


def test_compare_needs_a_sector_or_alle(store):
    # gpt-oss sent sector "" for "Hvilket rederi ...", got every company back and named one
    # that is not a shipping company. Now the sector must be named, or "alle" for every company.
    for args in ({"metric": "driftsmargin", "year": 2024},
                 {"metric": "driftsmargin", "year": 2024, "sector": ""},
                 {"metric": "driftsmargin", "year": 2024, "sector": "  "}):  # fmt: skip
        with pytest.raises(ToolError, match="sector mangler"):
            run(store, "compare", args)
    every = run(store, "compare", {"metric": "driftsmargin", "year": 2024, "sector": "Alle"})
    assert every["sektor"] == "alle" and len(every["rangert"]) == 3


def test_a_question_that_names_a_sector_sends_alle_back_once(store):
    alle = {"metric": "driftsmargin", "year": 2024, "sector": "alle"}
    call = lambda args: {"tool_calls": [{"function": {"name": "compare", "arguments": args}}]}  # noqa: E731
    replies = iter([call(alle), call({**alle, "sector": "Shipping"}),
                    {"content": "SKIP LTD hadde 30 % driftsmargin i 2024."}])  # fmt: skip
    answer = ask("Hvilket rederi hadde høyest driftsmargin i 2024?", store=store,
                 chat=lambda m, t: next(replies))  # fmt: skip
    first, second = answer.lookups
    assert "«rederi»" in first.error and "«Shipping»" in first.error and first.result is None
    assert second.result["rangert"][0]["selskap"] == "SKIP LTD"

    # Only once: "alle" a second time is taken as meant.
    replies = iter([call(alle), call(alle), {"content": "LAKS ASA hadde 25 %."}])
    answer = ask("Hvilket rederi hadde høyest driftsmargin i 2024?", store=store,
                 chat=lambda m, t: next(replies))  # fmt: skip
    assert answer.lookups[0].error and answer.lookups[1].result["sektor"] == "alle"

    # A question without a sector word ranks every company at once.
    replies = iter([call(alle), {"content": "LAKS ASA hadde 25 %."}])
    answer = ask("Hvem hadde høyest driftsmargin i 2024?", store=store,
                 chat=lambda m, t: next(replies))  # fmt: skip
    assert answer.lookups[0].result["sektor"] == "alle"


def test_sector_words_skip_norges_bank():
    assert named_sectors("Hvilket tankrederi tjente mest?") == {"Shipping": "tankrederi"}
    assert named_sectors("Omregnet med Norges Banks kurs?") == {}
    assert named_sectors("Hvilket bioteknologiselskap ...") == {
        "Helse og bioteknologi": "bioteknologiselskap"
    }


def test_a_value_outside_a_fixed_list_is_an_error_not_a_default(store):
    with pytest.raises(ToolError, match="høyest, lavest"):
        run(store, "compare", {"metric": "egenkapitalandel", "order": "asc", "year": 2024})
