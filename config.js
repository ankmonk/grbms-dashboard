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

  var host = location.hostname;
  var isLocal = host === "localhost" || host === "127.0.0.1" || host === "::1" || host === "";

  var forced = new URLSearchParams(location.search).get("data");
  var base = forced === "worker" ? WORKER_URL
           : forced === "local"  ? LOCAL_DATA
           : (isLocal ? LOCAL_DATA : WORKER_URL);

  window.GRBMS_CONFIG = {
    DATA_BASE: base,
    WORKER_URL: WORKER_URL,
    // Remote means: send the Authorization header and require a login.
    REMOTE: /^https?:\/\//i.test(base),
  };
})();
