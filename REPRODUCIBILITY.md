# Reproducibility

Use Node 22+ and Python 3.11+. Install from the lockfile, run the Python and Node tests, then make the production build. The same seed and inputs return the same Monte Carlo summaries. Browser records can be cleared with “Run again” and never leave the device.

Research pipeline, from the repository root:

```powershell
python calibration/build_frozen_sample.py --historical
python calibration/estimate_parameters.py
python data/vintages/build_packets.py
python research/run_research_suite.py
python -m pytest -q
node --test tests/war-room.test.mjs
pnpm run build
```

The first command retrieves ten official FRED/ALFRED series and installs the reconstructed sample only if every original source hash and the original sample hash match. It never rewrites the frozen manifest. The research suite reproduces replay metrics, IRFs, robustness results, tournament, frontier, figures and performance measurements.

ALFRED retrieval is optional for the packaged demonstration. Set `FRED_API_KEY` from `.env.example`, call `data.providers.alfred.observations(series, cutoff)`, then attach release dates and pass records through `information_set`. Never commit keys or downloaded restricted datasets.


## Frozen versus fresh data

The historical sample manifest is immutable. The default build retrieves current official FRED series and accepts them as the original frozen sample only after both the original source hashes and the original sample hash match. FRED revisions make that outcome uncertain even when the observation cutoff is unchanged. To recover the original source vintage without a local file, run `python calibration/build_frozen_sample.py --historical`. It uses the original manifest date for official ALFRED retrieval where necessary and allows current official observations only if their exact original source hash matches. All ten source hashes and the final sample hash must match before installation; no source or dataset is replaced with a revised version.

If you already possess the historical CSV through an authorized source, restore it locally using `python calibration/build_frozen_sample.py --restore /path/to/authorized-historical.csv`. An exact SHA-256 match (including a narrowly verified LF-to-CRLF restoration) is required before any write. This restores original bytes; it does not independently reproduce original raw source retrieval.

Use `python calibration/build_frozen_sample.py --candidate` to record a fresh latest-revised evaluation in a separate ignored `calibration/frozen/candidates/` directory with its own candidate manifest. It is not the original sample; do not substitute it in the published estimation workflow without a separately versioned study and provenance review. Do not publish or redistribute the restored dataset or raw input files.
