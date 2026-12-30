# Clean-clone reproduction

## Requirements

- Python 3.12 with NumPy, pandas, matplotlib, pytest, nbformat, and Jupyter
- Node.js 22.13 or newer
- pnpm
- Internet access to official FRED/ALFRED endpoints

No private path or API key is required for the normal R11 chain.

## Exact command chain

```powershell
pnpm install --frozen-lockfile
python scripts/fetch_official_data.py
python scripts/build_vintages.py
python calibration/build_frozen_sample.py --historical
python calibration/estimate_parameters.py
python r10/run_r10_evaluation.py
python r11/run_uncertainty_repair.py
python scripts/build_parity_fixtures.py
python r12/run_r12_uncertainty.py
python -m pytest -q
pnpm test
pnpm build
pnpm start
```

Open the local URL printed by `pnpm start`, enter the Fed 2022 scenario, lock one decision, reveal history, and advance once. Confirm that the briefing shows Headline PCE as the engine state and Headline CPI as supplementary information.

Also confirm that the shaded chart is labelled `SIMULATION DISPERSION`, carries the not-calibrated disclaimer, and that the results page distinguishes observed FOMC history from the model-generated policy path.

## Expected generated paths

- `data/generated/`: raw current and ALFRED vintage downloads; ignored
- `calibration/frozen/`: reconstructed raw and quarterly calibration data; ignored
- `data/scenarios/fed_2022_pce_initialization.json`: small derived release fixture
- `r10/results/` and `r11/results/`: validation evidence

Network or upstream-schema failures must stop the build. The scripts do not substitute cached or synthetic historical values.


## Frozen versus fresh data

The historical sample manifest is immutable. The default build retrieves current official FRED series and accepts them as the original frozen sample only after both the original source hashes and the original sample hash match. FRED revisions make that outcome uncertain even when the observation cutoff is unchanged. To recover the original source vintage without a local file, run `python calibration/build_frozen_sample.py --historical`. It uses the original manifest date for official ALFRED retrieval where necessary and allows current official observations only if their exact original source hash matches. All ten source hashes and the final sample hash must match before installation; no source or dataset is replaced with a revised version.

If you already possess the historical CSV through an authorized source, restore it locally using `python calibration/build_frozen_sample.py --restore /path/to/authorized-historical.csv`. An exact SHA-256 match (including a narrowly verified LF-to-CRLF restoration) is required before any write. This restores original bytes; it does not independently reproduce original raw source retrieval.

Use `python calibration/build_frozen_sample.py --candidate` to record a fresh latest-revised evaluation in a separate ignored `calibration/frozen/candidates/` directory with its own candidate manifest. It is not the original sample; do not substitute it in the published estimation workflow without a separately versioned study and provenance review. Do not publish or redistribute the restored dataset or raw input files.
