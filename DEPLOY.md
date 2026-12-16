# Putting the Work Scheduler backend online

Your website (kraftcone.in) is on Hostinger **web hosting**, which can only serve
website files. It can't run Python, so it can't run this Django backend.
The backend needs its own small server, a **VPS**.

When this guide is done:

```
https://kraftcone.in/work-scheduler/   ← the website (stays on your web hosting)
            │  the scheduler asks for its data at…
            ▼
https://api.kraftcone.in/api/...       ← this backend (on the VPS) + PostgreSQL + videos
```

You type the commands below into the VPS's terminal. Copy and paste them one block
at a time. Lines starting with `#` are only explanations.

**What you need:** a Hostinger VPS (the smallest plan is enough to start), and access
to the DNS settings of kraftcone.in in hPanel. It takes about 30–60 minutes.

---

## 1. Buy and start the VPS

1. In hPanel, buy a **VPS** plan.
2. When it asks for an operating system, choose **plain Ubuntu 24.04**
   (not one with a control panel or app pre-installed).
3. Choose a **root password** and write it down.
4. In hPanel → **VPS → Overview**, note the server's **IP address** (e.g. `123.45.67.89`).

## 2. Point api.kraftcone.in to the VPS

In hPanel → **Domains → kraftcone.in → DNS / Nameservers → DNS records**, add:

| Type | Name | Points to | TTL |
|---|---|---|---|
| A | `api` | your VPS IP address | default |

This can take a few minutes up to a few hours to work everywhere.

## 3. Open the VPS terminal

In hPanel → **VPS → Overview**, click **Browser terminal**
(or, from Windows PowerShell: `ssh root@YOUR_VPS_IP`).

## 4. Install the programs

```bash
apt update && apt upgrade -y
apt install -y python3-venv python3-pip postgresql nginx certbot python3-certbot-nginx
```

## 5. Create the database

Make up a strong database password (letters and numbers only, e.g. `Kc7tq2Lm9xV4pR8s`)
and put it in place of `DB_PASSWORD_HERE`:

```bash
sudo -u postgres psql -c "CREATE USER scheduler WITH PASSWORD 'DB_PASSWORD_HERE';"
sudo -u postgres psql -c "CREATE DATABASE work_scheduler OWNER scheduler;"
```

## 6. Copy the backend to the VPS

On the VPS, make the folder:

```bash
mkdir -p /srv/work-scheduler-backend
```

Then on **your computer**, open PowerShell in the `work-scheduler-backend` folder and
run this (it copies everything except your `venv` and test videos). Replace the IP;
it asks for the root password:

```powershell
scp -r manage.py requirements.txt config clients plans scheduling teams editing notifications uploads deploy root@YOUR_VPS_IP:/srv/work-scheduler-backend/
```

Back on the VPS, make a long random secret key and show it:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"
```

Create the settings file:

```bash
cp /srv/work-scheduler-backend/deploy/server.env.example /etc/work-scheduler.env
nano /etc/work-scheduler.env
```

In the editor, replace `paste-a-long-random-text-here` with the secret key and
`paste-the-database-password-here` with the password from step 5.
Save with **Ctrl + O**, **Enter**, then close with **Ctrl + X**. Then:

```bash
chmod 600 /etc/work-scheduler.env
```

## 7. Set up Django

```bash
cd /srv/work-scheduler-backend
python3 -m venv venv
venv/bin/pip install -r requirements.txt

# Load the settings file into this terminal (needed for manage.py commands)
set -a; source /etc/work-scheduler.env; set +a

venv/bin/python manage.py migrate          # creates the tables
venv/bin/python manage.py collectstatic --noinput
venv/bin/python manage.py createsuperuser  # your login for https://api.kraftcone.in/admin
venv/bin/python manage.py test             # optional: all tests should say OK

# Let the server's web user save uploaded videos
mkdir -p media && chown -R www-data:www-data /srv/work-scheduler-backend
```

## 8. Keep Django running

```bash
cp deploy/work-scheduler.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now work-scheduler
systemctl status work-scheduler     # should say "active (running)". Press q to leave.
```

## 9. Connect it to api.kraftcone.in (with https)

```bash
cp deploy/nginx-api.conf /etc/nginx/sites-available/work-scheduler
ln -s /etc/nginx/sites-available/work-scheduler /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

# Free https certificate (asks for your email; step 2 must be working first)
certbot --nginx -d api.kraftcone.in
```

Open **https://api.kraftcone.in/api/clients/** in your browser. You should see `[]`.
That means the backend is online.

## 10. Update the website

On your computer, in the `kraftcone-exact-react` folder:

1. Check that `.env.production` says `VITE_API_URL=https://api.kraftcone.in/api`.
2. Build: `npm run build`
3. Upload the **contents of the `dist/` folder** to your Hostinger web hosting
   (public_html), as you did before.

Open **https://kraftcone.in/work-scheduler/**. The yellow "Can't connect to the server"
bar should be gone, and you can register a client.

---

## Later

**Update the backend after changing its code**: copy the changed files with `scp`
(step 6), then on the VPS:

```bash
cd /srv/work-scheduler-backend
set -a; source /etc/work-scheduler.env; set +a
venv/bin/pip install -r requirements.txt
venv/bin/python manage.py migrate
chown -R www-data:www-data /srv/work-scheduler-backend
systemctl restart work-scheduler
```

**See errors**: `journalctl -u work-scheduler -n 50`

**Back up** (do it regularly): the database and the uploaded videos.

```bash
sudo -u postgres pg_dump work_scheduler > /root/work_scheduler_backup.sql
tar czf /root/videos_backup.tar.gz -C /srv/work-scheduler-backend media
```

**Login**: the scheduler has no login yet. Once it's online, anyone who opens
kraftcone.in/work-scheduler/ can see and change its data. Add a login soon.
