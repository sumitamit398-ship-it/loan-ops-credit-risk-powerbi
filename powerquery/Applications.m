let
    Source = Csv.Document(File.Contents("C:\Users\LOQ\Documents\loan-ops-credit-risk-powerbi\data\applications.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {
        {"application_id", type text}, {"application_date", type date}, {"branch_id", type text}, {"product_id", type text},
        {"channel", type text}, {"customer_age", Int64.Type}, {"employment_type", type text}, {"monthly_income", Int64.Type},
        {"credit_score", Int64.Type}, {"existing_emi", Int64.Type}, {"requested_amount", Int64.Type}, {"tenure_months", Int64.Type},
        {"interest_rate_pct", type number}, {"proposed_emi", Int64.Type}, {"foir_pct", type number},
        {"docs_complete_date", type date}, {"decision", type text}, {"decision_date", type date}, {"rejection_reason", type text},
        {"sanctioned_amount", Int64.Type}, {"disbursal_date", type date}, {"disbursed_amount", Int64.Type},
        {"loan_status", type text}, {"dpd", Int64.Type}, {"outstanding_principal", Int64.Type}}, "en-US"),
    Merged = Table.NestedJoin(Typed, {"product_id"}, Products, {"product_id"}, "P", JoinKind.LeftOuter),
    WithSla = Table.ExpandTableColumn(Merged, "P", {"sla_days"}, {"sla_days"}),
    TotalTat = Table.AddColumn(WithSla, "Total TAT Days", each if [disbursal_date] = null then null else Duration.Days([disbursal_date] - [application_date]), Int64.Type),
    DocsDays = Table.AddColumn(TotalTat, "Docs Days", each if [docs_complete_date] = null then null else Duration.Days([docs_complete_date] - [application_date]), Int64.Type),
    CreditDays = Table.AddColumn(DocsDays, "Credit Days", each if [decision] <> "Withdrawn" and [docs_complete_date] <> null then Duration.Days([decision_date] - [docs_complete_date]) else null, Int64.Type),
    DisbDays = Table.AddColumn(CreditDays, "Disbursal Days", each if [disbursal_date] = null then null else Duration.Days([disbursal_date] - [decision_date]), Int64.Type),
    SlaStatus = Table.AddColumn(DisbDays, "SLA Status", each if [disbursal_date] = null then null else if [Total TAT Days] <= [sla_days] then "Within SLA" else "Breached", type text),
    ScoreBand = Table.AddColumn(SlaStatus, "Credit Score Band", each if [credit_score] < 650 then "300-649" else if [credit_score] < 700 then "650-699" else if [credit_score] < 750 then "700-749" else if [credit_score] < 800 then "750-799" else "800-900", type text),
    FoirBand = Table.AddColumn(ScoreBand, "FOIR Band", each if [foir_pct] < 30 then "0-30%" else if [foir_pct] < 45 then "30-45%" else if [foir_pct] < 60 then "45-60%" else "60%+", type text),
    DpdBucket = Table.AddColumn(FoirBand, "DPD Bucket", each if [disbursal_date] = null then null else if [loan_status] = "Closed" then "Closed" else if [dpd] = 0 then "Regular" else if [dpd] <= 30 then "SMA-0 (1-30)" else if [dpd] <= 60 then "SMA-1 (31-60)" else if [dpd] <= 90 then "SMA-2 (61-90)" else "NPA (90+)", type text),
    DpdOrder = Table.AddColumn(DpdBucket, "DPD Bucket Order", each if [DPD Bucket] = null then null else List.PositionOf({"Regular", "SMA-0 (1-30)", "SMA-1 (31-60)", "SMA-2 (61-90)", "NPA (90+)", "Closed"}, [DPD Bucket]) + 1, Int64.Type),
    Result = Table.RemoveColumns(DpdOrder, {"sla_days"})
in
    Result