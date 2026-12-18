# Deploying SkinScreen

This guide takes you from an empty Linux server to a working SkinScreen backend at
`https://api.yourdomain.com`, and then to an Android app that talks to it.

You only need this repository, a server, and the accounts listed in [Before you start](#1-before-you-start).
Every command is written out. Copy them one block at a time.

**Contents**

1. [Before you start](#1-before-you-start)
2. [How the pieces fit together](#2-how-the-pieces-fit-together)
3. [Set up Firebase](#3-set-up-firebase)
4. [Get the model files](#4-get-the-model-files)
5. [Prepare the server](#5-prepare-the-server)
6. [Get the code and add the secrets](#6-get-the-code-and-add-the-secrets)
7. [Start it: choose A or B](#7-start-it-choose-a-or-b)
8. [Check that it works](#8-check-that-it-works)
9. [Build the mobile app](#9-build-the-mobile-app)
10. [Day to day: updates, logs, restarts](#10-day-to-day-updates-logs-restarts)
11. [Troubleshooting](#11-troubleshooting)
12. [Security checklist](#12-security-checklist)
13. [Reference](#13-reference)

---

## 1. Before you start

### You need

| What | Why | Notes |
|---|---|---|
| A Linux server (VPS) | Runs the backend and the AI model | Ubuntu 22.04 or 24.04. **At least 2 GB RAM, 4 GB recommended.** TensorFlow alone uses over 1 GB. 2 CPU cores and 20 GB disk are enough. |
| A domain or subdomain | The app needs an HTTPS address | For example `api.yourdomain.com`. No domain? See [Without a domain](#without-a-domain). |
| A Firebase project | User accounts and the database (Firestore) | The free Spark plan is enough. |
| A Gmail account (or other SMTP) | Sends the 6-digit sign-up and password-reset codes | Needs 2-Step Verification on, to create an App Password. |
| The trained model bundle | The AI itself | `skin_disease_model_bundle.zip` from the Kaggle notebook. It is **not** in GitHub because it is large. |
| An Expo account | Building the Android APK | Free at expo.dev. |

### You do NOT need

- A separate database server (MySQL, Postgres...). All data lives in Firebase Firestore.
- Python installed on the server. Everything runs in Docker.

### Words used in this guide

- **Server**: the VPS. Commands marked "on the server" are run there over SSH.
- **Your computer**: your own laptop. Commands marked "on your computer" are run there.
- **Site folder**: where the code lives on the server. This guide uses `/opt/skinscreen`.
  You may use any folder, just change the path in the commands.

---

## 2. How the pieces fit together

```
  Android app (Expo)
        |
        |  HTTPS  (https://api.yourdomain.com)
        v
  +-------------------------- your server ---------------------------+
  |                                                                  |
  |   Web server on ports 80/443  (Caddy, or your existing Nginx)    |
  |   - gets the HTTPS certificate                                   |
  |   - forwards everything to the backend                           |
  |        |                                                         |
  |        v                                                         |
  |   backend    (Docker, FastAPI, port 8000)                        |
  |   - login check, consent, rate limits, history, email codes      |
  |        |                        |                                |
  |        | X-API-Key secret       +------> Firebase Auth+Firestore |
  |        v                                 (Google's cloud)        |
  |   inference  (Docker, TensorFlow, port 7860)                     |
  |   - the AI model. Not reachable from the internet.               |
  +------------------------------------------------------------------+
```

Three containers, all defined in `docker-compose.prod.yml`:

| Container | Port | Open to the internet? | What it does |
|---|---|---|---|
| `caddy` | 80, 443 | Yes | HTTPS and forwarding. **Only used in option A.** |
| `backend` | 8000 | No (only through Caddy or Nginx) | The API the app talks to |
| `inference` | 7860 | No (only the backend can reach it) | Loads the model and analyses photos |

The backend and inference service share a secret (`INFERENCE_API_KEY`) so nothing else can use the model.

---

## 3. Set up Firebase

Do this once, in the browser, at https://console.firebase.google.com.

### 3.1 Create the project

1. **Add project**, give it a name (for example `skinscreen`). Google Analytics is not needed.

### 3.2 Turn on Email/Password sign-in

1. **Build > Authentication > Get started**.
2. **Sign-in method > Email/Password > Enable > Save**.

The app never creates accounts directly. The backend creates them after the user enters the emailed code.

### 3.3 Create the Firestore database

1. **Build > Firestore Database > Create database**.
2. Pick a location close to your users. **You cannot change it later.**
3. Start in **production mode**.
4. Open the **Rules** tab. Replace everything with the contents of [`firebase/firestore.rules`](firebase/firestore.rules), then **Publish**.

   These rules block all direct access from phones. Only the backend reads and writes data, using
   the Admin SDK, which is not affected by the rules.

Cloud Storage is optional and needs the paid Blaze plan. Without it, photos the user agrees to save are
kept in Firestore. If you do turn Storage on, also publish [`firebase/storage.rules`](firebase/storage.rules)
and set `FIREBASE_STORAGE_BUCKET` in step 6.

### 3.4 Download the service account key (for the backend)

1. Gear icon > **Project settings > Service accounts > Generate new private key**.
2. A file like `skinscreen-firebase-adminsdk-xxxxx.json` downloads.

**This file is a full admin password to your Firebase project.** Never commit it, email it, or paste it
in chat. It is already listed in `.gitignore`.

### 3.5 Get the web app config (for the mobile app)

1. **Project settings > General > Your apps > Add app > Web** (the `</>` icon). Any nickname.
2. Copy `apiKey`, `authDomain`, `projectId` and `appId`. You need them in [step 9](#9-build-the-mobile-app).

These four values are public identifiers, not secrets.

---

## 4. Get the model files

The model is produced by the Kaggle notebook. At the end of the notebook, the export cell (BLOCK 20,
[`colab/export_for_app.py`](colab/export_for_app.py)) creates `skin_disease_model_bundle.zip`.
Download that zip to your computer.

It must contain these files (more is fine):

```
cnn_model.keras
classifier_svm.pkl
neutrosophic_transformer.pkl
class_indices.pkl
classes.pkl
gate.pkl
ood_bank.npz        (v7 models)
ood_config.json     (v7 models)
versions.json
model_meta.json
```

> **Version match matters.** `versions.json` lists the TensorFlow, Keras, scikit-learn and numpy versions
> the model was trained with. The first lines of [`inference-service/requirements.txt`](inference-service/requirements.txt)
> must match them, or the model may fail to load or give different results.
> If they differ, update `requirements.txt` before deploying.

**Only want to test the setup without a real model?** You can make an untrained stand-in on the server later
(see [step 6.5](#65-model-files)). Its results are meaningless.

---

## 5. Prepare the server

All of this is **on the server**, logged in as a normal user with `sudo` (not as root if you can avoid it).

### 5.1 Point the domain at the server

At your domain registrar or DNS provider, add an **A record**:

| Type | Name | Value |
|---|---|---|
| A | `api` (or whatever subdomain you want) | your server's public IPv4 address |

Check it from your computer after a few minutes (it should print the server IP):

```bash
dig +short api.yourdomain.com
```

#### Without a domain

You can use the free `sslip.io` service, which turns an IP into a name. If your server IP is
`203.0.113.5`, use `203-0-113-5.sslip.io` everywhere this guide says `api.yourdomain.com`.
This only works with option A (Caddy).

### 5.2 Update the system

```bash
sudo apt update && sudo apt upgrade -y
```

```bash
sudo apt install -y git unzip curl
```

### 5.3 Install Docker

Follow the official guide: https://docs.docker.com/engine/install/ubuntu/
(the section "Install using the apt repository"). It installs Docker and the `docker compose` plugin.

Then let your user run Docker without `sudo`:

```bash
sudo usermod -aG docker $USER
```

**Log out and log back in** so this takes effect. Then check:

```bash
docker run --rm hello-world
```

```bash
docker compose version
```

### 5.4 Add swap (if the server has 4 GB RAM or less)

Swap is disk space used as backup memory. It stops the server from killing the AI service when memory runs short.

See what you have now:

```bash
free -h
```

If the `Swap` line shows `0B`, add 2 GB:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
```

Make it survive reboots:

```bash
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### 5.5 Firewall

Only SSH, HTTP and HTTPS should be open. With `ufw`:

```bash
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw enable
```

```bash
sudo ufw status
```

Do **not** open 8000 or 7860. Many cloud providers (Hetzner, DigitalOcean, AWS...) also have a firewall in
their web dashboard. Make sure 80 and 443 are allowed there too.

---

## 6. Get the code and add the secrets

### 6.1 Clone the repository

```bash
sudo mkdir -p /opt/skinscreen && sudo chown $USER:$USER /opt/skinscreen
```

```bash
git clone https://github.com/hossainsiaam/skinscreen.git /opt/skinscreen
```

```bash
cd /opt/skinscreen
```

If the repository is private, the server needs access. The simplest way is a **deploy key**:
run `ssh-keygen -t ed25519 -f ~/.ssh/skinscreen_deploy -N ""` on the server, add the contents of
`~/.ssh/skinscreen_deploy.pub` in GitHub under **repo Settings > Deploy keys** (read-only), and clone with
`GIT_SSH_COMMAND="ssh -i ~/.ssh/skinscreen_deploy" git clone git@github.com:hossainsiaam/skinscreen.git /opt/skinscreen`.

From here on, every command runs **inside `/opt/skinscreen`**.

You will create four things. None of them go into git (they are all in `.gitignore`).

| File | What it holds |
|---|---|
| `.env` | Domain name and the backend-to-AI secret |
| `backend-api/.env` | Email settings and other backend settings |
| `backend-api/serviceAccountKey.json` | Firebase admin key (from step 3.4) |
| `inference-service/models/*` | The model files (from step 4) |

### 6.2 `.env` (domain and shared secret)

Change `api.yourdomain.com` to your address, then run:

```bash
printf 'DOMAIN=api.yourdomain.com\nINFERENCE_API_KEY=%s\n' "$(openssl rand -hex 32)" > .env && chmod 600 .env
```

This makes a random 64-character secret. You never need to see or type it.

`DOMAIN` is required even in option B, where Caddy is not used. The compose file refuses to start without it.

### 6.3 `backend-api/.env` (backend settings)

```bash
cp backend-api/.env.example backend-api/.env && chmod 600 backend-api/.env
```

```bash
nano backend-api/.env
```

Change these lines (remove the `#` in front if there is one). Leave everything else as it is.

| Setting | Set it to |
|---|---|
| `AUTH_MODE` | `firebase` |
| `STORAGE_MODE` | `firebase` |
| `SMTP_USER` | The Gmail address that sends the codes, e.g. `skinscreen.app@gmail.com` |
| `SMTP_PASSWORD` | A Gmail **App Password**: 16 letters, no spaces. Google Account > Security > 2-Step Verification > App passwords. **Not** the normal Gmail password. |
| `MAIL_FROM` | `SkinScreen <skinscreen.app@gmail.com>` |
| `OTP_SECRET` | Long random text. Make one with `openssl rand -hex 32` |
| `REQUIRE_VERIFIED_EMAIL` | `true` |
| `FIREBASE_STORAGE_BUCKET` | Only if you turned on Cloud Storage: `your-project-id.firebasestorage.app`. Otherwise leave it commented out. |

Save with `Ctrl+O`, `Enter`, then exit with `Ctrl+X`.

You do not need to change `INFERENCE_URL`, `INFERENCE_API_KEY` or `FIREBASE_CREDENTIALS_FILE` in this file.
`docker-compose.prod.yml` sets the correct values for those and overrides whatever is here.

Not using Gmail? Set `SMTP_HOST` and `SMTP_PORT` too. The backend uses SMTP over SSL (port 465 by default).

### 6.4 Firebase key

**On your computer**, upload the file from step 3.4. It must end up named exactly `serviceAccountKey.json`:

```bash
scp ~/Downloads/*firebase-adminsdk*.json YOUR_USER@YOUR_SERVER_IP:/opt/skinscreen/backend-api/serviceAccountKey.json
```

**On the server**, check it is a file (not a folder) and not empty:

```bash
ls -l backend-api/serviceAccountKey.json
```

> If you start the containers before this file exists, Docker creates an empty **folder** with that name
> and the backend fails. Fix: stop the containers, `rm -r backend-api/serviceAccountKey.json`, upload again.

### 6.5 Model files

**On your computer**, upload the zip:

```bash
scp ~/Downloads/skin_disease_model_bundle.zip YOUR_USER@YOUR_SERVER_IP:/tmp/
```

**On the server**, unzip it straight into the models folder:

```bash
unzip -o /tmp/skin_disease_model_bundle.zip -d inference-service/models/ && rm /tmp/skin_disease_model_bundle.zip
```

```bash
ls inference-service/models
```

You should see the files from [step 4](#4-get-the-model-files) next to `README.md`.

No real model yet? This makes an untrained stand-in (testing only, results are random):

```bash
docker run --rm -v "$PWD/inference-service:/w" -w /w python:3.12-slim sh -c "pip install -q -r requirements.txt && python tools/make_standin_model.py --out models"
```

### 6.6 File permissions

The containers run as user ID `1000`. Check your user's ID:

```bash
id -u
```

If it is **not** `1000`, make the key and models readable by the containers:

```bash
chmod 644 backend-api/serviceAccountKey.json && chmod -R a+rX inference-service/models
```

---

## 7. Start it: choose A or B

Check whether something already uses ports 80 and 443:

```bash
sudo ss -ltnp | grep -E ':(80|443) '
```

- **Nothing printed:** the server is empty. Use **option A**. It is the simplest.
- **Nginx, Apache or something else is listed:** the server already hosts other websites. Use **option B**.

### Option A: Fresh server (Caddy handles HTTPS)

Caddy is a web server that gets and renews the HTTPS certificate on its own. Nothing to configure.

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The first build takes **5 to 15 minutes**, mostly downloading TensorFlow. Later builds are much faster.

Caddy asks Let's Encrypt for a certificate the first time someone opens the domain. That only works if:
the DNS record from step 5.1 points to this server, and ports 80 and 443 are open.

Go to [step 8](#8-check-that-it-works).

### Option B: Server already runs Nginx

Here Caddy is **not** started. The backend listens only on the server itself at `127.0.0.1:8000`, and your
existing Nginx forwards the domain to it. Other sites on the server are not affected.

**1. Start only the backend and the AI service:**

```bash
docker compose -f docker-compose.prod.yml -f deploy/backend-port.yml up -d --build backend inference
```

The `backend inference` at the end is important. Without it, Docker also starts Caddy, which then fails
because Nginx already uses ports 80 and 443.

Use this exact command (both `-f` files, and `backend inference`) every time you start or rebuild.

**2. Add an Nginx site for the domain.** Copy the template from the repo:

```bash
sudo cp deploy/nginx-skinscreen.conf /etc/nginx/sites-available/skinscreen
```

Replace `api.yourdomain.com` with your address:

```bash
sudo sed -i 's/api.yourdomain.com/YOUR.REAL.DOMAIN/' /etc/nginx/sites-available/skinscreen
```

Turn it on, test the config, and reload:

```bash
sudo ln -s /etc/nginx/sites-available/skinscreen /etc/nginx/sites-enabled/
```

```bash
sudo nginx -t && sudo systemctl reload nginx
```

**3. Get the HTTPS certificate** with certbot (install it with `sudo apt install -y certbot python3-certbot-nginx` if needed):

```bash
sudo certbot --nginx -d YOUR.REAL.DOMAIN
```

Certbot edits the Nginx file to add HTTPS and renews the certificate automatically.

**What the Nginx file does,** in case you manage Nginx another way (a hosting control panel, an existing config):
the parts that matter are below. Add them to the `server { ... }` block for your domain, replacing any
existing `location / { ... }` block.

```nginx
# Photos can be up to ~8 MB. Nginx's default limit is 1 MB.
client_max_body_size 12m;

location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    # The AI model can take a while on a slow CPU
    proxy_read_timeout 120s;
    proxy_send_timeout 120s;
}
```

**Using Apache instead of Nginx?** Same idea: turn on `mod_proxy` and `mod_proxy_http`, then in the domain's
virtual host add `ProxyPass / http://127.0.0.1:8000/`, `ProxyPassReverse / http://127.0.0.1:8000/`,
`ProxyPreserveHost On` and `LimitRequestBody 12582912`.

---

## 8. Check that it works

### 8.1 Containers are running

Option A:

```bash
docker compose -f docker-compose.prod.yml ps
```

Option B:

```bash
docker compose -f docker-compose.prod.yml -f deploy/backend-port.yml ps
```

Every container should say `Up`. If one says `Restarting`, see [Troubleshooting](#11-troubleshooting).

### 8.2 Health check from the server

Option B only (in option A the backend has no port on the server itself):

```bash
curl -s http://127.0.0.1:8000/health
```

### 8.3 Health check over the internet

From the server or your computer:

```bash
curl -s https://api.yourdomain.com/health
```

You should get:

```json
{"status":"ok","inference":{"status":"ok","model_loaded":true,"error":null}}
```

- `"model_loaded": true` means the AI model is loaded.
- `"model_loaded": false` with an `error` means the model files are missing or the versions do not match. See [Troubleshooting](#11-troubleshooting).

### 8.4 Look at the API

Open `https://api.yourdomain.com/docs` in a browser. You should see the interactive API page.
`/v1/info` should list the disease classes.

### 8.5 Check email sending

In the app (or on the `/docs` page, `POST /v1/auth/code`), request a sign-up code for your own email.
It should arrive within a minute. If not, check the backend logs (step 10.3).

---

## 9. Build the mobile app

On **your computer**, with Node.js 20 or newer.

### 9.1 Point the app at your server

Cloud builds do **not** read `mobile-app/.env`. They read the `env` block of the `preview` profile in
[`mobile-app/eas.json`](mobile-app/eas.json). Edit it:

```json
"env": {
  "EXPO_PUBLIC_API_URL": "https://api.yourdomain.com",
  "EXPO_PUBLIC_AUTH_MODE": "firebase",
  "EXPO_PUBLIC_FIREBASE_API_KEY": "from step 3.5",
  "EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN": "your-project-id.firebaseapp.com",
  "EXPO_PUBLIC_FIREBASE_PROJECT_ID": "your-project-id",
  "EXPO_PUBLIC_FIREBASE_APP_ID": "from step 3.5"
}
```

`EXPO_PUBLIC_API_URL` has no slash at the end. It must start with `https://`: Android blocks plain `http://`
in release builds.

### 9.2 Build the APK

```bash
cd mobile-app
```

```bash
npm install
```

```bash
npm install -g eas-cli
```

```bash
eas login
```

```bash
eas build -p android --profile preview
```

The build runs on Expo's servers and takes about 10 to 20 minutes. When it finishes, it prints a link to
download the `.apk`. Open that link on an Android phone to install it.

For a Google Play upload, use `--profile production`, which makes an `.aab` instead.

### 9.3 Testing with Expo Go instead

Put the same values in `mobile-app/.env` (copy `.env.example` first), then run `npx expo start` and scan the QR code.

---

## 10. Day to day: updates, logs, restarts

All commands run in `/opt/skinscreen`. To keep them short, set this once per login.

Option A:

```bash
export DC="docker compose -f docker-compose.prod.yml"
```

Option B:

```bash
export DC="docker compose -f docker-compose.prod.yml -f deploy/backend-port.yml"
```

### 10.1 Deploy new code

```bash
git pull
```

Option A:

```bash
$DC up -d --build
```

Option B:

```bash
$DC up -d --build backend inference
```

Docker only rebuilds what changed and swaps the containers. The API is down for a few seconds.

Then remove old images so the disk does not fill up:

```bash
docker image prune -f
```

**Want deploys on every push?** Put the three commands above in a script and run it from your CI
(for example a GitHub Action that connects over SSH), or from your hosting panel's deploy hook if it has one.

### 10.2 Swap in a new model

The models folder is mounted into the container, so no rebuild is needed. Copy in the new files
(step 6.5), then:

```bash
$DC restart inference
```

If the new model was trained with different library versions, update `inference-service/requirements.txt`
and rebuild instead (`$DC up -d --build inference`).

### 10.3 Logs

Last 100 lines of both services:

```bash
$DC logs --tail=100 backend inference
```

Follow live (stop with `Ctrl+C`):

```bash
$DC logs -f backend
```

### 10.4 Restart and stop

```bash
$DC restart
```

```bash
$DC down
```

The containers have `restart: unless-stopped`, so they start again by themselves after a server reboot.
After `down`, they stay stopped until the next `up`.

### 10.5 Change a setting

Edit `backend-api/.env` (or `.env`), then recreate the containers so they read it:

Option A:

```bash
$DC up -d
```

Option B:

```bash
$DC up -d backend inference
```

`restart` is **not** enough: it reuses the old environment.

### 10.6 Backups

The server holds no user data. Everything is in Firebase. What you need to keep safe is the four secret
files from step 6 and the model zip. Store copies in a password manager or private storage, not in git.

---

## 11. Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| `curl https://...` shows **502 Bad Gateway** | The web server is up but the backend is not | `$DC ps` and `$DC logs backend`. In option B, also check `curl http://127.0.0.1:8000/health`. |
| **SSL / certificate errors** | Certificate not issued | DNS must point to this server and ports 80/443 must be open (also in the provider's dashboard firewall). Option A: `$DC logs caddy`. Option B: run certbot again. |
| **413 Request Entity Too Large** when scanning | Upload limit in Nginx | Add `client_max_body_size 12m;` to the server block and reload Nginx. |
| **504 Gateway Timeout** when scanning | The AI took too long | Raise `proxy_read_timeout`. A first scan after a restart is slower. Small CPUs are slow in general. |
| `inference` keeps **restarting**, or `"model_loaded": false` | Model files missing, wrong names, or library versions differ | `ls inference-service/models` and `$DC logs inference`. Compare `models/versions.json` with `inference-service/requirements.txt`. |
| `inference` dies with **exit code 137** | Out of memory | Add swap (step 5.4) or use a bigger server. |
| Backend log mentions `serviceAccountKey.json` / **IsADirectoryError** | Key was missing at first start | `$DC down`, `rm -r backend-api/serviceAccountKey.json`, upload the key again (step 6.4), start again. |
| **Permission denied** reading the key or models | Your user ID is not 1000 | Step 6.6. |
| `permission denied ... /var/run/docker.sock` | User not in the `docker` group | `sudo usermod -aG docker $USER`, then log out and in. |
| `Set INFERENCE_API_KEY in .env` / `Set DOMAIN in .env` | Root `.env` missing or in the wrong folder | It must be in the same folder as `docker-compose.prod.yml` (step 6.2). |
| Caddy fails with **address already in use** | Something else uses 80/443 | Use option B. Run `$DC down` first, then start with the option B command. |
| **Sign-up codes never arrive** | Wrong App Password, or the provider blocks outgoing mail | `$DC logs backend`. Check `SMTP_PASSWORD` is an App Password. Some VPS providers block SMTP ports by default and unblock them on request. |
| App says **server not reachable** | Wrong URL in the app, or HTTP instead of HTTPS | Check `EXPO_PUBLIC_API_URL` in `eas.json`, rebuild the APK. Open the URL + `/health` in the phone's browser. |
| App login fails with **401** | Firebase config in the app is from a different project than the server key | The app's `EXPO_PUBLIC_FIREBASE_PROJECT_ID` and the service account key must belong to the same Firebase project. |
| `/health` is fine but **every scan is rejected** | Rate limit, or quality gate too strict | Check the response message. Limits are `RATE_SCANS_PER_MINUTE` and `RATE_SCANS_PER_DAY` in `backend-api/.env`. |

Still stuck? Start a container by hand to see the full error:

```bash
$DC up backend
```

(without `-d`; stop with `Ctrl+C`, then start normally again).

---

## 12. Security checklist

- [ ] `.env`, `backend-api/.env` and `backend-api/serviceAccountKey.json` exist only on the server and are not in git (`git status` should not list them).
- [ ] Ports 8000 and 7860 are **not** reachable from the internet. From your computer, `curl -m 5 http://YOUR_SERVER_IP:8000/health` should fail.
- [ ] `AUTH_MODE` is `firebase`. Never run a public server with `AUTH_MODE=dev`: it lets anyone log in as anyone.
- [ ] Firestore rules from `firebase/firestore.rules` are published (step 3.3).
- [ ] `INFERENCE_API_KEY` and `OTP_SECRET` are long random values, not the examples.
- [ ] The Gmail account uses an App Password, and its normal password is not stored anywhere on the server.
- [ ] SSH uses keys, and password login is turned off (`PasswordAuthentication no` in `/etc/ssh/sshd_config`).
- [ ] Ubuntu security updates are on: `sudo apt install -y unattended-upgrades`.

If a secret leaks: create a new Firebase key (and delete the old one in **Project settings > Service accounts > Manage keys**
in Google Cloud), make a new App Password, generate new `INFERENCE_API_KEY` / `OTP_SECRET`, then recreate the containers (step 10.5).

---

## 13. Reference

### Files used in deployment

| File | Purpose |
|---|---|
| `docker-compose.prod.yml` | Production setup: `caddy`, `backend`, `inference` |
| `deploy/Caddyfile` | Caddy config: HTTPS for `$DOMAIN`, 12 MB upload limit, forward to backend (option A) |
| `deploy/backend-port.yml` | Adds `127.0.0.1:8000` to the backend for an existing web server (option B) |
| `deploy/nginx-skinscreen.conf` | Nginx site template (option B) |
| `.env.example` | Template for the root `.env` |
| `backend-api/.env.example` | Template for `backend-api/.env`, with every setting explained |
| `backend-api/Dockerfile`, `inference-service/Dockerfile` | How each image is built |
| `docker-compose.yml` | Local development only (no Firebase, no HTTPS). Not for servers. |
| `render.yaml` | Alternative: backend on Render's free tier, with the model hosted on Hugging Face Spaces |

### Root `.env`

| Name | Required | Meaning |
|---|---|---|
| `DOMAIN` | Yes | Public address without `https://`, e.g. `api.yourdomain.com` |
| `INFERENCE_API_KEY` | Yes | Shared secret between backend and inference |

### `backend-api/.env`

The full list with explanations is in [`backend-api/.env.example`](backend-api/.env.example). The ones that matter in production:

| Name | Default | Meaning |
|---|---|---|
| `AUTH_MODE` | forced to `firebase` by compose | How logins are checked |
| `STORAGE_MODE` | forced to `firebase` by compose | Where data is kept |
| `FIREBASE_STORAGE_BUCKET` | empty | Only with Cloud Storage (Blaze plan) |
| `SMTP_HOST` / `SMTP_PORT` | `smtp.gmail.com` / `465` | Mail server (SSL) |
| `SMTP_USER` / `SMTP_PASSWORD` | empty | Mail login. Gmail: App Password. |
| `MAIL_FROM` | empty | Sender shown in the email |
| `OTP_SECRET` | empty | Keys the email codes. Set it, or codes break on restart. |
| `REQUIRE_VERIFIED_EMAIL` | `true` | Only verified accounts can use the API |
| `MAX_UPLOAD_MB` | `8` | Largest photo accepted |
| `RATE_SCANS_PER_MINUTE` / `RATE_SCANS_PER_DAY` | `6` / `100` | Per-user scan limits |
| `UNCERTAIN_THRESHOLD` | from `gate.pkl` | Below this confidence a result shows as "not clear" |
| `CORS_ORIGINS` | `*` | Allowed web origins. Fine for a mobile app. |

### Ports

| Port | Where | Who uses it |
|---|---|---|
| 80, 443 | Public | Caddy (option A) or your web server (option B) |
| 8000 | Inside Docker; `127.0.0.1` only in option B | Backend |
| 7860 | Inside Docker only | Inference service |

### API endpoints

Listed in [`backend-api/README.md`](backend-api/README.md). Live docs at `https://api.yourdomain.com/docs`.
