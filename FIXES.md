# Fixes applied 27 September 2026

Originals of every edited file are in `_backup-20260927-130744/`, including a copy of
`site/data/wris/` and `site/data/ganga_basin.geojson`.

## Front end

| Fix | File | What was wrong |
| :-- | :-- | :-- |
| Tooltips now render | `style.css` | `#tip` was `display: none` and the JS only toggled `opacity`, so no tooltip was ever painted on either page. It is now `opacity: 0` with a transition. As a side effect `tip.offsetWidth` now reports a real width, so the tooltip also positions correctly. |
| Tiles, legends and the meta card are styled | `app.js` | The JS emitted `.k`/`.v`/`.s`/`.u`, `.meta-item`, `.item`/`.swatch`; the stylesheet defines `.tile-label`/`.tile-val`/`.tile-sub`, `.station-meta-row`, `.legend-item`/`.legend-color`. `app.js` now uses the stylesheet's names, matching what `wris.js` already did. |
| Tooltip internals styled | `style.css` | `#tip .t`, `.row`, `.l`, `.v`, `.sw` and `.tile-unit` were emitted by both pages but never defined. Added. |
| One place for the data source | `config.js` (new), `index.html`, `wris.html` | The Worker URL was hardcoded in two files, so switching between a local preview and the live site meant hand-editing both, which is why the working copy sat with authentication stripped out and uncommitted. `config.js` now detects localhost and reads payloads off disk, and uses the Worker everywhere else. Override with `?data=worker` or `?data=local`. |
| Authentication restored | `app.js`, `wris.js` | The token check, the `Authorization` header and the login form's submit handler had been removed locally. They are back, and engage only when the data source is remote. |
| Failed fetches give a readable error | `app.js`, `wris.js` | `secureFetch` returned `res.json()` without checking the status, so a 404 or an HTML error page surfaced as a JSON parse error. It now throws with the status and the path. |
| Correct local-server instructions | `app.js`, `wris.js`, `serve.sh` | The failure message said `cd site && python3 -m http.server`. `site/` holds only data; the UI is at the project root. |

## Pipeline

| Fix | File | What was wrong |
| :-- | :-- | :-- |
| State and stretch populate again | `pipeline/build_site.py` | `meta` was read from `imputed_flux`, which has no `state` or `stretch` column, so all 40 stations were written with nulls and both dropdowns were empty. It now reads them from the raw `flux` table, the same way `wse_raw` supplies the warning and danger levels. A warning is logged if the metadata ever comes back empty. |
| **`site/data` is no longer wiped** | `pipeline/build_site.py` | `main()` opened with `shutil.rmtree(SITE_DATA)`. `site/data` is shared: `wris_build.py` writes `site/data/wris/` and the basin outline lives there too. Every run destroyed 11 MB that cannot be regenerated without the 7.8 GB WRIS source. It now clears only `stations/` and `index.json`. |
| No more impossible imputed values | `pipeline/impute.py` | Step 4 ended `.fillna(median).fillna(0)`. The zero fill had written 73 water temperatures of exactly 0 °C and 1,999 turbidity zeros for parameters with no observations at all. Those cells are now left null and dropped at build time. |

## Worker and deployment

| Fix | File | What was wrong |
| :-- | :-- | :-- |
| Imputed sidecars are reachable | `deploy/cloudflare-worker/src/index.js` | The station route was `/^\/data\/stations\/(\d+)\.json$/`, which never matched `{id}.imp.json`. The "Imputed Data" toggle therefore did nothing in production while 83.8 MB of sidecars sat unreadable in R2. The `.imp` group is now optional. Path traversal is still rejected. |
| Rate limiting actually applies | same | The bucket object was incremented but never inserted into the Map, so the Map stayed empty and the 60-per-minute cap never fired. |
| Origin allowlist instead of `*` | same | `ALLOWED_ORIGIN` was still the "temporarily allow all" value. Now an allowlist (`https://ankmonk.github.io` plus localhost), echoing the caller's origin only on a match, with `Vary: Origin`. Extra origins can be added at runtime through an `EXTRA_ORIGINS` secret. |
| Constant-time password compare | same | `expectedPw !== password` bails at the first differing byte. Replaced with a length-and-bytes compare that always runs to completion. |
| Basin outline gets uploaded | `deploy/upload_all_r2.py` | The Worker serves `ganga_basin.geojson` from R2, but nothing ever put it there. |
| Leaked password removed from source | `deploy/set_worker_secret.py` | The script rejected the old password by comparing against it in cleartext, recording the credential in a file on a synced disk. Replaced with a minimum-length check. |
| `setup_github.sh` no longer breaks Pages | `deploy/setup_github.sh` | It staged `site/*.html` and `site/app.js` (all gitignored, none present) with the failure swallowed by `|| true`, then told you to point Pages at `/site`, which contains no UI. It now stages the root UI and says `/ (root)`. |
| Dependencies pinned | `requirements.txt` (new) | There was no dependency list. `scipy`, which the docs asked you to install, is not imported anywhere. |
| Serve paths corrected | `LAUNCH_GUIDE.md`, `RASPBERRY_PI_DEPLOYMENT.md` | Both told you to serve `--directory site`. The systemd unit in the Pi guide would have served a directory listing with no dashboard. The stale `scp` source path was corrected too. |

## Verification done

- `node --check` on `app.js`, `wris.js`, `config.js` and the Worker; `ast.parse` on every edited Python file; `bash -n` on every edited shell script. All pass.
- Every class name the two JS files emit is now defined in `style.css`, checked programmatically.
- `config.js` mode selection tested against five host and query combinations.
- The route regex accepts `11783.json` and `11783.imp.json` and rejects `evil.json` and `../secret.json`.
- The rate limiter allows exactly N requests then refuses.
- The metadata fix returns 40 stations across 6 states and 4 stretches, where the old code returned nothing.
- `site/data/index.json` and the 40 station payloads have been patched in place with the correct state and stretch, so the dropdowns work without waiting for a full rebuild.

## Still open

1. **Run the full rebuild on the Mac.** `python3 pipeline/build_site.py` regenerates the
   payloads properly, including dropping the zero-filled values. Attempting it in a 3.9 GB
   environment got the process OOM-killed, which is the clearest evidence yet for the point
   below.
2. **`impute.py` and `build_site.py` will not fit on a Raspberry Pi 5.** Both load whole
   tables into pandas: 4.6 M imputed observations and 6.4 M imputed WSE rows. The rebuild
   was killed at under 4 GB. Before moving to a Pi, either process station by station with a
   `WHERE station_id = ?` query per station, or keep the rebuild on the Mac and let the Pi
   only scrape and serve.
3. **Restart collection.** Nothing has been collected since 24 July, and CPCB snapshots
   cannot be backfilled. Check that `REBUILD_EVERY` is not still overridden to 999999.
4. **There is no heartbeat.** A two-month outage went unnoticed. A single file holding the
   last successful cycle, surfaced in the dashboard header, would have shown it on day one.
5. **Rotate the Worker password** if that has not already been done, using
   `python3 deploy/set_worker_secret.py PASSWORD_ankit`.
6. **Prune the five orphan WRIS payloads** and delete `indian-flag-bg.jpg` (592 KB, unused).
7. **Correct `DATA_PIPELINE.md` and `SYSTEM_ARCHITECTURE.md`.** They still describe tables,
   filenames, libraries and algorithms the code does not use. Section 5 of `CODE_REVIEW.md`
   lists each discrepancy.
8. **Back up `pipeline/`.** `.gitignore` excludes `*.py`, `*.sh`, `pipeline/` and `deploy/`,
   so the entire pipeline exists only on this laptop.
