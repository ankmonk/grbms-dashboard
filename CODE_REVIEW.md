# GRBMS (ganga-dashboard): file-by-file review

> **Status, 27 September 2026.** Everything in section 2, plus items 3.1, 3.3, 3.4 and
> 3.6, the `fillna(0)` in `impute.py`, the missing geojson upload and `setup_github.sh`
> have been fixed in place. A seventh defect found during verification is also fixed:
> `build_site.py` began with `shutil.rmtree(site/data)`, which destroyed the WRIS
> payloads and the basin outline that other scripts own. Originals are in
> `_backup-20260927-130744/`. See `FIXES.md` for what changed and what is still open.

Reviewed 27 September 2026 against the working copy at `~/Desktop/ganga-dashboard`.
Folder total 2.0 GB: `ganga.db` 1.8 GB, `archive/` 154 MB, `site/` 139 MB, code and docs under 200 KB.

---

## 1. What the system actually is

Four ingestion paths feed one SQLite store, which is flattened into static JSON and served
from a private Cloudflare R2 bucket through a Worker that checks a JWT. The UI is plain
HTML, CSS and hand-written SVG with vendored Leaflet, published from the repository root
to GitHub Pages (`ankmonk/grbms-dashboard`, 14 tracked files).

```
CPCB snapshot API ──> scrape_cpcb.py ──> archive/cpcb/*.csv ─┐
CWC flood portal  ──> scrape_cwc.py  ──> archive/cwc/*.csv  ─┤
co2sys master CSV ──────────────────────────────────────────┼─> consolidate.py ─> ganga.db
                                                            │        │
                                                            │        v
                                                            │   impute.py (adds imputed_* tables)
                                                            │        │
                                                            │        v
                                                            └─> build_site.py ─> site/data/*.json
raw WRIS JSON (~7.8 GB) ──> wris_build.py ──────────────────────────> site/data/wris/*.json

site/data ─> upload_all_r2.py ─> R2 bucket "grbms-data" ─> Worker (JWT) ─> browser
```

The design decisions in the pipeline are sound: the CPCB snapshot API is polled as a
one-shot launchd job rather than a daemon, the dedupe ledger is written atomically, the
CWC resume point is read from disk per station instead of being hardcoded, and observed
and imputed data are kept in structurally separate payloads so they cannot be conflated.
The problems below are almost all in the seams between the parts, not in the parts.

---

## 2. Blocking defects

### 2.1 Tooltips never appear on either page
`style.css` sets `#tip { display: none; ... }`. Both `app.js` and `wris.js` only ever set
`tip.style.opacity`, never `tip.style.display`. The element stays `display:none`, so the
crosshair moves and the marker dot follows the cursor but no tooltip is ever painted.

Fix: use `visibility`/`opacity` in the stylesheet, or set `display` alongside opacity in the
two `attachHover` functions.

### 2.2 Every station has a null state and stretch
`site/data/index.json` has `state: null` and `stretch: null` for all 40 stations, so the
State and Stretch dropdowns contain only their "All" option and the station meta card shows
dashes.

The cause is in `build_site.py`. Lines 128 to 129 set `flux_table = "imputed_flux"` when
that table exists, then line 137 reads `state` and `stretch` from it. `imputed_flux` has
only `station_id, ts, param, value, is_imputed`. The raw `flux` table does carry both
columns, fully populated for all 40 stations (4 stretches, 6 states). The file already
solves the identical problem for warning and danger levels by keeping a separate `wse_raw`
read; `meta` needs the same treatment.

### 2.3 The Worker cannot serve imputed sidecars
`deploy/cloudflare-worker/src/index.js` line 172 matches
`/^\/data\/stations\/(\d+)\.json$/`. `11783.imp.json` does not match, so it falls through
to the 404 branch. In production the "Imputed Data" toggle therefore produces nothing,
while `upload_all_r2.py` still pushes all 40 sidecars (83.8 MB, 63 % of the station
payload bytes) into R2 where nothing can read them.

Fix: widen to `/^\/data\/stations\/(\d+)(\.imp)?\.json$/` and build the key from the match.

### 2.4 Tiles, legends and the station meta card are unstyled on the main page
`app.js` emits class names the stylesheet does not define, while `wris.js` emits the ones
it does:

| Rendered by `app.js` | Defined in `style.css` |
| :-- | :-- |
| `.tile > .k`, `.v`, `.s`, `.u` | `.tile-label`, `.tile-val`, `.tile-sub` |
| `.meta-item`, `.meta-label`, `.meta-val` | `.station-meta-row`, `.station-meta-label`, `.station-meta-val` |
| `.legend > .item`, `.swatch` | `.legend-item`, `.legend-color` |
| `#tip .row`, `.l`, `.v`, `.t` | nothing |

`renderStationMetaCard` also writes an `<h3>` where the stylesheet expects
`.station-meta-title`. Pick one naming scheme and apply it to both files.

### 2.5 The Worker rate limiter never limits
```js
const entry = rateBuckets.get(userId) || { count: 0, start: now };
if (now - entry.start > win) { rateBuckets.set(userId, {count: 1, start: now}); return true; }
if (entry.count >= RATE_LIMIT_PER_MINUTE) return false;
entry.count++;            // mutates an object that was never stored
```
On the first request for a user the `get` misses, the fresh object fails the window test
(`0 > 60000`), and `entry.count++` mutates a local object that is never inserted into the
Map. The Map stays empty forever, so every request takes the same path and the 60-per-minute
cap never applies. Add `rateBuckets.set(userId, entry)` before returning true.

### 2.6 Three documents and one error message point the web server at the wrong folder
`site/` contains only `data/`. The UI lives at the repository root. Yet:

- `LAUNCH_GUIDE.md`: `python -m http.server 8811 --directory site`
- `RASPBERRY_PI_DEPLOYMENT.md`: `ExecStart=... --directory site --bind 0.0.0.0`
- `app.js` line 995 and `wris.js` line 515 error text: `cd site && python3 -m http.server 8000`

All four serve a directory listing with no dashboard in it. Only `serve.sh` gets it right
(`--directory "$DIR"`, bound to 127.0.0.1).

---

## 3. Security and deployment

1. **A cleartext password is still written down in the repository.**
   `deploy/set_worker_secret.py` lines 42 to 43 reject the value `[redacted]` by comparing
   against it in source. The guard is well meant but it records the leaked credential in a
   file that sits in a synced folder. Remove the literal; if the check is worth keeping,
   compare against a hash, or drop it and rely on having rotated the secret.
2. **Cloudflare account ID hardcoded as a default** in `upload_all_r2.py`,
   `deploy_worker.py` and `set_worker_secret.py`. Not a secret, but it should come from the
   environment only.
3. **`ALLOWED_ORIGIN = "*"`** is still the "temporarily allow all" value. The Pages origin
   is known now, so pin it. Note `cors(origin)` takes an argument it ignores.
4. **Passwords are plaintext Worker secrets** compared with `!==`. Store a hash (PBKDF2 or
   bcrypt via Web Crypto) and compare in constant time. The 300 ms delay on failure does not
   mitigate a plaintext comparison.
5. **`deploy_worker.py` can silently drop the Worker secrets.** The multipart script upload
   declares only the R2 binding; Cloudflare replaces the binding set on upload, so
   `JWT_SECRET` and `PASSWORD_ankit` are not carried over. It also omits the
   `compatibility_flags = ["nodejs_compat"]` that `wrangler.toml` sets. Two deployment paths
   that disagree is one too many: keep `wrangler deploy` and delete the API variant, or make
   the API variant declare every binding.
6. **The working copy has authentication stripped out, uncommitted.**
   `git diff` shows `app.js` and `wris.js` changed from
   `WORKER_URL = "https://grbms-worker.ankitbara76.workers.dev"` to `"site"`, with the
   `Authorization: Bearer` header, the `sessionStorage` token check and the login form
   submit handler all removed in favour of an unconditional `hideLoginScreen()`. That is a
   reasonable offline preview hack, but it is one `git commit -a` away from publishing a
   dashboard whose login screen is decorative and whose data fetches point at a path that
   does not exist on Pages. Move the base URL to a small config file, or keep the preview on
   a branch.
7. **Google satellite tiles come from `mt1.google.com/vt/lyrs=y`** in both front ends. That
   endpoint is undocumented and outside the Google Maps terms of service. For a dashboard
   carrying an institutional name, Esri World Imagery or Mapbox with a key would be safer.

---

## 4. Data state

**Everything is roughly two months stale.** The last pipeline cycle ran 2026-07-24 00:10,
`site/data/index.json` was generated 2026-07-22 04:39, and `observations` ends
2026-07-22 04:00. Because the CPCB feed is a snapshot API with no backfill, every poll
missed since 23 July is gone permanently.

The last log line explains part of it:
`rebuild: skipped (156686s since last, threshold 999999s)`. `REBUILD_EVERY` was overridden
to about 11.5 days, so `archive/` (23 July) is newer than the built payloads (22 July) even
in the data that was collected.

| Table | Rows | Range |
| :-- | --: | :-- |
| `observations` | 2,155,780 | 2022-07-05 to 2026-07-22 |
| `imputed_observations` | 4,622,490 | same (2,466,710 synthetic) |
| `wse` | 2,706,853 | 2000-01-01 to 2026-07-22 |
| `imputed_wse` | 6,430,970 | same (about 3.7 M synthetic) |
| `flux` | 527,932 | 2025-07-24 to 2026-04-24 |
| `stations` | 38 | n/a |

**53 % of the water-quality grid and 58 % of the WSE grid are synthetic.** Median
per-station `imp_frac` is 0.441, and one station reaches 0.978. The structural separation
in the payloads is the right design, but a dashboard where most points in the dense grid
were invented needs that stated on the page, not only in the toggle label.

Other data findings:

- **`impute.py` writes physically impossible values.** Step 4 ends with
  `fillna(step4_df.median()).fillna(0)`. That final zero fill produced 73 imputed water
  temperatures of exactly 0 °C and 1,999 turbidity zeros. Drop the `fillna(0)` and leave
  those cells null instead, so `pack()` omits them.
- **`k600` never materialises.** It is in `config.FLUX_PARAMS`, described in both
  architecture documents, and has 0 rows in `flux`. Either the column is missing from the
  co2sys master CSV or it is named differently there.
- **Two stations have observations but no coordinates** (11791, 11792), so they are absent
  from the map and from `fitBounds`. `observations` has 40 station ids, `stations` has 38.
- **WRIS has five orphan payloads.** `atmospheric_pressure`, `relative_humidity`,
  `suspended_sediment`, `temperature` and `wind_direction` were written 22 July, but the
  `index.json` written 23 July lists only four variables. The UI builds both the dropdown
  and the pill bar from the index, so those files are invisible dead weight.
  `wris_build.py` rewrites the index without pruning stale payloads.
- **`wris_build.py` has an unguarded epoch.** `BASE_YEAR = 1970` with
  `month_index` returning `(y - 1970) * 12 + month - 1`. Groundwater records already reach
  back to 1973, and 433 stations start before 1980. Any record dated before 1970 yields a
  negative index and `mi_to_ym` then returns nonsense. Clamp or reject such records.
- **Snapshot precedence depends on mtime.** `consolidate.py` orders the 139 overlapping CPCB
  snapshots by `os.path.getmtime` so the latest download wins. On a Google Drive shared
  drive, sync rewrites mtimes, so that ordering is not dependable. If the filenames carry
  any ordering information, prefer that.
- **CWC updates never overwrite.** `drop_duplicates(subset=["time"])` keeps the first
  occurrence, which is the row already on disk, so a value the portal later corrects is
  discarded. Use `keep="last"` after the concat if corrections matter.
- **Timezone handling is loose end to end.** `scrape_cpcb.py` converts to IST and then
  stores naive strings; the front end parses `t0` with `new Date(block.t0 + ":00")`, which
  is the viewer's local time. Anyone outside IST sees every timestamp shifted. Store and
  emit an offset.

---

## 5. File-by-file notes

### Pipeline

| File | Assessment |
| :-- | :-- |
| `config.py` | Clean. Sensible `GANGA_SOURCE` / `source_path.txt` resolution and a clear warning about keeping `OUT` off Drive. `FLUX_PARAMS` lists `k600`, which never arrives. |
| `scrape_cpcb.py` | The strongest file in the project. One-shot by design, idempotent, atomic state writes, bounded ledger, coordinates harvested from the feed to patch the incomplete location CSV. Consider recording the fetch failure count so a silent multi-day outage is visible. |
| `scrape_cwc.py` | Good: per-station resume, honest handling of the portal's plain-text "No Data Found", 1 s politeness delay. Reads and rewrites the whole station CSV every pass, which is up to 6.8 MB per station per run; appending would be cheaper. `drop_duplicates` keep-first issue noted above. |
| `consolidate.py` | Rebuilds the database from scratch every cycle (`os.remove(DB)`), which is why a rebuild is expensive enough to need throttling. Dedupe logic is clear. `load_stations` drops `state` if the CSV has one, which is part of why metadata is thin. Consider an incremental upsert instead of a full rebuild. |
| `impute.py` | The four-step strategy is documented well. Three concerns: the `fillna(0)` tail (above); MICE is fitted on the output of step 2, so the model trains partly on its own interpolations; and all three tables are loaded into memory at once and rewritten in full, which is the step most likely to fail on a Raspberry Pi. Stretch medians default to "Middle Stretch" when a station is not in `flux`. |
| `build_site.py` | Good structure, and the observed/imputed split with the `mode` argument is the right call. Carries the `imputed_flux` metadata bug (2.2). `imp_frac` on the index is a nice touch. |
| `wris_build.py` | Streams the 7.8 GB source one file at a time and aggregates to monthly, which is the correct trade-off. Ray-casting Ganga polygon fallback is pragmatic. Epoch and stale-payload issues noted above. |

### Front end

| File | Assessment |
| :-- | :-- |
| `index.html` | Semantic and compact. `#show-imputed` is `checked` in the markup but `init()` overwrites it from `state.showImputed = false`, so the markup is misleading. The header and `.wrap` carry inline `style="display:none"`, which only works because the login bypass immediately reveals them. |
| `wris.html` | Same structure and the same login block. Consistent with `index.html`. |
| `app.js` | 996 lines, no framework, and the charting is genuinely good: percentile-based robust y-domain with the clipped count reported, min/max-preserving decimation, gap-aware paths, smoothing applied at full resolution before decimation, and a firm no-dual-axis rule. Issues: class-name mismatch (2.4), tooltip (2.1), `pts[i][2]` carried through the smoothers although points are only `[t, v]`, `renderStationList` recomputes the colour ramp on every map render, `state.showImputed` defaults false while the markup says true, and `secureFetch` returns `res.json()` without checking `res.ok`, so a 404 or an HTML error page becomes a parse exception rather than a clear message. |
| `wris.js` | 516 lines, same quality. The min/max band plus mean line suits monthly aggregates. `statOf(s)` is called inside loops over every station for the ramp, the list and the map, recomputing `min`/`max`/`sum` each time; cache it once per render. `onclick="loadVariable(...)"` in the pill bar relies on a global, which is fragile. |
| `style.css` | A real design system: tokenised surfaces, an eight-colour series ramp, a five-step sequential ramp, and a full light theme. Two problems: it defines class names `app.js` does not use, and `@import` of three Google Fonts families at the top of the file blocks rendering and contradicts the "loads with no network dependency" claim in `index.html`. Use `<link rel=preload>` or self-host. |
| `vendor/leaflet/` | Correctly vendored, including marker images. |
| `indian-flag-bg.jpg` | 592 KB, referenced nowhere. Delete. |

### Orchestration and deployment

| File | Assessment |
| :-- | :-- |
| `run_update.sh` | Well reasoned: three cadences, each justified in a comment, non-zero exits leave the previous site data intact, R2 publish skipped cleanly when the token is absent. It writes `logs/.build_last` and `logs/.cwc_last` but never `logs/.publish_last`, which exists on disk as a leftover. |
| `install_scheduler.sh` | Clean install/uninstall, and the note about launchd needing the Mac awake is the right warning to give. |
| `launchd/com.ganga.scrape.plist` | Correct: `StartInterval` 2700, `RunAtLoad` to catch up after sleep, `LowPriorityIO`, template `__DIR__` substitution. |
| `serve.sh` | The only script that serves the right directory. Its header comment is now wrong: it says data is not served locally and you will see the login screen, but the modified `app.js` serves `site/data` relative to the root and skips the login entirely. |
| `deploy/cloudflare-worker/src/index.js` | Hand-rolled HS256 JWT over Web Crypto, sensible route table, public geojson carved out from auth. Issues: the sidecar route (2.3), the rate limiter (2.5), `ALLOWED_ORIGIN` (3.3), plaintext password comparison (3.4). `b64url` uses `btoa` on a JSON string, so a non-ASCII username or payload would throw. |
| `wrangler.toml` | Minimal and correct. |
| `deploy/upload_all_r2.py` | Never uploads `ganga_basin.geojson`, although the Worker serves it from R2 and both front ends fetch it. Uses paths relative to the working directory, so it only works from the project root. Sends `Content-Type: application/json` on every PUT, including the geojson if it were added. No retry, and it re-uploads all 80 files even when one station changed; compare sizes or hashes first. |
| `deploy/upload_data_to_r2.sh` | Uploads only `index.json` and the station files: no WRIS, no geojson. `((count++))` under `set -e` exits when count is 0. Redundant with the Python version; keep one. |
| `deploy/deploy_worker.py` / `deploy_worker.sh` | Two paths that disagree (3.5). `deploy_worker.sh` tells you to update `WORKER_URL` in `site/app.js`, which does not exist. |
| `deploy/set_worker_secret.py` | Good intent, hidden prompt, no printing of secrets, and a clear note about the `PASSWORD_` prefix. Ruined by the hardcoded `[redacted]` (3.1). |
| `deploy/setup_github.sh` | Contradicts `.gitignore` throughout. It stages `site/index.html`, `site/app.js`, `site/style.css`, `site/wris.html`, `deploy/` and `pipeline/`, all of which `.gitignore` excludes and most of which do not exist on disk, with `2>/dev/null || true` swallowing the failure. It then tells you to set Pages to serve `/site`, whereas the live repository serves the root. This script would push an empty commit. Rewrite it or delete it. |
| `.gitignore` | The intent (UI public, data and secrets private) is right and the trailing note explains it. But `*.py` plus `*.sh` plus `pipeline/` plus `deploy/` means the whole pipeline is untracked, so there is no backup of it anywhere. If the Mac fails, the pipeline is gone. Consider a second private repository for it. |

### Documentation

All five documents describe a system that differs from the code. This matters more than
usual here because they read as the record of the work.

- **`README.md`** is accurate and well written. It does not mention the Cloudflare and Pages
  topology or that the dashboard requires a login.
- **`DATA_PIPELINE.md`** names tables that do not exist (`observed_readings`,
  `wris_stations`, `wris_telemetry`; actual: `observations`, `wse`, `flux`, `stations` and
  the three `imputed_*`), payload filenames that do not exist (`stations.json`,
  `ts_<station_id>.json`, `wris_summary.json`; actual: `index.json`,
  `stations/<id>.json`, `wris/<slug>.json`), and attributes EMA, Lowess and
  Savitzky-Golay to `impute.py`. Those are front-end display filters; `impute.py` uses
  linear interpolation, MICE with a Bayesian ridge estimator, and stretch monthly medians.
  It also credits CWC with discharge, which the scraper does not collect, and claims
  timestamps are normalised to ISO-8601 IST `+05:30`, which they are not. Its flow diagram
  puts `wris_build.py` downstream of `ganga.db`, but it reads the raw WRIS JSON directly.
- **`SYSTEM_ARCHITECTURE.md`** claims Chart.js; the charts are hand-written SVG with no
  charting library at all, which is the more impressive fact. It gives `stations` a `state`
  and `river_basin` column (the table has five columns), repeats the wide
  `observed_readings` schema, and presents an embedded Python or Nginx server on port 8811
  as the delivery path with no mention of the Worker and R2 that the committed code targets.
  The carbon equations section is the most useful part of the document set; it should say
  which script computes them, since nothing in this folder does (they arrive precomputed in
  the co2sys master CSV).
- **`LAUNCH_GUIDE.md`** is written for a Windows PC and `g:\Shared drives\carbon\ganga-dashboard`.
  This is a Mac and the folder is on the Desktop. The Google Drive warning inside it is
  accurate and worth keeping.
- **`RASPBERRY_PI_DEPLOYMENT.md`** is the most operationally detailed document, but the
  `scp` source path no longer exists, the systemd web server serves the wrong directory
  (2.6), and it does not acknowledge that `consolidate.py` plus `impute.py` over 2.2 M
  observed and 6.4 M imputed rows with pandas and `IterativeImputer` is likely to exhaust a
  Pi 5's memory. If the Pi is the target, the Pi should scrape and serve while the heavy
  rebuild stays on the Mac, or `impute.py` should be rewritten to work station by station
  with `chunksize`.

There is no `requirements.txt`. The documents list `pandas numpy scikit-learn requests
urllib3 scipy`, and nothing imports scipy.

Housekeeping: four `.DS_Store` files, one of them inside `site/`.

---

## 6. Suggested order of work

1. Restore the three front-end fixes with visible effect: tooltip `display`, the
   `state`/`stretch` read from `flux` rather than `imputed_flux`, and the class names
   `app.js` shares with `style.css`.
2. Fix the Worker sidecar route and the rate limiter, pin `ALLOWED_ORIGIN`, and remove the
   hardcoded password from `set_worker_secret.py`.
3. Decide whether the login-stripped `app.js` and `wris.js` belong in the working tree, and
   move the base URL into a config file so preview and production stop fighting.
4. Restart collection. Every day the scheduler is off is CPCB data that cannot be recovered.
   Reset `REBUILD_EVERY` to its intended value.
5. Remove the `fillna(0)` tail from `impute.py` and rebuild, so no zero water temperature is
   ever served.
6. Correct `DATA_PIPELINE.md` and `SYSTEM_ARCHITECTURE.md` against the code, and either
   update or delete `LAUNCH_GUIDE.md`.
7. Add `requirements.txt`, prune the orphan WRIS payloads, delete `indian-flag-bg.jpg`, and
   back up `pipeline/` somewhere that is not this laptop.
