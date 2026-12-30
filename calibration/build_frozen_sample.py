"""Build the immutable pre-pandemic U.S. estimation sample from official FRED series.

No scenario-period observation enters this file: the hard cutoff is 2019-12-31.
FRED graph downloads are public, official, and intentionally use latest-revised
pre-cutoff history. Real-time meeting packets are handled separately.
"""
from __future__ import annotations
import argparse, hashlib, io, json, os, platform, subprocess, tempfile, urllib.parse, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/"calibration"/"frozen"
START="1990-01-01"; CUTOFF="2019-12-31"
SERIES={
 "PCEPI":("PCE price index","quarterly last; annualized log difference"),
 "PCEPILFE":("Core PCE price index","quarterly last; annualized log difference"),
 "GDPC1":("Real gross domestic product","quarterly; log growth"),
 "GDPPOT":("CBO real potential GDP","quarterly; output gap"),
 "UNRATE":("Civilian unemployment rate","quarterly mean"),
 "FEDFUNDS":("Effective federal funds rate","quarterly mean"),
 "MICH":("University of Michigan expected inflation","quarterly mean"),
 "NFCI":("Chicago Fed National Financial Conditions Index","quarterly mean"),
 "TOTALSL":("Total consumer credit owned and securitized","quarterly last; annualized log growth"),
 "DCOILWTICO":("WTI crude oil price","quarterly mean; annualized log difference")}

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def parse_series(content, series, column):
    d = pd.read_csv(io.BytesIO(content))
    if len(d.columns) != 2 or d.columns[0] not in ("DATE", "observation_date") or d.columns[1] != column:
        raise ValueError(f"Unexpected official response schema for {series}")
    d.columns = ["date", series]
    d["date"] = pd.to_datetime(d.date, errors="raise")
    d[series] = pd.to_numeric(d[series], errors="coerce")
    result = d.set_index("date")[series]
    if not result.index.is_unique or not result.index.is_monotonic_increasing:
        raise ValueError(f"Unexpected date ordering or duplicates for {series}")
    return result.loc[START:CUTOFF]


def official_get(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "Economic-War-Room-research-preview/0.9"})
    with urllib.request.urlopen(req, timeout=45) as response:
        return response.read()


def fred(series):
    url=f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={START}&coed={CUTOFF}"
    return parse_series(official_get(url),series,series),url


def alfred(series, vintage):
    # Official keyless ALFRED download form; date is fixed by original manifest.
    url=f"https://alfred.stlouisfed.org/series/downloaddata?seid={series}"
    fields={"form[units]":"lin","form[obs_start_date]":START,
            "form[obs_end_date]":vintage,"form[entered_vintage_dates]":vintage,
            "form[file_type]":"2","form[file_format]":"csv","form[download_data]":"Download data"}
    body=official_get(url, urllib.parse.urlencode(fields).encode())
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        names=[n for n in archive.namelist() if n.endswith(".csv")]
        if len(names)!=1:
            raise ValueError("Expected exactly one ALFRED CSV")
        values=parse_series(archive.read(names[0]),series,f"{series}_{vintage.replace('-', '')}")
    return values,url


def historical_reader(frozen):
    expected={source["series_id"]:source["sha256"] for source in frozen["sources"]}
    vintage=frozen["retrieved_at_utc"][:10]

    def read(series):
        # Prefer as-of for revised NFCI and the two series whose vintage route
        # was independently verified; either route must pass the same hash.
        dated=lambda sid:alfred(sid,vintage)
        methods=(("alfred",dated),("fred",fred)) if series in ("NFCI","UNRATE","FEDFUNDS") else (("fred",fred),("alfred",dated))
        errors=[]
        for name,method in methods:
            try:
                values,url=method(series)
                actual=hashlib.sha256(values.rename(series).to_csv(lineterminator="\r\n").encode("utf-8")).hexdigest()
                if actual!=expected[series]:
                    errors.append(f"{name}: hash mismatch ({actual})")
                    continue
                print(json.dumps({"series":series,"source":name,"vintage":vintage if name=="alfred" else None,"sha256":actual,"url":url}),flush=True)
                return values,url
            except Exception as exc:
                errors.append(f"{name}: {type(exc).__name__}: {exc}")
        raise ValueError(f"Cannot recover original {series}: {'; '.join(errors)}")
    return read
def qmean(s): return s.resample("QE").mean()
def qlast(s): return s.resample("QE").last()
def annualized_log(s):
    import numpy as np
    return 400*np.log(s).diff()
def build_candidate(output, source_reader=None):
    import numpy as np
    source_reader = fred if source_reader is None else source_reader
    output.mkdir(parents=True,exist_ok=True); raw=output/"raw"; raw.mkdir(exist_ok=True)
    series={}; sources=[]
    for sid,(name,transform) in SERIES.items():
        s,url=source_reader(sid); p=raw/f"{sid}.csv"; s.rename(sid).to_csv(p, lineterminator="\r\n")
        sources.append({"series_id":sid,"name":name,"url":url,"range":[str(s.index.min().date()),str(s.index.max().date())],"raw_rows":int(len(s)),"raw_nulls":int(s.isna().sum()),"transformation":transform,"sha256":sha(p)})
        series[sid]=s
    q=pd.DataFrame(index=pd.date_range("1990-03-31","2019-12-31",freq="QE"))
    q["headline_inflation"]=annualized_log(qlast(series["PCEPI"]))
    q["core_inflation"]=annualized_log(qlast(series["PCEPILFE"]))
    q["gdp_growth"]=annualized_log(qlast(series["GDPC1"]))
    q["output_gap"]=100*(qlast(series["GDPC1"])/qlast(series["GDPPOT"])-1)
    q["unemployment"]=qmean(series["UNRATE"]); q["policy_rate"]=qmean(series["FEDFUNDS"])
    q["expected_inflation"]=qmean(series["MICH"]); q["financial_conditions"]=qmean(series["NFCI"])
    q["credit_growth"]=annualized_log(qlast(series["TOTALSL"])); q["energy_inflation"]=annualized_log(qmean(series["DCOILWTICO"]))
    q["real_policy_rate"]=q.policy_rate-q.expected_inflation
    q.index.name="quarter"; dataset=output/"us_macro_1990q1_2019q4.csv"; q.round(8).to_csv(dataset, lineterminator="\r\n")
    manifest={"title":"Economic War Room frozen U.S. estimation sample","retrieved_at_utc":datetime.now(timezone.utc).isoformat(),"observation_range":[START,CUTOFF],"estimation_sample":["1991Q2","2019Q4"],"cutoff_rationale":"2019Q4 is the last pre-pandemic quarter and precedes the 2021-23 evaluation episode; it was fixed before estimation and not chosen for fit.","frequency":"quarterly","missing_data":"Equation-specific complete-case rows after lag construction; no imputation.","revision_policy":"Latest-revised official history is accepted for coefficient estimation; real-time evaluation packets use meeting-date availability separately.","dataset":{"path":dataset.name,"rows":int(len(q)),"columns":list(q.columns),"sha256":sha(dataset)},"sources":sources,"software":{"python":platform.python_version(),"pandas":pd.__version__,"numpy":np.__version__},"code_version":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()}
    (output/"CANDIDATE_MANIFEST.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(content)
        os.replace(tmp, path)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()


def validated_frozen_bytes(source, expected):
    """Verify exact bytes, permitting only deterministic LF-to-CRLF restoration."""
    content = source.read_bytes()
    if hashlib.sha256(content).hexdigest() == expected:
        return content
    if b"\r" not in content and b"\n" in content:
        normal = content.replace(b"\n", b"\r\n")
        if hashlib.sha256(normal).hexdigest() == expected:
            return normal
    raise ValueError("Input does not match the original frozen sample SHA-256; no write performed")


def restore_frozen_sample(source, manifest, root=ROOT):
    """Use only an authorized local source; do not publish or overwrite the manifest."""
    content = validated_frozen_bytes(source, manifest["dataset"]["sha256"])
    path = root / manifest["dataset"]["path"]
    atomic_write(path, content)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--restore", type=Path, help="Restore from an authorized local historical CSV, only if its byte hash matches")
    modes.add_argument("--historical", action="store_true", help="Recover exact original sources from official FRED/ALFRED, using the manifest date")
    modes.add_argument("--candidate", action="store_true", help="Save fresh official retrieval as a separate, non-frozen candidate")
    args = ap.parse_args(argv)
    frozen = json.loads((ROOT/"calibration"/"FROZEN_SAMPLE_MANIFEST.json").read_text(encoding="utf-8"))
    if args.restore is not None:
        path = restore_frozen_sample(args.restore, frozen, ROOT)
        print(json.dumps({"mode":"historical_restore","sha256":sha(path),"path":str(path)},indent=2))
        return
    if args.candidate:
        output = OUT/"candidates"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        manifest = build_candidate(output)
        print(json.dumps({"mode":"fresh_candidate_not_frozen","path":str(output),"sha256":manifest["dataset"]["sha256"]},indent=2))
        return
    with tempfile.TemporaryDirectory(prefix="ewr-frozen-check-") as directory:
        output = Path(directory)
        manifest = build_candidate(output, historical_reader(frozen)) if args.historical else build_candidate(output)
        original_sources = {x["series_id"]:x["sha256"] for x in frozen["sources"]}
        retrieved_sources = {x["series_id"]:x["sha256"] for x in manifest["sources"]}
        mismatches = sorted(sid for sid in original_sources.keys() | retrieved_sources.keys()
                            if original_sources.get(sid) != retrieved_sources.get(sid))
        if manifest["dataset"]["sha256"] != frozen["dataset"]["sha256"] or mismatches:
            raise SystemExit("Latest retrieval differs from the frozen sample; no frozen write performed. "
                             f"Source hash mismatches: {mismatches}. Use --candidate for separate evaluation or --restore with verified historical input.")
        path = restore_frozen_sample(output/manifest["dataset"]["path"], frozen, ROOT)
        print(json.dumps({"mode":"exact_source_reproduction","sha256":sha(path),"path":str(path)},indent=2))


if __name__ == "__main__":
    main()
