# INDICIA — Architecture

## Product definition

INDICIA is a Python-first, local data tool and reusable library for discovering curated public datasets, acquiring them, inspecting local files, and preparing data for analysis.

The currently implemented user interfaces are:
- a command-line interface (CLI);
- a text-based interactive assistant;
- the public Python package API.

A desktop GUI or browser application is not implemented. The library remains usable without either interface.

## Current end-to-end workflows

### Institutional dataset workflow

Catalog selection or direct CLI parameters → explicit confirmation in the CLI (or assistant confirmation) → shared application service in `fluxo.py` → institutional connector → local raw cache in `DataStore` → CSV publication and `.origem.json` receipt.

The CLI and assistant call the same acquisition service. The assistant does not call the CLI, capture its output, or parse printed JSON.

### Generic file download workflow

Explicit `indicia download` request → `DownloadManager` → streamed HTTP(S) transfer to a temporary file → size and optional SHA-256 validation → atomic publication of one file → `DownloadReceipt`.

This generic downloader is a separate path from the institution-specific connector workflow. Both paths share the low-level HTTP retry helper `fetch_url_bytes`, but connector results are cached through `DataStore` and published by `fluxo.py`.

### Local inspection and preparation workflow

Local path → `data.py` reader → format detection and tabular loading → optional schema validation, key audit, municipality-code validation, or explicit join → CLI JSON summary or conversion output.

Inspection does not upload the local file. ZIP inspection reads one supported member in memory; it does not extract the archive to disk.

## Implemented modules and actual responsibilities

| Area | Current implementation | Boundary and limitation |
|---|---|---|
| Catalog | `catalog.py` — `DatasetRecord`, curated records, theme grouping and local text search | Not a remote discovery engine. `source` and `parameters` are structured; `download_command` is a derived compatibility field. |
| Discovery | `discovery.py`, plus catalog search | Scientific scenario discovery and local catalog search are distinct capabilities. Institution-wide crawling is not implemented. |
| Connectors | `connectors/` — SIDRA, Banco Central SGS, Ipeadata and optional DATASUS SIM/SINASC adapters | Adapters validate and parse provider responses and currently depend directly on `DataStore`. They return `ConnectorResult` with a pandas DataFrame and metadata. |
| Shared acquisition service | `fluxo.py` — `acquire_dataset` and `save_connector_result` | Orchestrates supported connectors and publishes CSV plus a provenance sidecar. It is the common entry point for the CLI and assistant. |
| Generic transport | `acquisition.py` — `DownloadManager`, request/receipt types and `fetch_url_bytes` | Streams generic HTTP(S) files, enforces limits and optional hash checks. It does not provide resumable downloads or archive extraction. |
| Cache and storage | `sources.py` — `DataStore`, raw files and `manifest.json` | The cache is separate from the user-facing CSV destination. The module also still contains SIDRA query construction and response parsing. |
| Inspection and preparation | `data.py` — CSV/TSV, Parquet, JSON, XLSX and ZIP readers; schema/key audits; municipality-code validation; explicit joins | Reading, validation and transformation helpers currently share one module. There is no independent preparation package yet. |
| Provenance | `connectors/*`, `fluxo.py`, `sources.py`, `provenance.py` | Acquisition metadata is assembled by connectors and written as a sidecar by the shared flow. `provenance.py` provides canonical JSON, fingerprints and execution manifests; it is not yet a single provenance service for every workflow. |
| Scientific evidence | `comparison.py`, `decisions.py`, `discovery.py`, `scan.py`, `scenarios.py`, `study.py`, `reporting.py`, `research.py`, `manuscript.py`, `validation.py` | Downstream analytical capabilities. Data acquisition and inspection do not require the scientific engine. |

## Current dependency direction

The implemented institutional path is:

```text
CLI ───────────────┐
                   ├──> fluxo.acquire_dataset()
Assistant ─────────┘             │
                                 v
                         institution connector
                                 │
                                 v
                         DataStore (sources.py)
                                 │
                                 v
                         raw cache + manifest

fluxo.save_connector_result()
          │
          ├──> CSV in the chosen output folder
          └──> matching .origem.json receipt

CLI generic download ──> DownloadManager (acquisition.py)

CLI inspect/convert ──> data.py
Scientific modules ────> analysis inputs and metadata
```

This is a modular monolith. There are no services, queues, remote backend, or database server.

## Important implementation details

- **SIDRA:** `SidraConnector` delegates query construction, cache access and parsing to the legacy SIDRA functions in `sources.py`.
- **Banco Central:** `BcbSgsConnector` currently uses the JSON SGS endpoint. Its live validation applies only to the exact queries recorded in the README; it should not be described as validation of every SGS series or endpoint.
- **Ipeadata:** `IpeadataConnector` uses the documented OData v4 API, including metadata, numeric observations and pagination constrained to the official API host.
- **DATASUS:** SIM and SINASC are optional connectors using PySUS. The effective delivery path is PySUS DuckLake/S3; the FTP address is recorded as the institutional origin, not represented as the direct transport used by INDICIA.
- **Cache identity:** source ID, parameters and endpoint URL identify a cache entry. Legacy entries are reused only when their recorded URL and parameters match the current request.
- **Publication:** the shared flow stages both output files and publishes them without replacing existing destinations. If publication of the provenance sidecar fails after the CSV is linked, the CSV publication is rolled back. This is not a crash-proof multi-file transaction.
- **Provenance:** the sidecar records source, parameters, acquisition metadata and the SHA-256 of the published CSV. Raw response hashes are retained in connector metadata when available.

## Architectural debt intentionally left visible

1. `sources.py` combines the generic cache/store with SIDRA-specific query and parsing code.
2. Connectors depend directly on `DataStore`; transport, cache policy and provider parsing are not yet independently replaceable.
3. `data.py` combines file readers, validation, auditing and explicit transformation helpers.
4. Provenance is a set of compatible dictionaries and sidecars, not yet one versioned typed contract across every operation.
5. Cache fetch/write operations are not yet serialized per dataset key across competing processes.
6. The generic downloader and connector acquisition pipeline are related but remain separate application paths.
7. The interactive assistant is a terminal interface; a desktop GUI is future work.

These are known boundaries for later refactoring, not claims that the corresponding abstractions already exist.

## Security and integrity baseline

- Network acquisition is opt-in; showing a catalog item does not start a transfer.
- Generic downloads are streamed, size-limited, hashed and atomically published as individual files.
- Existing output files are not overwritten by default.
- Cache identifiers and file suffixes are validated before constructing paths.
- Cache entries are checked against their recorded endpoint, parameters and content hash.
- ZIP inspection reads a single supported member without extracting it to the filesystem.
- DATASUS microdata remain sensitive at the record level; the tool does not attempt re-identification.

## Non-goals

- indiscriminate scraping or bulk harvesting;
- executing downloaded code or macros;
- silently extracting archives;
- uploading local datasets to a remote service;
- requiring a cloud account or hosted backend;
- replacing specialist statistical, GIS or visualization software;
- introducing microservices before scale or deployment needs justify them.

## Compatibility

The package remains Python-first. Existing public analytical APIs are preserved. The CLI and assistant are clients of the shared acquisition service, and the library does not require a graphical interface.
