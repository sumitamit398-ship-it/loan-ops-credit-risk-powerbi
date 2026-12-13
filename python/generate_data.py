#!/usr/bin/env python3
"""Generate a SYNTHETIC retail-lending dataset for a Power BI / SQL / Python portfolio project.
Fictional bank, 12 Indian branches, 5 loan products, applications Apr-2024 to Mar-2026 (FY 2024-25, FY 2025-26),
loan performance snapshot 30-Jun-2026. Seeded, so it is reproducible."""
import sys, pathlib
import numpy as np
import pandas as pd

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "data")
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(20261213)
SNAPSHOT = pd.Timestamp("2026-06-30")
DIGITAL_KYC = pd.Timestamp("2025-10-01")          # document checks get faster from here (digital KYC rollout)

# ---------------- dimensions ----------------
branches = pd.DataFrame([
    ("BR01", "Delhi", "Delhi", "North", "Metro"),
    ("BR02", "Jaipur", "Rajasthan", "North", "Tier 2"),
    ("BR03", "Lucknow", "Uttar Pradesh", "North", "Tier 2"),
    ("BR04", "Mumbai", "Maharashtra", "West", "Metro"),
    ("BR05", "Pune", "Maharashtra", "West", "Tier 2"),
    ("BR06", "Ahmedabad", "Gujarat", "West", "Tier 2"),
    ("BR07", "Bengaluru", "Karnataka", "South", "Metro"),
    ("BR08", "Chennai", "Tamil Nadu", "South", "Metro"),
    ("BR09", "Hyderabad", "Telangana", "South", "Metro"),
    ("BR10", "Kolkata", "West Bengal", "East", "Metro"),
    ("BR11", "Patna", "Bihar", "East", "Tier 2"),
    ("BR12", "Bhubaneswar", "Odisha", "East", "Tier 2"),
], columns=["branch_id", "branch_name", "state", "region", "city_tier"])
BRANCH_W = np.array([11, 7, 7, 12, 8, 7, 11, 9, 9, 8, 6, 5], float)
BRANCH_W /= BRANCH_W.sum()
BRANCH_DOCS_DELAY = {"BR11": 2.0, "BR12": 1.0, "BR10": 0.6}   # extra document-check days (backlogs)

products = pd.DataFrame([
    ("PL", "Personal Loan", "Unsecured", 3),
    ("HL", "Home Loan", "Secured", 15),
    ("AL", "Auto Loan", "Secured", 5),
    ("BL", "Business Loan", "Unsecured", 12),
    ("EL", "Education Loan", "Unsecured", 10),
], columns=["product_id", "product_name", "secured", "sla_days"])
SLA = dict(zip(products.product_id, products.sla_days))
PROD_P = {"PL": .34, "HL": .17, "AL": .16, "BL": .17, "EL": .16}

CHANNEL_P = {
    "PL": {"Online": .45, "Branch": .30, "DSA": .15, "Partner": .10},
    "HL": {"Branch": .45, "DSA": .35, "Online": .10, "Partner": .10},
    "AL": {"Partner": .40, "Branch": .30, "Online": .15, "DSA": .15},
    "BL": {"Branch": .40, "DSA": .40, "Online": .10, "Partner": .10},
    "EL": {"Branch": .55, "Online": .25, "DSA": .10, "Partner": .10},
}
EMP_P = {
    "PL": {"Salaried": .80, "Self-employed": .20},
    "HL": {"Salaried": .70, "Self-employed": .25, "Business owner": .05},
    "AL": {"Salaried": .65, "Self-employed": .30, "Business owner": .05},
    "BL": {"Business owner": .80, "Self-employed": .20},
    "EL": {"Salaried": .60, "Self-employed": .30, "Business owner": .10},
}
AGE = {"PL": (32, 7, 22, 58), "HL": (38, 7, 25, 60), "AL": (34, 8, 21, 60), "BL": (41, 8, 24, 65), "EL": (48, 5, 38, 62)}
INCOME_MED = {"Salaried": 58000, "Self-employed": 72000, "Business owner": 105000}
INCOME_PROD = {"PL": .90, "HL": 1.45, "AL": 1.05, "BL": 1.20, "EL": 1.10}
TENURE = {"PL": ([12, 24, 36, 48, 60], [.10, .25, .35, .15, .15]),
          "HL": ([120, 180, 240, 300], [.10, .30, .40, .20]),
          "AL": ([36, 48, 60, 84], [.20, .30, .35, .15]),
          "BL": ([24, 36, 60, 84], [.10, .30, .38, .22]),
          "EL": ([60, 84, 120], [.30, .40, .30])}
RATE = {"PL": (11.0, .030, 22.0), "HL": (8.5, .006, 11.0), "AL": (9.0, .012, 14.0),
        "BL": (12.0, .022, 19.0), "EL": (9.75, .010, 13.5)}       # base %, premium per point below 780, cap
SEASON = {4: .95, 5: .95, 6: .90, 7: .90, 8: 1.0, 9: 1.05, 10: 1.25, 11: 1.20, 12: 1.0, 1: .95, 2: 1.0, 3: 1.15}


def pick(d, size=None):
    keys = list(d)
    return rng.choice(keys, size=size, p=np.array([d[k] for k in keys]) / sum(d.values()))


def emi(p, annual_rate, n):
    r = annual_rate / 1200.0
    return p * r * (1 + r) ** n / ((1 + r) ** n - 1)


def outstanding_after(p, annual_rate, n, k):
    r = annual_rate / 1200.0
    k = np.clip(k, 0, n)
    return p * ((1 + r) ** n - (1 + r) ** k) / ((1 + r) ** n - 1)


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


# ---------------- applications ----------------
rows = []
for m in pd.period_range("2024-04", "2026-03", freq="M"):
    base = 225 if m < pd.Period("2025-04", "M") else 272
    n_month = rng.poisson(base * SEASON[m.month])
    days_in_month = m.days_in_month
    for _ in range(n_month):
        prod = pick(PROD_P)
        chan = pick(CHANNEL_P[prod])
        d = m.start_time + pd.Timedelta(days=int(rng.integers(0, days_in_month)))
        if chan != "Online" and d.dayofweek == 6:          # branches and agents don't log on Sundays
            d += pd.Timedelta(days=1) if (d + pd.Timedelta(days=1)).month == m.month else pd.Timedelta(days=-1)
        rows.append((d, prod, chan))

app = pd.DataFrame(rows, columns=["application_date", "product_id", "channel"]).sort_values("application_date")
app = app.reset_index(drop=True)
N = len(app)
app.insert(0, "application_id", [f"APP{i:05d}" for i in range(1, N + 1)])
app["branch_id"] = rng.choice(branches.branch_id, size=N, p=BRANCH_W)
metro = app.branch_id.isin(branches.loc[branches.city_tier == "Metro", "branch_id"])

app["employment_type"] = [pick(EMP_P[p]) for p in app.product_id]
mu, sd, lo, hi = zip(*[AGE[p] for p in app.product_id])
app["customer_age"] = np.clip(rng.normal(mu, sd), lo, hi).round().astype(int)

inc = np.array([INCOME_MED[e] for e in app.employment_type]) * np.array([INCOME_PROD[p] for p in app.product_id])
inc = inc * np.where(metro, 1.15, 1.0) * np.exp(rng.normal(0, .45, N))
app["monthly_income"] = (np.round(inc / 500) * 500).astype(int)

score = rng.normal(742, 58, N) + 10 * np.log(app.monthly_income / 60000)
app["credit_score"] = np.clip(score, 520, 900).round().astype(int)

has_emi = rng.random(N) < .50
existing = np.where(has_emi, app.monthly_income * rng.beta(2, 10, N) * .8, 0)
app["existing_emi"] = (np.round(existing / 100) * 100).astype(int)


def req_amount(p, income):
    if p == "PL":
        a = np.clip(300000 * np.exp(rng.normal(0, .6)), 50000, min(1500000, 20 * income)); step = 10000
    elif p == "HL":
        a = np.clip(46 * income * np.exp(rng.normal(0, .25)), 1000000, 15000000); step = 50000
    elif p == "AL":
        a = np.clip(750000 * np.exp(rng.normal(0, .45)), 200000, 2500000); step = 10000
    elif p == "BL":
        a = np.clip(900000 * np.exp(rng.normal(0, .65)), 200000, 10000000); step = 50000
    else:
        a = np.clip(800000 * np.exp(rng.normal(0, .6)), 100000, 4000000); step = 10000
    return int(max(step, round(a / step) * step))


app["requested_amount"] = [req_amount(p, i) for p, i in zip(app.product_id, app.monthly_income)]
app["tenure_months"] = [int(rng.choice(TENURE[p][0], p=TENURE[p][1])) for p in app.product_id]
base, prem, cap = zip(*[RATE[p] for p in app.product_id])
rate = np.array(base) + np.maximum(0, 780 - app.credit_score) * np.array(prem) + rng.normal(0, .25, N)
app["interest_rate_pct"] = np.round(np.clip(rate, np.array(base) - .25, cap) / .05) * .05
app["interest_rate_pct"] = app.interest_rate_pct.round(2)
app["proposed_emi"] = np.round(emi(app.requested_amount, app.interest_rate_pct, app.tenure_months)).astype(int)
app["foir_pct"] = ((app.existing_emi + app.proposed_emi) / app.monthly_income * 100).round(1)

# ---------------- process: documents -> decision -> disbursal ----------------
docs_base = app.channel.map({"Online": 0.8, "Branch": 1.8, "DSA": 2.6, "Partner": 2.0}) \
    + app.product_id.map({"PL": 0.0, "AL": 0.4, "EL": 1.2, "BL": 2.2, "HL": 2.8}) \
    + app.branch_id.map(BRANCH_DOCS_DELAY).fillna(0)
docs_base = docs_base * np.where(app.application_date >= DIGITAL_KYC, .72, 1.0)
docs_days = np.round(docs_base * rng.gamma(2.2, 1 / 2.2, N)).astype(int)

risky = (app.credit_score < 680) | (app.foir_pct > 55)
credit_base = app.product_id.map({"PL": .7, "AL": 1.2, "EL": 2.3, "BL": 3.2, "HL": 4.0}) + np.where(risky, 1.0, 0)
credit_days = np.round(credit_base * rng.gamma(2.2, 1 / 2.2, N)).astype(int)
disb_days = np.round(app.product_id.map({"PL": .4, "AL": 1.2, "EL": 2.4, "BL": 2.6, "HL": 5.0})
                     * rng.gamma(2.2, 1 / 2.2, N)).astype(int)

withdraw_p = app.channel.map({"Online": .09, "DSA": .07, "Branch": .04, "Partner": .05}).to_numpy()
withdrawn = rng.random(N) < withdraw_p
wd_before_docs = withdrawn & (rng.random(N) < .70)

logit = 0.90 + .020 * (app.credit_score - 730) - .065 * (app.foir_pct - 42) \
    + app.product_id.map({"HL": .35, "AL": .40, "EL": .15, "PL": -.10, "BL": -.35}) \
    + app.employment_type.map({"Salaried": .25, "Self-employed": -.15, "Business owner": -.10}) \
    + rng.normal(0, .6, N)
approved = (rng.random(N) < sigmoid(logit)) & (app.credit_score >= 600) & (app.foir_pct <= 72) & ~withdrawn

decision = np.where(withdrawn, "Withdrawn", np.where(approved, "Approved", "Rejected"))
app["docs_complete_date"] = app.application_date + pd.to_timedelta(docs_days, unit="D")
app.loc[wd_before_docs, "docs_complete_date"] = pd.NaT
app["decision"] = decision
dec_date = app.docs_complete_date + pd.to_timedelta(credit_days, unit="D")
wd_date = app.application_date + pd.to_timedelta(np.round(rng.uniform(1, 6, N)).astype(int), unit="D")
app["decision_date"] = np.where(withdrawn, np.where(wd_before_docs, wd_date, dec_date), dec_date)
app["decision_date"] = pd.to_datetime(app.decision_date)


def reason(r):
    if r.credit_score < 630:
        return "Low credit score"
    if r.foir_pct > 65:
        return "High FOIR"
    w = {"Income not verifiable": .30, "Incomplete documentation": .22, "KYC mismatch": .12,
         "Policy / negative profile": .14, "Low credit score": .12, "High FOIR": .10}
    if r.channel == "DSA":
        w["Incomplete documentation"] *= 1.8
    if r.branch_id == "BR11":
        w["Incomplete documentation"] *= 1.6
    return pick(w)


app["rejection_reason"] = [reason(r) if d == "Rejected" else "" for r, d in zip(app.itertuples(), decision)]

step = app.product_id.map({"HL": 50000, "BL": 50000}).fillna(10000)
partial = approved & (rng.random(N) < .25)
sanction = np.where(partial, np.round(app.requested_amount * rng.uniform(.80, .95, N) / step) * step, app.requested_amount)
app["sanctioned_amount"] = np.where(approved, sanction, np.nan)
disbursed = approved & (rng.random(N) >= .05)                      # ~5% of approved customers decline the offer
app["disbursal_date"] = (app.decision_date + pd.to_timedelta(disb_days, unit="D")).where(disbursed)
app["disbursed_amount"] = np.where(disbursed, sanction, np.nan)

# ---------------- loan performance at the snapshot ----------------
mob = ((SNAPSHOT - app.disbursal_date).dt.days / 30.44).fillna(0).astype(int)
n = app.tenure_months.to_numpy()
matured = disbursed & (mob >= n)
hazard = app.product_id.map({"PL": .012, "AL": .010, "BL": .009, "EL": .004, "HL": .005}).to_numpy()
prepaid = disbursed & ~matured & (rng.random(N) < 1 - (1 - hazard) ** mob)
closed = matured | prepaid

z = -3.60 - .019 * (app.credit_score - 730) + .040 * (app.foir_pct - 42) \
    + app.product_id.map({"PL": .55, "BL": .65, "AL": -.05, "EL": .15, "HL": -.85}) \
    + app.channel.map({"DSA": .35, "Online": .10, "Branch": 0, "Partner": 0}) \
    + app.employment_type.map({"Salaried": 0, "Self-employed": .20, "Business owner": .30}) \
    + rng.normal(0, .3, N)
pd_annual = sigmoid(z.to_numpy())
exposure = np.maximum(0, mob - 3)
p_npa = 1 - (1 - pd_annual) ** (exposure / 12)
u = rng.random(N)
live = disbursed & ~closed
npa = live & (u < p_npa)
sma2 = live & ~npa & (u < p_npa + .25 * pd_annual)
sma1 = live & ~npa & ~sma2 & (u < p_npa + .70 * pd_annual)
sma0 = live & ~npa & ~sma2 & ~sma1 & (u < p_npa + 1.9 * pd_annual)

dpd = np.zeros(N, int)
dpd[npa] = 91 + rng.integers(0, 1, npa.sum()) + (rng.random(npa.sum()) * np.minimum(240, 30 * exposure[npa] + 1)).astype(int)
dpd[sma2] = rng.integers(61, 91, sma2.sum())
dpd[sma1] = rng.integers(31, 61, sma1.sum())
dpd[sma0] = rng.integers(1, 31, sma0.sum())
missed = np.ceil(dpd / 30).astype(int)
paid = np.clip(mob - missed, 0, None)
out = outstanding_after(np.nan_to_num(app.disbursed_amount.to_numpy()), app.interest_rate_pct.to_numpy(), n, paid)
out = np.where(live, np.round(out), np.where(disbursed, 0, np.nan))

app["loan_status"] = np.where(~disbursed, "", np.where(closed, "Closed", np.where(npa, "NPA", "Active")))
app["dpd"] = np.where(disbursed, dpd, np.nan)
app["outstanding_principal"] = out

# ---------------- tidy & write ----------------
for c in ["application_date", "docs_complete_date", "decision_date", "disbursal_date"]:
    app[c] = pd.to_datetime(app[c]).dt.strftime("%Y-%m-%d").fillna("")
for c in ["sanctioned_amount", "disbursed_amount", "dpd", "outstanding_principal"]:
    app[c] = app[c].map(lambda v: "" if pd.isna(v) else str(int(v)))

cols = ["application_id", "application_date", "branch_id", "product_id", "channel", "customer_age",
        "employment_type", "monthly_income", "credit_score", "existing_emi", "requested_amount", "tenure_months",
        "interest_rate_pct", "proposed_emi", "foir_pct", "docs_complete_date", "decision", "decision_date",
        "rejection_reason", "sanctioned_amount", "disbursal_date", "disbursed_amount", "loan_status", "dpd",
        "outstanding_principal"]
app[cols].to_csv(OUT / "applications.csv", index=False)
branches.to_csv(OUT / "branches.csv", index=False)
products.to_csv(OUT / "products.csv", index=False)
print(f"applications: {N} rows -> {OUT}")
