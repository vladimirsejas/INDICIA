# Contributing to INDICIA

Thank you for your interest in contributing to INDICIA. Contributions are welcome through GitHub, subject to the project's scientific and data-integrity principles.

## Development setup

Use Python 3.10 or newer. Clone the repository, enter its directory, and install the project with its test dependencies:

```bash
python -m pip install -e ".[test]"
```

## Running the tests

Run the test suite from the repository root with:

```bash
python -m pytest
```

Please describe the environment and relevant test command when reporting a test failure. Do not claim that tests pass unless they have actually been run.

## Reporting an issue

Before opening an issue, check whether the same problem or proposal has already been reported. Open an issue through the repository's GitHub Issues page and include, where applicable:

- a clear title and description;
- steps to reproduce a problem;
- the expected and observed behavior;
- relevant error messages and environment details;
- a minimal example or small, shareable input when appropriate.

Do not upload confidential, personal, restricted, or improperly licensed data.

## Proposing a change

For a code or documentation change:

1. Open or identify an issue describing the problem or proposed improvement.
2. Create a focused branch from the appropriate project branch.
3. Make a small, clearly scoped change.
4. Open a pull request describing its purpose, approach, and any limitations.
5. Link the related issue when one exists and respond to review feedback.

Pull requests should be focused and should not combine unrelated changes. Please do not merge your own pull request unless the repository maintainers have explicitly authorized it.

## What we expect

- Include or update relevant tests with code changes.
- Preserve existing behavior unless the change explicitly documents why it must change.
- Do not break existing tests or silently weaken their assertions.
- Do not invent data, observations, sources, metadata, or research results.
- Document assumptions, transformations, exclusions, provenance, and limitations where relevant.
- Keep scientific interpretation separate from what the data and analyses actually establish.
- Respect source licenses and do not redistribute data without permission.
- Keep changes reproducible and explain any new dependency.

## Getting support

Support is provided through GitHub Issues. INDICIA is maintained on a voluntary, best-effort basis. There is no guaranteed response time, resolution deadline, or service-level agreement. Please provide enough detail for other contributors to understand and investigate the request.
