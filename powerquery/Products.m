let
    Source = Csv.Document(File.Contents("C:\Users\LOQ\Documents\loan-ops-credit-risk-powerbi\data\products.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Promoted, {{"product_id", type text}, {"product_name", type text}, {"secured", type text}, {"sla_days", Int64.Type}})
in
    Typed