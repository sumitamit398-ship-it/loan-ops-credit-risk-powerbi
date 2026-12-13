let
    Source = Csv.Document(File.Contents("C:\Users\LOQ\Documents\loan-ops-credit-risk-powerbi\data\branches.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Promoted, {{"branch_id", type text}, {"branch_name", type text}, {"state", type text}, {"region", type text}, {"city_tier", type text}})
in
    Typed