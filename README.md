# INDICIA
## Scientific Data Discovery, Acquisition & Preparation

INDICIA is a local-first scientific data tool and Python library. Its purpose is to help researchers and developers discover known data sources, acquire datasets explicitly, inspect and prepare files, and preserve a verifiable record of where data came from.

The project has two complementary interfaces over the same core:
- **Independent application:** a local user interface for catalog search, dataset selection, downloads, inspection, and preparation. The graphical application will be introduced after the library workflow is stable.
- **Python library:** reusable APIs for scripts and other applications.

The existing scientific robustness and research modules remain available as downstream capabilities. They are not required to download or inspect data.

## Current capabilities

- Curated catalog entries for IBGE SIDRA, DATASUS, and IPEAData.
- Cached SIDRA acquisition with SHA-256 manifest and offline mode through DataStore and fetch_sidra.
- Generic explicit HTTP(S) downloads through DownloadManager.
- Streamed transfers with configurable timeouts and maximum size.
- Optional expected SHA-256 verification.
- Atomic publication and no-overwrite-by-default behavior.
- CSV and Parquet ingestion, schema checks, missingness and duplicate audits.
- Strict seven-digit IBGE municipality-code validation and explicit joins.
- Scientific scenario comparison, robustness analysis, and reproducibility reporting.

## Install

    python -m pip install -e ".[test]"
    python -m pytest

## Generic download example

    from indicia import DownloadManager, DownloadRequest

    request = DownloadRequest(
        source_id="my_public_dataset",
        url="https://example.org/dataset.csv",
        destination="./data/raw/dataset.csv",
        max_bytes=500_000_000,
    )

    receipt = DownloadManager().download(request)
    print(receipt.to_dict())

Downloads are always explicitly requested. Existing files are not overwritten unless overwrite=True is supplied. The first acquisition requires network access.

## IBGE SIDRA example

    from indicia import DataStore, SidraQuery, fetch_sidra

    store = DataStore("./data/cache")
    query = SidraQuery(table="4709", variable="93", period="2022")
    frame, metadata = fetch_sidra(query, store, value_column="population")

## Architecture

See docs/ARCHITECTURE.md for the product definition, dependency direction, security baseline, and staged roadmap.

The first generic acquisition implementation supports HTTP and HTTPS file transfers. It is not yet a resumable downloader, archive extractor, web crawler, or graphical application. Institutional adapters and the local GUI will be added incrementally.

## Scientific interpretation

The existing research demonstration is ecological, cross-sectional, and exploratory. It does not establish causality, individual-level relationships, or welfare effects. GDP at current prices is not household income. HC3 covariance does not correct spatial dependence, omitted-variable bias, or measurement error.

## Data integrity

Raw downloads are preserved unchanged. Acquisition receipts record source URL, timestamp, size, content type, and SHA-256. CSV and Parquet are supported by the existing ingestion layer. Municipal codes must already be valid seven-digit IBGE codes; invalid codes are rejected rather than silently padded. Join keys, join type, and expected cardinality must be declared.

## License

INDICIA is open source under the MIT License (see LICENSE).
