import json

import pandas as pd
import pytest

from indicia.cli import main


def test_catalog_command_lists_curated_sources(capsys):
    assert main(["catalog", "list", "--json"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert any(item["institution"] == "IBGE" for item in output)


def test_inspect_command_reports_shape_and_missing_values(tmp_path, capsys):
    path = tmp_path / "sample.csv"
    pd.DataFrame({"id": ["a", "b"], "value": [1, None]}).to_csv(path, index=False)

    assert main(["inspect", str(path), "--key", "id"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["rows"] == 2
    assert output["columns"][1]["missing"] == 1
    assert output["key_audit"]["duplicate_key_rows"] == 0


def test_inspect_command_rejects_missing_key_column(tmp_path):
    path = tmp_path / "sample.csv"
    pd.DataFrame({"id": ["a"]}).to_csv(path, index=False)
    with pytest.raises(ValueError, match="Key columns not found"):
        main(["inspect", str(path), "--key", "unknown"])
