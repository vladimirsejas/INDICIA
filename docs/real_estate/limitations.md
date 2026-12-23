# Limitations

Listing prices are not transaction prices. The listing sample is not random. Changes in property mix can look like price changes. The national IPCA is not a local cost-of-living index. Aggregated series hide differences between cities. Regressions in differences can reduce spurious trends, but they do not identify causes. The IFIX retrieval and comparison helper are implemented; the B3 service is undocumented, and its data redistribution license must be checked.

## State of the analysis paths

The primary real-estate analysis path is the pilot based on aggregated monthly series. It uses monthly price, IPCA, interest-rate, credit and, where applicable, IFIX series. The individual-listing path (listing ingestion, hedonic models, scenarios and sensitivity analysis) is experimental and has not yet been run with real public data.

## IFIX (B3)

The IFIX data are retrieved through the service used by the B3 historical statistics page. This service has no public documentation, so retrieval may fail if it changes. The current month is excluded; the reference date is recorded for reproducibility. The B3 data redistribution license must be checked before publishing the data.
