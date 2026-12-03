#!/usr/bin/env python3
"""Produce fictional scanner evidence without any application imports."""

import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Check the fictional checkout and create an individual report and auxiliary output."""
    request = json.load(sys.stdin)
    assert request["operation"] == "scan"
    assert "NOCTIS_CREDENTIAL" not in os.environ
    assert "UNRELATED_SENTINEL" not in os.environ
    params = request["parameters"]
    source = Path(params["source_workspace"])
    assert json.loads((source / "revision.json").read_text(encoding="utf-8")) == params["revision"]
    assert (source / "source.txt").read_text(encoding="utf-8") == "synthetic source\n"
    assert params["expected_analyzers"] == ["FIXTURE_ANALYZER"]
    output = Path(params["output_root"])
    (output / "sarif").mkdir()
    report = {"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "fixture"}}, "results": []}]}
    (output / "sarif/fixture.sarif").write_text(json.dumps(report), encoding="utf-8")
    (output / "auxiliary.txt").write_text("preserve this fixture\n", encoding="utf-8")
    result = {key: params[key] for key in ("project_id", "generation_id", "revision", "output_root", "configuration_digest")}
    result.update(tool={"name": "fixture", "version": "1", "image_digest": None}, execution="completed",
                  analyzers=[{"analyzer_id": "FIXTURE_ANALYZER", "status": "complete", "reason": None,
                              "findings_count": 0, "sarif_supported": True}],
                  artifacts=[{"path": "sarif/fixture.sarif", "role": "individual_sarif", "analyzer_id": "FIXTURE_ANALYZER"}])
    response = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
    print(json.dumps(dict(response, outcome="success", result=result, errors=[])))


if __name__ == "__main__":
    main()
