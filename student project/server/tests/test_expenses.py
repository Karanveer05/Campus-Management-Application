"""Expenses: the money rules (splitting, balances, the fewest payments) and the group and personal expense API."""
import random
from datetime import date, timedelta

import pytest

from app.services import splitwise as sw
from tests.conftest import register_student, register_teacher


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


# ---------------------------------------------------------------------------------- the money rules
def test_an_equal_split_always_adds_up_to_the_bill_to_the_paisa():
    assert sw.split_amount(10000, "equal", {1: 0, 2: 0, 3: 0}) == {1: 3334, 2: 3333, 3: 3333}
    assert sw.split_amount(1, "equal", {1: 0, 2: 0}) == {1: 1, 2: 0}


def test_exact_percent_and_share_splits():
    assert sw.split_amount(30000, "exact", {1: 20000, 2: 10000}) == {1: 20000, 2: 10000}
    assert sw.split_amount(60000, "percent", {1: 50, 2: 30, 3: 20}) == {1: 30000, 2: 18000, 3: 12000}
    assert sw.split_amount(9000, "shares", {1: 2, 2: 1}) == {1: 6000, 2: 3000}
    assert sum(sw.split_amount(10001, "percent", {1: 33.33, 2: 33.33, 3: 33.34}).values()) == 10001
    for bad, msg in (({1: 20000, 2: 9000}, "less"), ({1: 20000, 2: 11000}, "more")):
        with pytest.raises(sw.SplitError, match=msg):
            sw.split_amount(30000, "exact", bad)
    with pytest.raises(sw.SplitError, match="not 100"):
        sw.split_amount(1000, "percent", {1: 50, 2: 30})
    for args in ((0, "equal", {1: 0}), (100, "equal", {}), (100, "magic", {1: 1}), (100, "shares", {1: 0, 2: 0}), (100, "exact", {1: -5, 2: 105})):
        with pytest.raises(sw.SplitError):
            sw.split_amount(*args)


def test_payers_must_add_up_to_the_bill():
    sw.check_payers(1000, {1: 600, 2: 400})
    for payers in ({}, {1: 500}, {1: 700, 2: 400}, {1: 1000, 2: 0}):
        with pytest.raises(sw.SplitError):
            sw.check_payers(1000, payers)


@pytest.mark.parametrize("seed", range(40))
def test_random_groups_always_split_exactly_and_settle_in_few_payments(seed):
    rnd = random.Random(seed)
    people = list(range(1, rnd.randint(2, 7) + 1))
    exps = []
    for _ in range(rnd.randint(1, 12)):
        total = rnd.randint(1, 500_000)
        who = rnd.sample(people, rnd.randint(1, len(people)))
        kind = rnd.choice(["equal", "percent", "shares"])
        entries = {u: 0 if kind == "equal" else rnd.randint(1, 5) for u in who}
        if kind == "percent":
            cuts = sorted(rnd.sample(range(1, 100), len(who) - 1)) if len(who) > 1 else []
            entries = {u: b - a for u, a, b in zip(who, [0] + cuts, cuts + [100])}
        shares = sw.split_amount(total, kind, entries)
        assert sum(shares.values()) == total and all(v >= 0 for v in shares.values())
        payer = rnd.choice(people)
        exps.append(({payer: total}, shares))
    net = sw.balances(exps, [])
    assert sum(net.values()) == 0
    pays = sw.simplify(net)
    assert len(pays) <= max(0, len([v for v in net.values() if v]) - 1)
    settled = sw.balances(exps, pays)
    assert all(v == 0 for v in settled.values())


# ---------------------------------------------------------------------------------- groups through the API
@pytest.fixture()
def trio(client):
    a = register_student(client, 1, branch="cse", year=3, section="a", name="Asha Verma")
    b = register_student(client, 2, branch="cse", year=3, section="a", name="Bhavna Singh")
    c = register_student(client, 3, branch="ece", year=2, section="b", name="Chirag Mehta")
    return client, a, b, c


def uid(t):
    return t["user"]["id"]


def make_group(c, a, b, cc):
    gid = c.post("/api/expenses/groups", json={"name": "Flat 4B", "user_ids": [uid(b), uid(cc)]}, headers=H(a)).json()["id"]
    for t in (b, cc):
        assert c.post(f"/api/expenses/invites/{gid}/accept", headers=H(t)).status_code == 200
    return gid


def expense(c, who, gid, amount, people, split="equal", payers=None, **over):
    body = {"title": "Dinner", "amount": amount, "day": date.today().isoformat(), "split_type": split, "participants": [{"user_id": u, "value": v} for u, v in people], **over}
    if payers:
        body["payers"] = [{"user_id": u, "amount": x} for u, x in payers]
    return c.post(f"/api/expenses/groups/{gid}/expenses", json=body, headers=H(who))


def test_finding_classmates_by_name_department_year_and_roll_number(trio):
    c, a, b, cc = trio
    find = lambda **q: c.get("/api/expenses/students", params=q, headers=H(a)).json()
    assert find()["items"] == [] and find(q="b")["items"] == [] and find(q="b")["hint"]                         # a search needs a word or a filter
    assert [s["name"] for s in find(q="bhav")["items"]] == ["Bhavna Singh"]
    assert [s["name"] for s in find(department="ece")["items"]] == ["Chirag Mehta"]
    assert [s["name"] for s in find(year=3)["items"]] == ["Bhavna Singh"]                                       # never the searcher
    hit = find(q="c3")["items"][0]
    assert hit["name"] == "Chirag Mehta" and hit["crn_tail"] == "C3"[-3:] and "email" not in hit and "phone" not in hit
    t = register_teacher(c, 1)
    assert c.get("/api/expenses/students", params={"q": "ab"}, headers=H(t)).status_code == 403


def test_an_invitation_must_be_accepted_before_the_student_is_in_the_group(trio):
    c, a, b, cc = trio
    gid = c.post("/api/expenses/groups", json={"name": "Trip", "user_ids": [uid(b)]}, headers=H(a)).json()["id"]
    mine = c.get("/api/expenses/groups", headers=H(b)).json()
    assert mine["groups"] == [] and mine["invites"][0]["name"] == "Trip" and mine["invites"][0]["invited_by"] == "Asha Verma"
    assert c.get(f"/api/expenses/groups/{gid}", headers=H(b)).status_code == 404                                 # not in yet
    assert expense(c, b, gid, 1000, [(uid(b), 0)]).status_code == 404
    assert expense(c, a, gid, 1000, [(uid(a), 0), (uid(b), 0)]).status_code == 422                              # an invited person cannot be in a split
    assert c.post(f"/api/expenses/invites/{gid}/accept", headers=H(b)).status_code == 200
    assert c.post(f"/api/expenses/invites/{gid}/accept", headers=H(b)).status_code == 404                       # no longer open
    assert expense(c, a, gid, 1000, [(uid(a), 0), (uid(b), 0)]).status_code == 201
    assert c.post(f"/api/expenses/groups/{gid}/invite", json={"user_ids": [uid(cc)]}, headers=H(cc)).status_code == 404   # outsiders cannot invite
    assert c.post(f"/api/expenses/groups/{gid}/invite", json={"user_ids": [uid(cc)]}, headers=H(b)).json() == {"invited": 1}
    assert c.post(f"/api/expenses/invites/{gid}/decline", headers=H(cc)).status_code == 200
    assert c.get("/api/expenses/groups", headers=H(cc)).json()["invites"] == []


def test_who_owes_whom_after_equal_exact_percent_and_two_payer_expenses(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    A, B, C = uid(a), uid(b), uid(cc)
    assert expense(c, a, gid, 30000, [(A, 0), (B, 0), (C, 0)], note="Biryani", time="21:15").status_code == 201        # A paid 300 for three
    g = c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()
    bal = {m["id"]: m["balance"] for m in g["members"]}
    assert bal == {A: 20000, B: -10000, C: -10000} and g["total_spent"] == 30000
    e = g["expenses"][0]
    assert e["note"] == "Biryani" and e["time"] == "21:15" and e["payers"][0]["name"] == "Asha Verma" and e["my_share"] == 10000 and e["created_by"]["name"] == "Asha Verma"
    assert sorted((s["from"]["id"], s["to"]["id"], s["amount"]) for s in g["suggestions"]) == sorted([(B, A, 10000), (C, A, 10000)])
    # B and A paid a 600 bill together (400 + 200), split 50 / 30 / 20
    r = expense(c, b, gid, 60000, [(A, 50), (B, 30), (C, 20)], "percent", payers=[(A, 40000), (B, 20000)], title="Electricity")
    assert r.status_code == 201, r.text
    g = c.get(f"/api/expenses/groups/{gid}", headers=H(c and a)).json()
    bal = {m["id"]: m["balance"] for m in g["members"]}
    assert bal == {A: 20000 + 40000 - 30000, B: -10000 + 20000 - 18000, C: -10000 - 12000} and sum(bal.values()) == 0
    # exact amounts that do not add up are refused with a clear message
    r = expense(c, a, gid, 10000, [(A, 6000), (B, 3000)], "exact")
    assert r.status_code == 422 and "less" in r.json()["detail"]
    assert expense(c, a, gid, 10000, [(A, 0)], payers=[(A, 5000)]).status_code == 422                            # payments do not add up
    assert expense(c, a, gid, 10000, [(A, 0), (A, 0)]).status_code == 422                                        # a person twice
    assert expense(c, a, gid, 0, [(A, 0)]).status_code == 422 and expense(c, a, gid, 10**9, [(A, 0)]).status_code == 422
    future = (date.today() + timedelta(days=2)).isoformat()
    assert expense(c, a, gid, 1000, [(A, 0)], day=future).status_code == 422
    assert c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()["total_spent"] == 90000                       # nothing refused was kept


def test_only_the_adder_or_the_admin_can_change_or_delete_an_expense_and_it_is_logged(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    A, B, C = uid(a), uid(b), uid(cc)
    eid = expense(c, b, gid, 9000, [(A, 0), (B, 0), (C, 0)]).json()["id"]
    body = {"title": "Dinner out", "amount": 12000, "day": date.today().isoformat(), "split_type": "equal", "participants": [{"user_id": B, "value": 0}, {"user_id": C, "value": 0}]}
    assert c.put(f"/api/expenses/groups/{gid}/expenses/{eid}", json=body, headers=H(cc)).status_code == 403     # a member who did not add it
    assert c.put(f"/api/expenses/groups/{gid}/expenses/{eid}", json=body, headers=H(b)).status_code == 200
    g = c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()
    assert g["expenses"][0]["title"] == "Dinner out" and g["expenses"][0]["edited_at"] and len(g["expenses"][0]["shares"]) == 2 and g["expenses"][0]["my_share"] == 0
    assert c.delete(f"/api/expenses/groups/{gid}/expenses/{eid}", headers=H(cc)).status_code == 403
    assert c.delete(f"/api/expenses/groups/{gid}/expenses/{eid}", headers=H(a)).status_code == 204              # the admin may
    g = c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()
    assert g["expenses"] == [] and all(m["balance"] == 0 for m in g["members"])
    text = " | ".join(x["text"] for x in g["activity"])
    assert "Bhavna Singh added “Dinner”" in text and "changed" in text and "Asha Verma deleted" in text
    notes = c.get("/api/notifications", headers=H(cc)).json()["items"]
    assert any(n["kind"] == "expense" and "Your share is" in n["body"] for n in notes)


def test_payments_change_the_balances_only_after_the_other_person_confirms(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    A, B, C = uid(a), uid(b), uid(cc)
    expense(c, a, gid, 30000, [(A, 0), (B, 0), (C, 0)])
    pay = lambda who, frm, to, amt, **o: c.post(f"/api/expenses/groups/{gid}/settlements", json={"from_user": frm, "to_user": to, "amount": amt, "method": "upi", **o}, headers=H(who))
    assert pay(cc, B, A, 100).status_code == 422                                                                 # C is not part of that payment
    assert pay(b, B, B, 100).status_code == 422
    sid = pay(b, B, A, 10000, note="PhonePe").json()["id"]
    bal = lambda: {m["id"]: m["balance"] for m in c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()["members"]}
    assert bal()[B] == -10000                                                                                    # still owes: not confirmed yet
    assert c.post(f"/api/expenses/settlements/{sid}/confirm", headers=H(b)).status_code == 403                   # the one who recorded it cannot confirm
    assert c.post(f"/api/expenses/settlements/{sid}/confirm", headers=H(cc)).status_code == 404
    assert c.post(f"/api/expenses/groups/{gid}/leave", headers=H(b)).status_code == 409                          # not while the payment is open
    assert any(n["kind"] == "expense" and "Confirm" in n["title"] for n in c.get("/api/notifications", headers=H(a)).json()["items"])
    assert c.post(f"/api/expenses/settlements/{sid}/confirm", headers=H(a)).json()["status"] == "confirmed"
    assert bal() == {A: 10000, B: 0, C: -10000}
    assert c.post(f"/api/expenses/settlements/{sid}/confirm", headers=H(a)).status_code == 409                   # already decided
    assert c.post(f"/api/expenses/groups/{gid}/leave", headers=H(b)).status_code == 200                          # settled: free to leave
    assert [m["name"] for m in c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()["members"]] == ["Asha Verma", "Chirag Mehta"]
    assert c.get(f"/api/expenses/groups/{gid}", headers=H(b)).status_code == 404
    # a payment the receiver records is confirmed by the payer, and a rejected one changes nothing
    sid = pay(a, C, A, 4000).json()["id"]
    assert c.post(f"/api/expenses/settlements/{sid}/reject", headers=H(cc)).json()["status"] == "rejected"
    assert bal() == {A: 10000, C: -10000}
    sid = pay(cc, C, A, 10000).json()["id"]
    assert c.post(f"/api/expenses/settlements/{sid}/cancel", headers=H(a)).status_code == 403
    assert c.post(f"/api/expenses/settlements/{sid}/cancel", headers=H(cc)).status_code == 200


# ---------------------------------------------------------------------------------- my own spending
def test_the_personal_tracker_is_saved_on_the_server_with_a_sane_budget_and_counts_my_group_share(trio):
    c, a, b, cc = trio
    month = date.today().strftime("%Y-%m")
    first = c.get("/api/expenses/personal", headers=H(a)).json()
    assert first["month"] == month and first["budget"] is None and first["items"] == [] and first["spent"] == 0
    assert c.put("/api/expenses/personal/budget", json={"month": month, "amount": 500_000_000_000_000_000}, headers=H(a)).status_code == 422    # the old page allowed rupees 5 trillion
    assert c.put("/api/expenses/personal/budget", json={"month": month, "amount": 500000}, headers=H(a)).status_code == 200
    today = date.today().isoformat()
    for title, amt, cat in (("Canteen lunch", 12000, "Food"), ("Reference book", 25000, "Books")):
        assert c.post("/api/expenses/personal/expenses", json={"title": title, "amount": amt, "category": cat, "day": today}, headers=H(a)).status_code == 201
    assert c.post("/api/expenses/personal/expenses", json={"title": "x", "amount": 100, "day": (date.today() + timedelta(days=1)).isoformat()}, headers=H(a)).status_code == 422
    gid = make_group(c, a, b, cc)
    expense(c, b, gid, 30000, [(uid(a), 0), (uid(b), 0), (uid(cc), 0)], category="Food", title="Pizza night")           # B paid; A's share is 100
    p = c.get("/api/expenses/personal", headers=H(a)).json()
    assert p["budget"] == 500000 and p["own"] == 37000 and p["group_share"] == 10000 and p["spent"] == 47000
    assert p["categories"] == {"Books": 25000, "Food": 22000}
    assert {i["kind"] for i in p["items"]} == {"personal", "group"} and next(i for i in p["items"] if i["kind"] == "group")["group"] == "Flat 4B"
    assert p["insight"]["days_left"] >= 0
    other = c.get("/api/expenses/personal", headers=H(b)).json()
    assert other["own"] == 0 and other["group_share"] == 10000                                                   # B paid 300 but only owes 100
    pid = next(i["id"] for i in p["items"] if i["title"] == "Canteen lunch")
    assert c.delete(f"/api/expenses/personal/expenses/{pid}", headers=H(b)).status_code == 404                   # someone else's
    assert c.delete(f"/api/expenses/personal/expenses/{pid}", headers=H(a)).status_code == 204
    assert c.delete("/api/expenses/personal/expenses", params={"month": month}, headers=H(a)).status_code == 204
    after = c.get("/api/expenses/personal", headers=H(a)).json()
    assert after["own"] == 0 and after["group_share"] == 10000                                                   # the group's expense stays
    assert c.get("/api/expenses/personal", params={"month": "2025-01"}, headers=H(a)).json()["spent"] == 0
    assert c.get("/api/expenses/personal", params={"month": "2025-13"}, headers=H(a)).status_code == 422


# ---------------------------------------------------------------------------------- leaving and deleting a group
def test_only_the_admin_can_delete_a_group_and_everyone_is_told(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    expense(c, a, gid, 30000, [(uid(a), 0), (uid(b), 0), (uid(cc), 0)])
    assert c.delete(f"/api/expenses/groups/{gid}", headers=H(b)).status_code == 403                              # a member, not the admin
    other = register_student(c, 9, name="Outsider")
    assert c.delete(f"/api/expenses/groups/{gid}", headers=H(other)).status_code == 404
    assert c.delete(f"/api/expenses/groups/{gid}", headers=H(a)).status_code == 204                              # even with money still owed
    for t in (a, b, cc):
        assert c.get(f"/api/expenses/groups/{gid}", headers=H(t)).status_code == 404
        assert c.get("/api/expenses/groups", headers=H(t)).json()["groups"] == []
    assert any("was deleted" in n["title"] for n in c.get("/api/notifications", headers=H(b)).json()["items"])
    assert c.get("/api/expenses/personal", headers=H(b)).json()["group_share"] == 0                                # its expenses no longer count in anyone's spending
    from app.database import SessionLocal
    from app.models import ExpenseShare, GroupActivity
    with SessionLocal() as db:
        assert db.query(ExpenseShare).count() == 0 and db.query(GroupActivity).count() == 0                      # nothing left behind


def test_when_the_admin_leaves_the_next_member_becomes_admin_and_the_last_to_leave_removes_the_group(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    assert c.post(f"/api/expenses/groups/{gid}/leave", headers=H(a)).status_code == 200
    g = c.get(f"/api/expenses/groups/{gid}", headers=H(b)).json()
    assert [m["name"] for m in g["members"]] == ["Bhavna Singh", "Chirag Mehta"] and g["members"][0]["role"] == "admin"
    assert any("now the group" in x["text"] for x in g["activity"])
    assert any("now the admin" in n["title"] for n in c.get("/api/notifications", headers=H(b)).json()["items"])
    assert c.delete(f"/api/expenses/groups/{gid}", headers=H(a)).status_code == 404                                # someone who left cannot delete it
    assert c.post(f"/api/expenses/groups/{gid}/leave", headers=H(b)).status_code == 200
    assert c.post(f"/api/expenses/groups/{gid}/leave", headers=H(cc)).status_code == 200                          # nobody left: the group is removed
    assert c.get(f"/api/expenses/groups/{gid}", headers=H(cc)).status_code == 404
    from app.database import SessionLocal
    from app.models import ExpenseGroup
    with SessionLocal() as db:
        assert db.query(ExpenseGroup).count() == 0


def test_leaving_is_refused_with_a_clear_reason_while_money_is_owed(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    expense(c, a, gid, 30000, [(uid(a), 0), (uid(b), 0), (uid(cc), 0)])
    r = c.post(f"/api/expenses/groups/{gid}/leave", headers=H(b))
    assert r.status_code == 409 and "you owe" in r.json()["detail"] and "₹100" in r.json()["detail"]
    r = c.post(f"/api/expenses/groups/{gid}/leave", headers=H(a))
    assert r.status_code == 409 and "you are owed" in r.json()["detail"]


# ---------------------------------------------------------------------------------- UPI, co-admins, receipts, monthly repeats
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_upi_addresses_are_checked_and_shown_only_to_the_groups_members(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    for bad in ("asha", "asha@", "@okaxis", "a b@okaxis", "asha@ok-axis", "x" * 50 + "@okaxis"):
        assert c.put("/api/expenses/upi", json={"upi_id": bad}, headers=H(a)).status_code == 422, bad
    assert c.put("/api/expenses/upi", json={"upi_id": "asha.k-1@okaxis"}, headers=H(a)).json() == {"upi_id": "asha.k-1@okaxis"}
    assert c.get("/api/expenses/upi", headers=H(a)).json() == {"upi_id": "asha.k-1@okaxis"} and c.get("/api/expenses/upi", headers=H(b)).json() == {"upi_id": ""}
    expense(c, a, gid, 30000, [(uid(a), 0), (uid(b), 0), (uid(cc), 0)])
    g = c.get(f"/api/expenses/groups/{gid}", headers=H(b)).json()
    upis = {m["name"]: m["upi_id"] for m in g["members"]}
    assert upis["Asha Verma"] == "asha.k-1@okaxis" and upis["Bhavna Singh"] is None
    assert all(s["to_upi"] == "asha.k-1@okaxis" for s in g["suggestions"])                                       # B and C pay Asha: the pay link has her address
    assert c.put("/api/expenses/upi", json={"upi_id": ""}, headers=H(a)).json() == {"upi_id": ""}
    assert all(s["to_upi"] is None for s in c.get(f"/api/expenses/groups/{gid}", headers=H(b)).json()["suggestions"])


def test_an_admin_can_make_co_admins_and_a_group_keeps_at_least_one(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    role = lambda who, target, r: c.post(f"/api/expenses/groups/{gid}/members/{uid(target)}/role", json={"role": r}, headers=H(who))
    assert role(b, cc, "admin").status_code == 403                                                              # a member cannot
    assert role(a, a, "member").status_code == 409                                                              # the only admin cannot step down
    other = register_student(c, 9, name="Outsider")
    assert role(a, other, "admin").status_code == 404
    assert role(a, b, "admin").status_code == 200 and role(a, b, "admin").status_code == 200                      # again changes nothing
    assert any("now an admin" in n["title"] for n in c.get("/api/notifications", headers=H(b)).json()["items"])
    members = {m["name"]: m["role"] for m in c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()["members"]}
    assert members == {"Asha Verma": "admin", "Bhavna Singh": "admin", "Chirag Mehta": "member"}
    eid = expense(c, cc, gid, 3000, [(uid(cc), 0)]).json()["id"]
    assert c.delete(f"/api/expenses/groups/{gid}/expenses/{eid}", headers=H(b)).status_code == 204              # a co-admin may delete anyone's expense
    assert role(b, a, "member").status_code == 200 and role(a, cc, "admin").status_code == 403                    # and an admin who stepped down is a member again
    assert c.delete(f"/api/expenses/groups/{gid}", headers=H(b)).status_code == 204                              # the co-admin deletes the group


def test_receipts_are_attached_checked_shared_and_removed_with_the_group(trio):
    from app import config
    from app.database import SessionLocal
    from app.models import GroupExpense
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    eid = expense(c, a, gid, 30000, [(uid(a), 0), (uid(b), 0)], title="Biryani").json()["id"]
    url = f"/api/expenses/groups/{gid}/expenses/{eid}/receipt"
    up = lambda who, name="bill.png", data=PNG, ctype="image/png": c.post(url, files={"file": (name, data, ctype)}, headers=H(who))
    assert up(b).status_code == 403                                                                             # not the adder, not an admin
    assert up(a, "bill.exe", PNG, "application/octet-stream").status_code == 415
    assert up(a, "fake.png", b"not an image at all", "image/png").status_code == 415                            # the bytes are checked, not just the name
    assert up(a, "huge.png", PNG + b"\x00" * (5 * 1024 * 1024), "image/png").status_code == 413
    assert up(a).json() == {"receipt": "bill.png"}
    with SessionLocal() as db:
        first = db.get(GroupExpense, eid).receipt_file
    assert (config.UPLOAD_DIR / first).is_file()
    got = c.get(url, headers=H(b))
    assert got.status_code == 200 and got.content == PNG                                                         # any member can see it
    assert c.get(url, headers=H(register_student(c, 8, name="Outsider"))).status_code == 404
    assert c.get(f"/api/expenses/groups/{gid}", headers=H(cc)).json()["expenses"][0]["receipt"] == "bill.png"
    assert up(a, "bill.pdf", b"%PDF-1.4 test", "application/pdf").status_code == 200                              # replacing removes the old file
    assert not (config.UPLOAD_DIR / first).exists()
    with SessionLocal() as db:
        second = db.get(GroupExpense, eid).receipt_file
    assert c.delete(url, headers=H(a)).status_code == 204 and c.get(url, headers=H(a)).status_code == 404
    assert not (config.UPLOAD_DIR / second).exists()
    up(a)
    with SessionLocal() as db:
        third = db.get(GroupExpense, eid).receipt_file
    assert c.delete(f"/api/expenses/groups/{gid}", headers=H(a)).status_code == 204
    assert not (config.UPLOAD_DIR / third).exists()                                                              # nothing is left on disk


def months_between(start_day: date, today: date) -> list[str]:
    import calendar
    from app.routers.expenses import exshift
    out, m = [], exshift(start_day.strftime("%Y-%m"))
    while m <= today.strftime("%Y-%m"):
        y, mm = int(m[:4]), int(m[5:])
        if date(y, mm, min(start_day.day, calendar.monthrange(y, mm)[1])) <= today:
            out.append(m)
        m = exshift(m)
    return out


def test_a_monthly_expense_adds_itself_once_per_month_and_can_be_stopped(trio):
    from app.routers.expenses import exshift
    c, a, b, cc = trio
    assert exshift("2026-12") == "2027-01" and exshift("2026-01") == "2026-02"
    gid = make_group(c, a, b, cc)
    start = date.today() - timedelta(days=75)
    r = expense(c, a, gid, 6000, [(uid(a), 0), (uid(b), 0), (uid(cc), 0)], title="Room rent", day=start.isoformat(), repeat_monthly=True)
    assert r.status_code == 201
    due = months_between(start, date.today())
    assert len(due) >= 2
    g = c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()
    rent = [e for e in g["expenses"] if e["title"] == "Room rent"]
    assert len(rent) == 1 + len(due) and sorted(e["day"][:7] for e in rent) == sorted([start.strftime("%Y-%m")] + due)
    assert all(e["amount"] == 6000 and len(e["shares"]) == 3 for e in rent) and g["recurring"][0]["day_of_month"] == start.day
    assert len(c.get(f"/api/expenses/groups/{gid}", headers=H(b)).json()["expenses"]) == len(rent)               # opening it again adds nothing more
    assert any("automatically" in x["text"] for x in c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()["activity"])
    assert any("Monthly expense" in n["title"] for n in c.get("/api/notifications", headers=H(b)).json()["items"])
    rid = g["recurring"][0]["id"]
    assert c.delete(f"/api/expenses/groups/{gid}/recurring/{rid}", headers=H(b)).status_code == 403             # not the adder and not an admin
    assert c.delete(f"/api/expenses/groups/{gid}/recurring/{rid}", headers=H(a)).status_code == 204
    assert c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()["recurring"] == [] and c.delete(f"/api/expenses/groups/{gid}/recurring/{rid}", headers=H(a)).status_code == 404


def test_a_monthly_exact_split_stops_when_one_of_its_people_leaves(trio):
    c, a, b, cc = trio
    gid = make_group(c, a, b, cc)
    start = date.today() - timedelta(days=40)
    expense(c, a, gid, 3000, [(uid(a), 1000), (uid(b), 1000), (uid(cc), 1000)], "exact", title="Wi-Fi", day=start.isoformat(), repeat_monthly=True)
    c.get(f"/api/expenses/groups/{gid}", headers=H(a))                                                          # catches up the months so far
    before = len(c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()["expenses"])
    from app.database import SessionLocal
    from app.models import ExpenseMember, GroupRecurring
    with SessionLocal() as db:                                                                                  # Chirag leaves, and the next month is due
        db.query(ExpenseMember).filter_by(group_id=gid, user_id=uid(cc)).update({"status": "left"})
        r = db.query(GroupRecurring).one()
        r.last_month = (date.today().replace(day=1) - timedelta(days=45)).strftime("%Y-%m")
        db.commit()
    g = c.get(f"/api/expenses/groups/{gid}", headers=H(a)).json()
    assert len(g["expenses"]) == before and g["recurring"] == []                                                # stopped, nothing wrong was added
    assert any("stopped because someone" in x["text"] for x in g["activity"])


def test_the_search_marks_demo_accounts(client):
    a = register_student(client, 1, name="Real Student")
    register_student(client, 2, name="Demo Mate", email="mate.demo@campus365.demo")
    hit = client.get("/api/expenses/students", params={"q": "mate"}, headers=H(a)).json()["items"][0]
    assert hit["name"] == "Demo Mate" and hit["demo"] is True
