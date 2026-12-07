"""The money rules of group expenses, as plain functions on whole paise: dividing a bill, working out who is owed, and the fewest payments that settle a group."""


class SplitError(ValueError):
    pass


def _largest_remainder(total: int, weights: dict[int, float]) -> dict[int, int]:
    """Divide `total` paise in proportion to the weights so the parts add up to exactly `total` (the paise left over go to the largest fractions)."""
    whole = sum(weights.values())
    if whole <= 0:
        raise SplitError("The shares must add up to more than zero.")
    raw = {u: total * w / whole for u, w in weights.items()}
    out = {u: int(v) for u, v in raw.items()}
    left = total - sum(out.values())
    for u in sorted(raw, key=lambda k: (-(raw[k] - out[k]), k))[:left]:
        out[u] += 1
    return out


def split_amount(total: int, split_type: str, entries: dict[int, float]) -> dict[int, int]:
    """What each person owes. `entries` maps a user id to what was typed for them: nothing for 'equal', paise for 'exact', a percentage for 'percent', a share count for 'shares'."""
    if total <= 0:
        raise SplitError("The amount must be more than zero.")
    if not entries:
        raise SplitError("Choose at least one person to share it with.")
    if split_type == "equal":
        return _largest_remainder(total, {u: 1.0 for u in entries})
    if any(v < 0 for v in entries.values()):
        raise SplitError("Amounts cannot be negative.")
    if split_type == "exact":
        got = {u: int(round(v)) for u, v in entries.items()}
        if sum(got.values()) != total:
            diff = total - sum(got.values())
            raise SplitError(f"The amounts add up to {abs(diff) / 100:.2f} {'less' if diff > 0 else 'more'} than the bill.")
        return got
    if split_type == "percent":
        if abs(sum(entries.values()) - 100) > 0.01:
            raise SplitError(f"The percentages add up to {sum(entries.values()):g}, not 100.")
        return _largest_remainder(total, entries)
    if split_type == "shares":
        return _largest_remainder(total, entries)
    raise SplitError("The split must be equal, exact, percent or shares.")


def check_payers(total: int, payers: dict[int, int]) -> None:
    if not payers or any(v <= 0 for v in payers.values()):
        raise SplitError("Say who paid, and how much each person paid.")
    if sum(payers.values()) != total:
        diff = total - sum(payers.values())
        raise SplitError(f"The payments add up to {abs(diff) / 100:.2f} {'less' if diff > 0 else 'more'} than the bill.")


def balances(expenses: list[tuple[dict[int, int], dict[int, int]]], settlements: list[tuple[int, int, int]]) -> dict[int, int]:
    """Net paise per person: positive means the group owes them, negative means they owe the group.
    expenses: (payers {user: paid}, shares {user: owed}); settlements: (who paid, who received, amount) that were confirmed."""
    net: dict[int, int] = {}
    for payers, shares in expenses:
        for u, v in payers.items():
            net[u] = net.get(u, 0) + v
        for u, v in shares.items():
            net[u] = net.get(u, 0) - v
    for frm, to, amount in settlements:
        net[frm] = net.get(frm, 0) + amount
        net[to] = net.get(to, 0) - amount
    return net


def simplify(net: dict[int, int]) -> list[tuple[int, int, int]]:
    """The fewest payments (who pays whom how much) that bring everyone to zero: the biggest debtor pays the biggest creditor until nobody owes."""
    debtors = sorted(([u, -v] for u, v in net.items() if v < 0), key=lambda x: (-x[1], x[0]))
    creditors = sorted(([u, v] for u, v in net.items() if v > 0), key=lambda x: (-x[1], x[0]))
    out, i, j = [], 0, 0
    while i < len(debtors) and j < len(creditors):
        pay = min(debtors[i][1], creditors[j][1])
        out.append((debtors[i][0], creditors[j][0], pay))
        debtors[i][1] -= pay
        creditors[j][1] -= pay
        if debtors[i][1] == 0:
            i += 1
        if creditors[j][1] == 0:
            j += 1
    return out
