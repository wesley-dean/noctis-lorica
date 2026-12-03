#!/usr/bin/env python3
"""Consume a fictional SARIF artifact using only the public wire contract."""

import hashlib
import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Verify selected report bytes and return fictional destination bindings."""
    request = json.load(sys.stdin)
    assert request["operation"] == "consume_sarif"
    assert os.environ["NOCTIS_CREDENTIAL"] == "noctis-conformance-synthetic-token"
    assert "UNRELATED_SENTINEL" not in os.environ
    params = request["parameters"]
    assert params["source_workspace"] is None
    artifact = params["artifact"]
    assert artifact["role"] == "individual_sarif"
    data = (Path(params["artifact_root"]) / artifact["path"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == artifact["sha256"]
    assert json.loads(data)["runs"][0]["results"] == []
    assert params["bindings"] == {"project": None, "context": None, "stream": None}
    result = {key: params[key] for key in ("project_id", "generation_id", "revision", "scanner_instance_id", "analyzer_id", "artifact")}
    result.update(status="confirmed", bindings={"project": "fixture-product", "context": "fixture-engagement", "stream": "fixture-test"})
    response = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
    print(json.dumps(dict(response, outcome="success", result=result, errors=[])))


if __name__ == "__main__":
    main()
