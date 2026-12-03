#!/usr/bin/env python3
"""Implement a fictional forge using only the public JSON wire contract."""

import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Return synthetic discovery, revision or checkout evidence."""
    request = json.load(sys.stdin)
    assert os.environ["NOCTIS_CREDENTIAL"] == "noctis-conformance-synthetic-token"
    assert "UNRELATED_SENTINEL" not in os.environ
    params = request["parameters"]
    scope = params["scope"]
    revision = {"algorithm": "sha1", "oid": "a" * 40}
    native_id = "fictional-repository-001"
    operation = request["operation"]
    if operation == "discover_repositories":
        result = {"scope": scope, "coverage": "complete", "repositories": [{
            "native_id": native_id, "namespace": scope["namespace"], "name": "fixture",
            "canonical_path": scope["namespace"] + "/fixture",
            "clone_url": "https://forge.example.invalid/group/fixture.git",
            "default_branch": "main", "source_state": "resolved", "revision": revision,
            "archived": False, "fork": False, "private": True,
        }]}
    else:
        assert params["native_id"] == native_id
        if operation == "resolve_revision":
            assert params["branch"] == "main"
            result = {"scope": scope, "native_id": native_id, "branch": params["branch"],
                      "source_state": "resolved", "revision": revision}
        elif operation == "checkout":
            assert params["revision"] == revision
            workspace = Path(params["workspace"])
            (workspace / "revision.json").write_text(json.dumps(revision), encoding="utf-8")
            (workspace / "source.txt").write_text("synthetic source\n", encoding="utf-8")
            result = {"scope": scope, "native_id": native_id, "revision": revision,
                      "workspace": str(workspace)}
        else:
            raise ValueError("unsupported fixture operation")
    response = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
    print(json.dumps(dict(response, outcome="success", result=result, errors=[])))


if __name__ == "__main__":
    main()
