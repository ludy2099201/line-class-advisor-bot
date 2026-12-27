import importlib.util
from pathlib import Path


def load_validator():
    script = Path(__file__).resolve().parents[1] / "scripts" / "validate_notion_schema.py"
    spec = importlib.util.spec_from_file_location("validate_notion_schema", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NotionResponse:
    def __init__(self, properties, status_code=200):
        self._properties = properties
        self.status_code = status_code

    def json(self):
        return {"properties": self._properties}


def properties_for(contract, include_optional=False):
    properties = {}
    for name, (allowed_types, required) in contract.items():
        if required or include_optional:
            properties[name] = {"type": sorted(allowed_types)[0]}
    return properties


def set_all_database_ids(monkeypatch, validator):
    for env_name, _, _ in validator.CONTRACTS:
        monkeypatch.setenv(env_name, f"db-{env_name}")


def test_schema_validator_requires_token(monkeypatch, capsys):
    validator = load_validator()
    monkeypatch.delenv("NOTION_API_TOKEN", raising=False)

    assert validator.main([]) == 2
    assert "NOTION_API_TOKEN_missing" in capsys.readouterr().out


def test_schema_validator_passes_required_contracts(monkeypatch, capsys):
    validator = load_validator()
    monkeypatch.setenv("NOTION_API_TOKEN", "test-token")
    set_all_database_ids(monkeypatch, validator)

    responses = {}
    for env_name, _, contract in validator.CONTRACTS:
        responses[f"db-{env_name}"] = properties_for(contract)

    def fake_get(url, headers, timeout):
        database_id = url.rsplit("/", 1)[-1]
        assert headers["Authorization"] == "Bearer test-token"
        assert timeout == 15
        return NotionResponse(responses[database_id])

    monkeypatch.setattr(validator.requests, "get", fake_get)

    assert validator.main([]) == 0
    output = capsys.readouterr().out
    assert "schema_check status=passed" in output
    assert "test-token" not in output


def test_schema_validator_reports_missing_required_and_bad_optional_type(monkeypatch, capsys):
    validator = load_validator()
    monkeypatch.setenv("NOTION_API_TOKEN", "test-token")
    set_all_database_ids(monkeypatch, validator)

    responses = {}
    for env_name, _, contract in validator.CONTRACTS:
        properties = properties_for(contract, include_optional=True)
        if env_name == "NOTION_DB_FAQ":
            properties.pop("問題")
        if env_name == "NOTION_DB_NOTES":
            properties["課程"] = {"type": "date"}
        responses[f"db-{env_name}"] = properties

    def fake_get(url, headers, timeout):
        database_id = url.rsplit("/", 1)[-1]
        return NotionResponse(responses[database_id])

    monkeypatch.setattr(validator.requests, "get", fake_get)

    assert validator.main([]) == 1
    output = capsys.readouterr().out
    assert "FAQ:property_missing:問題" in output
    assert "Notes:type_mismatch:課程:expected_rich_text:actual_date" in output
    assert "test-token" not in output


def test_schema_validator_reports_missing_database_config(monkeypatch, capsys):
    validator = load_validator()
    monkeypatch.setenv("NOTION_API_TOKEN", "test-token")
    for env_name, _, _ in validator.CONTRACTS:
        monkeypatch.delenv(env_name, raising=False)

    assert validator.main([]) == 1
    output = capsys.readouterr().out
    assert "FAQ:config_missing:NOTION_DB_FAQ" in output
    assert "Notes:config_missing:NOTION_DB_NOTES" in output
    assert "test-token" not in output


def test_schema_validator_can_skip_disabled_notes_database(monkeypatch, capsys):
    validator = load_validator()
    monkeypatch.setenv("NOTION_API_TOKEN", "test-token")
    set_all_database_ids(monkeypatch, validator)
    monkeypatch.delenv("NOTION_DB_NOTES", raising=False)

    responses = {}
    for env_name, _, contract in validator.CONTRACTS:
        if env_name != "NOTION_DB_NOTES":
            responses[f"db-{env_name}"] = properties_for(contract)

    def fake_get(url, headers, timeout):
        database_id = url.rsplit("/", 1)[-1]
        return NotionResponse(responses[database_id])

    monkeypatch.setattr(validator.requests, "get", fake_get)

    assert validator.main(["--skip", "NOTION_DB_NOTES"]) == 0
    assert "schema_check status=passed" in capsys.readouterr().out


def test_schema_contract_database_env_vars_are_documented():
    validator = load_validator()
    env_example = (Path(__file__).resolve().parents[1] / ".env.example").read_text()
    missing = [env_name for env_name, _, _ in validator.CONTRACTS if f"{env_name}=" not in env_example]
    assert missing == []
