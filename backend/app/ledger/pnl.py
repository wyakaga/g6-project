from __future__ import annotations

from collections import defaultdict

from app.ledger.categories import BY_NAME, PNL_GROUPS, group_of

from app.closing.state import Invariant, LedgerEntry, Transaction

INCOME_GROUPS = ("revenue", "other_income")


def build_ledger(transactions: list[Transaction]) -> list[LedgerEntry]:
    return [
        LedgerEntry(
            id=t["id"],
            date=t["date"],
            account=t["account"],
            direction=t["direction"],
            amount=t["amount"],
            category=t["category"] or "Lain-lain",
            group=group_of(t["category"]),
            description=t["description"],
            category_source=t["category_source"] or "fallback",
            confidence=t["confidence"] or 0.0,
            evidence_ids=t["evidence_ids"],
            bank_line_id=t["bank_line_id"],
        )
        for t in sorted(transactions, key=lambda t: (t["date"], t["account"], t["id"]))
    ]


def signed(entry: LedgerEntry) -> int:
    return entry["amount"] if entry["direction"] == "in" else -entry["amount"]


def group_amount(entry: LedgerEntry) -> int:
    return signed(entry) if entry["group"] in INCOME_GROUPS else -signed(entry)


def compute_pnl(ledger: list[LedgerEntry]) -> dict:
    by_category: dict[str, int] = defaultdict(int)
    by_group: dict[str, int] = defaultdict(int)
    outside: dict[str, int] = defaultdict(int)
    for e in ledger:
        if e["group"] in PNL_GROUPS:
            by_category[e["category"]] += group_amount(e)
            by_group[e["group"]] += group_amount(e)
        else:
            outside[e["group"]] += signed(e)
    gross = by_group["revenue"] - by_group["cogs"]
    operating = gross - by_group["opex"]
    net = (
        operating
        + by_group["other_income"]
        - by_group["other_expense"]
        - by_group["tax"]
    )
    return {
        "revenue": by_group["revenue"],
        "cogs": by_group["cogs"],
        "gross_profit": gross,
        "opex": by_group["opex"],
        "operating_profit": operating,
        "other_income": by_group["other_income"],
        "other_expense": by_group["other_expense"],
        "tax": by_group["tax"],
        "net_profit": net,
        "by_category": dict(sorted(by_category.items(), key=lambda kv: -abs(kv[1]))),
        "outside_pnl": dict(outside),
        "entries": len(ledger),
    }


def check_invariants(
    ledger: list[LedgerEntry], pnl: dict, summaries: list[dict]
) -> list[Invariant]:
    from_categories = sum(
        v if BY_NAME[c].group in INCOME_GROUPS else -v
        for c, v in pnl["by_category"].items()
    )
    from_ledger = sum(signed(e) for e in ledger if e["group"] in PNL_GROUPS)
    invariants = [
        Invariant(
            name="categories_sum_to_net",
            passed=from_categories == pnl["net_profit"],
            detail=f"categories {from_categories:,} vs net {pnl['net_profit']:,}",
        ),
        Invariant(
            name="ledger_sum_to_net",
            passed=from_ledger == pnl["net_profit"],
            detail=f"ledger {from_ledger:,} vs net {pnl['net_profit']:,}",
        ),
    ]
    for summary in summaries:
        account = summary["account"]
        movement = sum(
            signed(e) for e in ledger if e["account"] == account and e["bank_line_id"]
        )
        expected = summary["closing_balance"] - summary["opening_balance"]
        invariants.append(
            Invariant(
                name=f"bank_movement_{account}",
                passed=movement == expected,
                detail=f"{account}: ledger {movement:+,} vs statement {expected:+,}",
            )
        )
    return invariants
