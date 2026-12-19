# 🍓 Raspberry Pi 5 — Production Deployment & Automation Guide

This guide provides step-by-step instructions to deploy, run, and automate the **Ganga River Basin Monitoring System (GRBMS)** as a 24/7 autonomous telemetry server on your **Raspberry Pi 5**.

---

## ⚠️ 0. Read before you deploy

**Addressing.** The Pi advertises itself over mDNS as `anbpi.local` (user `rpi`).
Use the name, not an IP: macOS Internet Sharing hands out the lease and it has already
moved once, `192.168.3.2` to `192.168.2.3`. Confirm with `ping anbpi.local`.

Both the hostname and the user change when you reflash the card — it was `raspi`/`rpi5`
before 27 Sep 2026. After any reflash, re-read them off the Pi rather than trusting
this file:

    dig @<pi-ip> -p 5353 -t PTR <reversed-ip>.in-addr.arpa

**A reflash also regenerates the SSH host keys**, so your next connection aborts with
REMOTE HOST IDENTIFICATION HAS CHANGED. That is expected, not an attack. Clear the old
entries and reinstall your key:

    ssh-keygen -R anbpi.local && ssh-keygen -R <old-ip>
    ssh-copy-id rpi@anbpi.local

Use key auth from then on; the image ships with a trivial default password.

**The `scp -r` in step 2 overwrites the whole directory on the Pi.** On
27 Sep 2026 the Pi held the only copy of the India flag theming — roughly 180 lines
of CSS plus the markup in `index.html` and `wris.html` — in no backup and in no commit.
It was recovered into git hours before the card was reformatted, which would otherwise
have destroyed it outright. Treat the Pi as a deployment target that holds nothing
unique, and check before copying over it.

    rsync -n -av --delete ~/Desktop/ganga-dashboard/ rpi@anbpi.local:~/ganga-dashboard/

Run that dry run first and read what it would delete.

**What the Pi should and should not do.** The Pi scrapes and serves. It must not run
the rebuild: `impute.py` and `build_site.py` load whole tables into pandas (4.6 M
imputed observations, 6.4 M imputed WSE rows) and were OOM-killed in under 4 GB on
the Mac. Keep `consolidate.py`, `impute.py` and `build_site.py` on the Mac and copy
the built payloads across, or rewrite them to work station by station. See
`FIXES.md`, "Still open".

---

## 📋 1. Prerequisites on Raspberry Pi 5

Ensure your Raspberry Pi 5 is running **Raspberry Pi OS (64-bit)** and has an active network connection.

Open your Mac Terminal and log in:
```bash
ssh rpi@anbpi.local
```

---

## 📥 2. Step 1: Transfer Project Files to Pi 5

From your **Mac Terminal**, run the following `scp` command to copy the repository directly to your Raspberry Pi 5 home directory:

```bash
scp -r ~/Desktop/ganga-dashboard rpi@anbpi.local:~/ganga-dashboard
```

---

## ⚙️ 3. Step 2: Environment Setup on Pi 5

SSH into your Pi 5 (`ssh rpi@anbpi.local`) and run:

```bash
# 1. Navigate to directory
cd ~/ganga-dashboard

# 2. Update system & install python3-venv
sudo apt update && sudo apt install -y python3-pip python3-venv

# 3. Create virtual environment
python3 -m venv venv

# 4. Activate virtual environment
source venv/bin/activate

# 5. Install required libraries
pip install pandas numpy scikit-learn requests urllib3 scipy
```

---

## 🌐 4. Step 3: Automate Web Server via `systemd` (`ganga-web.service`)

Create a background system service so the dashboard web server automatically starts on boot and restarts if interrupted.

On your Raspberry Pi 5, create the service file:

```bash
sudo nano /etc/systemd/system/ganga-web.service
```

Paste the following configuration:

```ini
[Unit]
Description=Ganga Dashboard Web Server (Port 8811)
After=network.target

[Service]
Type=simple
User=rpi
WorkingDirectory=/home/rpi/ganga-dashboard
ExecStart=/usr/bin/python3 -m http.server 8811 --bind 0.0.0.0
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Save and exit (`Ctrl+O`, `Enter`, `Ctrl+X`).

Enable and start the web service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable ganga-web.service
sudo systemctl start ganga-web.service
```

Check status:
```bash
sudo systemctl status ganga-web.service
```

👉 You can now open **`http://anbpi.local:8811`** in any browser on your network!

---

## ⏰ 5. Step 4: Automate 45-Minute Scraper Pipeline (`systemd` Timer)

To ensure **CPCB snapshot data is never lost**, we configure a `systemd` service and timer to execute `run_update.sh` every 45 minutes automatically.

### A. Create the Service File

```bash
sudo nano /etc/systemd/system/ganga-scraper.service
```

Paste:

```ini
[Unit]
Description=Ganga Dashboard Telemetry Scraper & Pipeline Update
After=network.target

[Service]
Type=oneshot
User=rpi
WorkingDirectory=/home/rpi/ganga-dashboard
ExecStart=/bin/bash /home/rpi/ganga-dashboard/run_update.sh
```

### B. Create the Timer File

```bash
sudo nano /etc/systemd/system/ganga-scraper.timer
```

Paste:

```ini
[Unit]
Description=Run Ganga Scraper every 45 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=45min
Persistent=true

[Install]
WantedBy=timers.target
```

### C. Enable & Start the Timer

```bash
sudo systemctl daemon-reload
sudo systemctl enable ganga-scraper.timer
sudo systemctl start ganga-scraper.timer
```

Check active timers:
```bash
systemctl list-timers | grep ganga
```

---

## 📊 6. Monitoring & Maintenance Commands

* **View live web server logs**:
  ```bash
  sudo journalctl -u ganga-web.service -f
  ```
* **View live scraper execution logs**:
  ```bash
  tail -f ~/ganga-dashboard/logs/run.log
  ```
* **Manually trigger an update cycle**:
  ```bash
  sudo systemctl start ganga-scraper.service
  ```

---

## 🌍 7. Optional: Public Remote Access via Cloudflare Tunnel

> ### 🛑 Do not run this step as written
>
> Since 27 Sep 2026 the Pi holds its own copy of `site/data/` (139 MB) and serves
> it unauthenticated on `0.0.0.0:8811`, so that the dashboard needs no login on
> the LAN. That is safe on the Internet Sharing subnet, where only this Mac and
> the Pi can reach the port.
>
> A tunnel removes exactly that protection. `cloudflared tunnel --url
> http://localhost:8811` publishes the whole directory, and anyone with the URL
> can fetch `/site/data/stations/<id>.json` directly. **The login screen is not a
> defence here** — it is a client-side branch in `config.js`, not access control,
> and it does not gate the static files at all. The trycloudflare URL is
> unguessable but not secret: it travels in referrers, logs and link previews.
>
> If you need remote access, pick one:
>
> - **Use the Pages site instead** (`ankmonk/grbms-dashboard`). It is already
>   public, already fronted by the Worker, and already asks for a login. Nothing
>   to set up.
> - **Delete `site/data/` from the Pi first**, so the tunnel exposes only the UI
>   and the browser falls back to the Worker for data:
>   `rm -rf ~/ganga-dashboard/site && systemctl --user restart grbms-web`
>   (`config.js` sends a `*.trycloudflare.com` host to the Worker automatically,
>   since it is not a private-network host.)
> - **Put auth in front of the tunnel** — a named tunnel with Cloudflare Access,
>   not the instant `--url` form.
>
> The steps below are kept for reference only.

To access your dashboard from outside your lab (or share it with academic collaborators) without opening router ports:

1. Install `cloudflared` on Pi 5:
   ```bash
   curl -L --output cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64.deb
   sudo dpkg -i cloudflared.deb
   ```
2. Run a free instant tunnel:
   ```bash
   cloudflared tunnel --url http://localhost:8811
   ```
   Cloudflare will print a secure public URL (e.g. `https://random-name.trycloudflare.com`) pointing directly to your Raspberry Pi 5 dashboard!
