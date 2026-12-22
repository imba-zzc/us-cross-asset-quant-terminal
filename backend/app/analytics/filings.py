"""Event-time accounting. Only facts already released enter the active ledger."""

from datetime import date, timedelta
from itertools import groupby

from ..models.valuation import FundamentalObservation


def events(rows):
    valid = [r for r in rows if r.available_date]
    return sorted(valid, key=lambda r: (*r.sequence(), r.source, r.value if hasattr(r, "value") else r.shares))


def combine(parts, value, method, start=None):
    last = max(parts, key=lambda o: o.sequence())
    return FundamentalObservation(
        period_start=start or parts[0].period_start,
        end_date=parts[0].end_date,
        value=value,
        currency=last.currency,
        filed_date=last.filed_date,
        available_at=last.available_at,
        available_date=last.available_date,
        accession_number=last.accession_number,
        statement_type=last.statement_type,
        source=method,
        revision_version="|".join(o.revision_version for o in parts),
        components=[o.model_dump() for o in parts],
    )


def duration_ttm(rows):
    ledger, emitted, results = {}, {}, []
    for _, batch in groupby(events(rows), key=lambda r: r.available_date):
        for row in batch:
            if row.period_start:
                ledger[
                    (date.fromisoformat(row.period_start), date.fromisoformat(row.end_date), row.currency)
                ] = row
        annual, ytd, quarters, current = {}, {}, {}, {}
        for (start, end, currency), row in sorted(ledger.items()):
            span = (end - start).days
            if 330 <= span <= 385:
                annual[end, currency] = (start, row)
                current[end, currency] = row
            elif 70 <= span <= 105 or 160 <= span <= 295:
                ytd[start, currency, span] = (end, row)
                if span <= 105:
                    quarters[end, currency] = (start, row)
        for (start, currency, span), (end, row) in ytd.items():
            prior = annual.get((start - timedelta(days=1), currency))
            if prior is None or (end, currency) in current:
                continue
            fy_start, fy = prior
            match = min(
                (
                    (abs(length - span), prev_end, prev)
                    for (s, c, length), (prev_end, prev) in ytd.items()
                    if s == fy_start
                    and c == currency
                    and abs(length - span) <= 15
                    and 330 <= (end - prev_end).days <= 385
                ),
                default=None,
            )
            if match:
                _, prev_end, prev = match
                current[end, currency] = combine(
                    [row, fy, prev],
                    row.value + fy.value - prev.value,
                    "ytd+fy-prior_ytd",
                    (prev_end + timedelta(days=1)).isoformat(),
                )
        for (end, currency), (start, row) in quarters.items():
            if (end, currency) in current:
                continue
            parts = [row]
            while len(parts) < 4 and (start - timedelta(days=1), currency) in quarters:
                start, q = quarters[start - timedelta(days=1), currency]
                parts.append(q)
            if len(parts) == 4 and 330 <= (end - start).days <= 385:
                current[end, currency] = combine(
                    parts, sum(p.value for p in parts), "four_quarters", start.isoformat()
                )
        for key, result in current.items():
            if emitted.get(key) != result:
                results.append(result)
                emitted[key] = result
    return results


def combined_revenue(interest, fees):
    ledger, out = {}, []
    interest_ids = {id(row) for row in interest}
    for row in events(interest + fees):
        side = 0 if id(row) in interest_ids else 1
        key = (row.end_date, row.currency)
        ledger[key, side] = row
        other = ledger.get((key, 1 - side))
        if other:
            out.append(combine([row, other], row.value + other.value, "bank_revenue"))
    return out
