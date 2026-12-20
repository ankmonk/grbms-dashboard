/* GRBMS runtime configuration
   ───────────────────────────
   One file decides where the data comes from, for both pages. Nothing else
   needs hand-editing, which is what used to force app.js and wris.js to be
   modified (and left uncommitted) every time you switched between a local
   preview and the live site.

   How the mode is chosen:

     served from localhost / 127.0.0.1  ->  LOCAL_DATA (read straight off disk,
                                            no login, no token)
     served from anywhere else          ->  WORKER_URL (Cloudflare Worker, JWT
                                            on every request, login screen)

   Override on either side with a query string:
     ?data=worker   force the Worker even while previewing locally
     ?data=local    force on-disk data

   Local preview:  bash serve.sh   then open http://localhost:8811
*/
(function () {
  "use strict";

  // Update this one line after a `wrangler deploy` prints a new URL.
  var WORKER_URL = "https://grbms-worker.ankitbara76.workers.dev";

  // Where the built payloads sit relative to the page when previewing locally.
  // serve.sh serves the repository root, so site/data/... resolves correctly.
  var LOCAL_DATA = "site";

  // A host counts as local when the page can only have been reached over a
  // private network, in which case the payloads are read straight off that
  // machine's disk and no login is shown:
  //
  //   loopback          localhost, 127.0.0.1, ::1, file://  (serve.sh on the Mac)
  //   mDNS              anything ending .local              (anbpi.local, the Pi)
  //   RFC1918/link-local 10/8, 172.16/12, 192.168/16, 169.254/16
  //
  // .local is reserved for mDNS and never resolves across the public internet,
  // so it is a safe proxy for "same LAN". Public hostnames -- GitHub Pages --
  // fall through to the Worker and keep the login.
  //
  // NOTE: this only governs where the PAGE fetches data. It is not an access
  // control. Any host serving site/data/ is serving those files to whoever can
  // reach the port, regardless of what this file decides.
  var host = location.hostname;
  var isLocal = host === "localhost" || host === "127.0.0.1" || host === "::1" || host === ""
             || /\.local$/i.test(host)
             || /^10\./.test(host)
             || /^192\.168\./.test(host)
             || /^172\.(1[6-9]|2\d|3[01])\./.test(host)
             || /^169\.254\./.test(host);

  // When the page is served by the bundled GRBMS backend (server/grbms_server.py)
  // it injects window.__GRBMS_BACKEND__ and serves the windowed data under /data
  // on the same origin, with no login. ?data=api forces the same behaviour.
  var backend = !!window.__GRBMS_BACKEND__;

  var forced = new URLSearchParams(location.search).get("data");
  var base = forced === "worker" ? WORKER_URL
           : forced === "local"  ? LOCAL_DATA
           : forced === "api"    ? ""
           : backend             ? ""
           : LOCAL_DATA;   // default: committed same-origin data, no login
  // isLocal is retained for reference but no longer changes the default:
  void isLocal;

  window.GRBMS_CONFIG = {
    DATA_BASE: base,
    WORKER_URL: WORKER_URL,
    // Remote means: send the Authorization header and require a login.
    REMOTE: /^https?:\/\//i.test(base),
  };
})();
