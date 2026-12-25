# INDICIA — Architecture

## Product definition

INDICIA is a local-first scientific data discovery, acquisition, inspection, and preparation application, with a reusable Python library underneath.

It has two supported ways of being used:

1. **Independent application:** a local user interface for searching the curated catalog, reviewing dataset metadata, choosing filters and destinations, downloading, and inspecting files.
2. **Python library:** stable public APIs that scripts and other applications can import for the same acquisition and validation workflows.

The application is a client of the library. It must not reimplement download, cache, validation, or provenance rules.

## Core workflow

Search or select a known dataset → review source and terms → configure parameters → explicitly approve acquisition → download to a chosen location → verify integrity → inspect structure → optionally prepare or integrate → save a provenance receipt.

No network transfer starts merely because a result was displayed. The user must explicitly request each acquisition.

## Architectural layers

- **Catalog:** typed metadata for datasets, institutions, documentation, formats, coverage, access conditions, and acquisition capabilities.
- **Discovery:** search the local curated catalog first; later, add institution-specific discovery APIs behind adapters.
- **Connectors:** one adapter per institution or stable API family. Adapters describe parameters and turn a selected dataset into a download/query request.
- **Acquisition:** streamed HTTP(S) transfer, timeouts, size limits, integrity checks, atomic publication, and explicit overwrite policy.
- **Storage:** user-selected destinations plus an optional managed cache. Raw source files remain unchanged.
- **Inspection:** format detection and read-only previews, row/column counts, schema, missingness, and duplicate summaries.
- **Preparation:** explicit format conversion, key validation, joins, and transformations. Every transformation is recorded.
- **Provenance:** source URL, parameters, acquisition timestamp, file size, SHA-256, software version, and transformation history.
- **Scientific evidence:** existing scenario comparison and robustness modules remain available as a downstream capability, not as a requirement for downloading data.
- **Application UI:** a thin local desktop experience over public library APIs. It owns presentation and user interaction only.

## Dependency direction

Application UI → public Python API → catalog / connectors / acquisition / inspection / preparation / provenance.

The existing scientific analysis modules may consume prepared data and provenance. Core acquisition must not depend on the statistical engine.

## First implementation slice (0.4 foundation)

The first slice deliberately implements only generic, explicit HTTP(S) file acquisition:

- caller supplies a source identifier, URL, destination, optional expected SHA-256, size limit, timeout, and overwrite policy;
- transfer is streamed to a temporary file in the destination directory;
- empty responses and size-limit violations are rejected;
- expected SHA-256 is checked before publication;
- publication is atomic and does not overwrite an existing file by default;
- a receipt returns the final path, source URL, size, SHA-256, content type, and UTC acquisition time.

This is a library foundation. It is not yet a complete graphical application, resumable downloader, archive extractor, or institutional adapter.

## Next slices

1. Add a typed dataset catalog contract and adapt the existing SIDRA fetcher to the shared acquisition/storage conventions without breaking its public API.
2. Add format inspection for CSV and Parquet, then ZIP/DBC through source-specific, safe extraction policies.
3. Add institution adapters, starting with IBGE SIDRA and then DATASUS.
4. Add a CLI as a thin application entry point.
5. Add a local GUI only after the public API and end-to-end workflow are stable.
6. Add INEP, IPEA, Banco Central, and international catalogs incrementally.

## Non-goals

- indiscriminate web scraping or automatic bulk harvesting;
- executing downloaded code or macros;
- silently extracting archives;
- uploading user datasets to a remote service;
- requiring cloud accounts or a hosted backend;
- replacing specialist statistical, GIS, or visualization software.

## Security and integrity baseline

Downloads are explicit, size-limited, streamed, and hashed. Existing files are protected by default. Archive extraction, when introduced, must reject path traversal, symlinks, and decompression bombs. The local application must bind only to loopback by default and must not expose arbitrary URL fetching as an unauthenticated network service.

## Compatibility

The package remains Python-first and keeps its existing scientific APIs. New acquisition capabilities are additive. The UI is optional and must not become a mandatory dependency of the library.
