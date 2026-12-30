# Calibration pipeline

Run `python calibration/build_frozen_sample.py --historical` and then `python calibration/estimate_parameters.py`. The hard cutoff is 2019 Q4: the final pre-pandemic quarter, selected before estimation so neither the pandemic nor the 2021–23 evaluation episode can influence fitted coefficients.

The calibration dataset uses latest-revised official history. This is appropriate for estimating stable reduced-form relationships but is distinct from the meeting-date real-time warehouse. Estimated coefficients are equation-specific descriptive relationships; the distributed real-rate regression is not presented as a structural monetary-policy identification.


## Frozen versus fresh data

The historical sample manifest is immutable. The default build retrieves current official FRED series and accepts them as the original frozen sample only after both the original source hashes and the original sample hash match. FRED revisions make that outcome uncertain even when the observation cutoff is unchanged. To recover the original source vintage without a local file, run `python calibration/build_frozen_sample.py --historical`. It uses the original manifest date for official ALFRED retrieval where necessary and allows current official observations only if their exact original source hash matches. All ten source hashes and the final sample hash must match before installation; no source or dataset is replaced with a revised version.

If you already possess the historical CSV through an authorized source, restore it locally using `python calibration/build_frozen_sample.py --restore /path/to/authorized-historical.csv`. An exact SHA-256 match (including a narrowly verified LF-to-CRLF restoration) is required before any write. This restores original bytes; it does not independently reproduce original raw source retrieval.

Use `python calibration/build_frozen_sample.py --candidate` to record a fresh latest-revised evaluation in a separate ignored `calibration/frozen/candidates/` directory with its own candidate manifest. It is not the original sample; do not substitute it in the published estimation workflow without a separately versioned study and provenance review. Do not publish or redistribute the restored dataset or raw input files.
