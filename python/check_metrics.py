#!/usr/bin/env python3
"""Compute the dashboard numbers straight from the CSVs, mirroring the DAX measures in dax/measures.dax.
Run it to cross-check every number shown in the Power BI report.
usage: python check_metrics.py ../data"""
import sys, json, pathlib
import numpy as np
import pandas as pd

D = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "data")
a = pd.read_csv(D / "applications.csv", parse_dates=["application_date", "docs_complete_date", "decision_date", "disbursal_date"])
b = pd.read_csv(D / "branches.csv")
p = pd.read_csv(D / "products.csv")
a = a.merge(p, on="product_id").merge(b, on="branch_id")


def fy(d):
    y = d.year if d.month >= 4 else d.year - 1
    return f"FY {y}-{str(y + 1)[2:]}"


a["FY"] = a.application_date.map(fy)
a["total_tat"] = (a.disbursal_date - a.application_date).dt.days
a["docs_days"] = (a.docs_complete_date - a.application_date).dt.days
a["credit_days"] = np.where((a.decision != "Withdrawn") & a.docs_complete_date.notna(),
                            (a.decision_date - a.docs_complete_date).dt.days, np.nan)
a["disb_days"] = (a.disbursal_date - a.decision_date).dt.days
a["sla_met"] = np.where(a.disbursal_date.notna(), a.total_tat <= a.sla_days, np.nan)


def score_band(s):
    return "300-649" if s < 650 else "650-699" if s < 700 else "700-749" if s < 750 else "750-799" if s < 800 else "800-900"


def foir_band(f):
    return "0-30%" if f < 30 else "30-45%" if f < 45 else "45-60%" if f < 60 else "60%+"


def dpd_bucket(r):
    if pd.isna(r.disbursal_date):
        return None
    if r.loan_status == "Closed":
        return "Closed"
    d = r.dpd
    return "Regular" if d == 0 else "SMA-0 (1-30)" if d <= 30 else "SMA-1 (31-60)" if d <= 60 else "SMA-2 (61-90)" if d <= 90 else "NPA (90+)"


a["score_band"] = a.credit_score.map(score_band)
a["foir_band"] = a.foir_pct.map(foir_band)
a["dpd_bucket"] = a.apply(dpd_bucket, axis=1)


def kpis(x):
    A = (x.decision == "Approved").sum(); R = (x.decision == "Rejected").sum(); W = (x.decision == "Withdrawn").sum()
    disb = x[x.disbursal_date.notna()]
    out = x.outstanding_principal.sum()
    return {
        "applications": len(x), "approved": int(A), "rejected": int(R), "withdrawn": int(W),
        "docs_verified": int(x.docs_complete_date.notna().sum()),
        "approval_rate": A / (A + R), "withdrawal_rate": W / len(x),
        "disbursed_loans": len(disb), "disbursed_cr": disb.disbursed_amount.sum() / 1e7,
        "avg_ticket_lakh": disb.disbursed_amount.sum() / max(1, len(disb)) / 1e5,
        "avg_tat": disb.total_tat.mean(), "sla_pct": disb.sla_met.mean(),
        "avg_docs": x.docs_days.mean(), "avg_credit": x.credit_days.mean(), "avg_disb": x.disb_days.mean(),
        "outstanding_cr": out / 1e7, "npa_cr": x.loc[x.dpd > 90, "outstanding_principal"].sum() / 1e7,
        "gnpa_pct": x.loc[x.dpd > 90, "outstanding_principal"].sum() / out if out else np.nan,
        "par30_pct": x.loc[x.dpd > 30, "outstanding_principal"].sum() / out if out else np.nan,
        "default_rate": (x.dpd > 90).sum() / max(1, len(disb)),
    }


res = {"all": kpis(a)}
for f, g in a.groupby("FY"):
    res[f] = kpis(g)
res["yoy_disbursed_pct"] = res["FY 2025-26"]["disbursed_cr"] / res["FY 2024-25"]["disbursed_cr"] - 1


def by(col, order=None):
    rows = {k: kpis(g) for k, g in a.groupby(col)}
    keys = order or sorted(rows)
    return {k: rows[k] for k in keys if k in rows}


SCORE_ORDER = ["300-649", "650-699", "700-749", "750-799", "800-900"]
FOIR_ORDER = ["0-30%", "30-45%", "45-60%", "60%+"]
res["by_product"] = by("product_name")
res["by_branch"] = by("branch_name")
res["by_region"] = by("region")
res["by_channel"] = by("channel")
res["by_score_band"] = by("score_band", SCORE_ORDER)
res["by_foir_band"] = by("foir_band", FOIR_ORDER)
disb = a[a.disbursal_date.notna()]
res["dpd_buckets_cr"] = (disb.groupby("dpd_bucket").outstanding_principal.sum() / 1e7).round(2).to_dict()
res["dpd_buckets_count"] = disb.dpd_bucket.value_counts().to_dict()
res["rejections"] = a.loc[a.decision == "Rejected", "rejection_reason"].value_counts().to_dict()
res["heat_default"] = (disb.pivot_table(index="score_band", columns="foir_band", values="dpd",
                                        aggfunc=lambda s: (s > 90).mean())
                       .reindex(index=SCORE_ORDER, columns=FOIR_ORDER).round(4).to_dict())
a["month"] = a.application_date.dt.to_period("M")
res["monthly"] = a.groupby("month").apply(
    lambda g: pd.Series({"apps": len(g), "disbursed_cr": g.disbursed_amount.sum() / 1e7,
                         "avg_docs": g.docs_days.mean()})).reset_index().assign(month=lambda d: d.month.astype(str)).to_dict("records")
docs_before = a.loc[a.application_date < "2025-10-01", "docs_days"].mean()
docs_after = a.loc[a.application_date >= "2025-10-01", "docs_days"].mean()
res["docs_before_after"] = [docs_before, docs_after]
res["branch_tat_matrix"] = disb.pivot_table(index="branch_name", columns="product_name", values="total_tat", aggfunc="mean").round(1).to_dict()

if __name__ == "__main__":
    def short(d):
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items()}
    print(json.dumps({"all": short(res["all"]), "FY 2024-25": short(res["FY 2024-25"]),
                      "FY 2025-26": short(res["FY 2025-26"]), "yoy": round(res["yoy_disbursed_pct"], 4)}, indent=1))
    for key in ["by_product", "by_score_band", "by_foir_band", "by_channel", "by_branch"]:
        print(f"\n{key}:")
        for k, v in res[key].items():
            print(f"  {k:28s} apps {v['applications']:5d}  appr {v['approval_rate']:.1%}  tat {v['avg_tat']:5.1f}  "
                  f"sla {v['sla_pct']:.1%}  disb {v['disbursed_cr']:7.2f}Cr  gnpa {v['gnpa_pct']:.2%}  def {v['default_rate']:.2%}")
    print("\ndpd buckets (Cr):", res["dpd_buckets_cr"])
    print("dpd buckets (count):", res["dpd_buckets_count"])
    print("rejections:", res["rejections"])
    print("docs days before/after digital KYC:", [round(v, 2) for v in res["docs_before_after"]])
    print("FOIR median:", round(a.foir_pct.median(), 1), " share >60:", round((a.foir_pct > 60).mean(), 3),
          " score median:", a.credit_score.median())
