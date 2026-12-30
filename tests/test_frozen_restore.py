import hashlib
import json
from pathlib import Path

import pytest

from calibration import build_frozen_sample as sample


def _hash(b):
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def state(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / "calibration").mkdir(parents=True)
    payload = b"quarter,value\r\n1990-03-31,1.0\r\n"
    manifest = {"dataset": {"sha256": _hash(payload), "path": "calibration/frozen/sample.csv"},
                "sources": [{"series_id": "X", "sha256": _hash(b"source")}]}
    path = root / "calibration/FROZEN_SAMPLE_MANIFEST.json"
    original = json.dumps(manifest).encode()
    path.write_bytes(original)
    monkeypatch.setattr(sample, "ROOT", root)
    monkeypatch.setattr(sample, "OUT", root / "calibration/frozen")
    return root, path, original, manifest, payload


def test_exact_historical_restore(state, tmp_path):
    root, path, original, manifest, payload = state
    source = tmp_path / "historical.csv"
    source.write_bytes(payload)
    sample.main(["--restore", str(source)])
    assert (root / manifest["dataset"]["path"]).read_bytes() == payload
    assert path.read_bytes() == original


def test_lf_restore_requires_exact_crlf_hash(state, tmp_path):
    root, path, original, manifest, payload = state
    source = tmp_path / "historical.csv"
    source.write_bytes(payload.replace(b"\r\n", b"\n"))
    sample.main(["--restore", str(source)])
    assert (root / manifest["dataset"]["path"]).read_bytes() == payload
    assert path.read_bytes() == original


def test_wrong_hash_never_overwrites_existing_frozen_file(state, tmp_path):
    root, path, original, manifest, payload = state
    target = root / manifest["dataset"]["path"]
    target.parent.mkdir()
    target.write_bytes(payload)
    wrong = tmp_path / "revised.csv"
    wrong.write_bytes(payload.replace(b"1.0", b"2.0"))
    with pytest.raises(ValueError, match="no write"):
        sample.main(["--restore", str(wrong)])
    assert target.read_bytes() == payload
    assert path.read_bytes() == original


def test_wrong_hash_does_not_create_frozen_file(state, tmp_path):
    root, path, original, manifest, payload = state
    source = tmp_path / "revised.csv"
    source.write_bytes(b"unrelated")
    with pytest.raises(ValueError):
        sample.main(["--restore", str(source)])
    assert not (root / manifest["dataset"]["path"]).exists()
    assert path.read_bytes() == original


def test_latest_retrieval_cannot_redefine_frozen_manifest(state, monkeypatch):
    root, path, original, manifest, payload = state
    target = root / manifest["dataset"]["path"]
    target.parent.mkdir()
    target.write_bytes(payload)
    def revised(output):
        return {"dataset":{"sha256":_hash(b"revised"),"path":"sample.csv"},
                "sources":[{"series_id":"X","sha256":_hash(b"changed")}]}
    monkeypatch.setattr(sample, "build_candidate", revised)
    with pytest.raises(SystemExit, match="no frozen write"):
        sample.main([])
    assert target.read_bytes() == payload
    assert path.read_bytes() == original


def test_candidate_is_distinct_ignored_directory(state, monkeypatch):
    root, path, original, manifest, payload = state
    received = []
    def candidate(output):
        received.append(output)
        output.mkdir(parents=True)
        (output/"sample.csv").write_bytes(b"revised")
        return {"dataset":{"sha256":_hash(b"revised"),"path":"sample.csv"}}
    monkeypatch.setattr(sample,"build_candidate",candidate)
    sample.main(["--candidate"])
    assert received[0].parent == root/"calibration/frozen/candidates"
    assert not (root/manifest["dataset"]["path"]).exists()
    assert path.read_bytes()==original


def test_same_dataset_different_source_is_not_exact_source_reproduction(state, monkeypatch):
    root, path, original, manifest, payload = state
    def source_change(output):
        return {"dataset":{"sha256":_hash(payload),"path":"sample.csv"},
                "sources":[{"series_id":"X","sha256":_hash(b"changed")}]}
    monkeypatch.setattr(sample,"build_candidate",source_change)
    with pytest.raises(SystemExit,match="Source hash mismatches"):
        sample.main([])
    assert not (root/manifest["dataset"]["path"]).exists()
    assert path.read_bytes()==original


def test_matching_source_and_dataset_accept_exact_bytes(state, monkeypatch):
    root, path, original, manifest, payload = state
    def exact(output):
        (output/"sample.csv").write_bytes(payload)
        return {"dataset":{"sha256": _hash(payload), "path":"sample.csv"},
                "sources": manifest["sources"]}
    monkeypatch.setattr(sample,"build_candidate",exact)
    sample.main([])
    assert (root/manifest["dataset"]["path"]).read_bytes() == payload
    assert path.read_bytes()==original


def test_candidate_raw_data_is_ignored():
    import subprocess
    repo = Path(__file__).resolve().parents[1]
    for path in ("calibration/frozen/candidates/20260920/raw/X.csv",
                 "calibration/frozen/candidates/20260920/CANDIDATE_MANIFEST.json"):
        assert subprocess.run(["git","check-ignore",path],cwd=repo,capture_output=True).returncode == 0


def test_historical_reader_falls_back_only_to_exact_vintage_hash(monkeypatch):
    import pandas as pd
    from datetime import datetime
    old = pd.Series([1.0], index=pd.DatetimeIndex([datetime(1990, 1, 1)], name="date"), name="X")
    revised = old * 2
    digest = _hash(old.to_csv(lineterminator="\r\n").encode())
    frozen = {"sources":[{"series_id":"X","sha256":digest}],"retrieved_at_utc":"2026-09-20T16:34:10.205688+00:00"}
    monkeypatch.setattr(sample,"fred",lambda sid:(revised,"current"))
    def dated(sid,vintage):
        assert vintage=="2026-09-20"
        return old,"vintage"
    monkeypatch.setattr(sample,"alfred",dated)
    result,url=sample.historical_reader(frozen)("X")
    assert result.equals(old) and url=="vintage"


def test_historical_reader_never_accepts_different_hash(monkeypatch):
    import pandas as pd
    revised=pd.Series([2.0],index=pd.DatetimeIndex(["1990-01-01"],name="date"),name="X")
    frozen={"sources":[{"series_id":"X","sha256":_hash(b"old")}],"retrieved_at_utc":"2026-09-20T16:34:10+00:00"}
    monkeypatch.setattr(sample,"fred",lambda sid:(revised,"current"))
    monkeypatch.setattr(sample,"alfred",lambda sid,vintage:(revised,"vintage"))
    with pytest.raises(ValueError,match="Cannot recover original X"):
        sample.historical_reader(frozen)("X")
