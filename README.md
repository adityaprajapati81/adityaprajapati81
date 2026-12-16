# Work Scheduler – Django backend

This folder is the **backend** of the Work Scheduler page (`/work-scheduler`) of the
Kraftcone website. It saves everything in a **PostgreSQL** database and stores the
uploaded videos. It uses **only Django** (plus `psycopg`, the small library Python
needs to talk to PostgreSQL).

It is a **separate program**: the website (the rest of `kraftcone-exact-react`) doesn't
run it and doesn't include it in its build. The website only sends the scheduler's
`/api/...` requests to it.

```
kraftcone-exact-react/
├── src/work-scheduler/      the scheduler PAGES (part of the website)
└── work-scheduler-backend/  THIS FOLDER: the Django backend (runs separately)
```

There is **no login yet**: anyone who can open the scheduler can use it.
Add a login before putting it on the internet (see "Later" at the bottom).

> **In use now for the CLIENT'S SHOOT DATA.** When a client clicks "Shoot Completed" on
> My Projects (with a file or a link), it is saved HERE, in the `shootdata` app
> (`/api/shoot-data/`), and stays here until the admin sends it to an editor.
> The logins and Create Account stay in the PHP part (`public/api/`, MySQL): Django asks
> PHP who is logged in (`config/php_auth.py`, setting `PHP_API_URL`).
> `npm run local` starts Django on port 8001 (after `migrate`) if `venv` exists, and the
> website reaches it at `/django-api/...`. On the live site, set `VITE_DJANGO_API_URL`
> (e.g. `https://api.kraftcone.in/api`) in `.env.production` and `PHP_API_URL` on the server.
>
> **The rest is not in use right now.** The website's Work Scheduler currently saves its data in
> the browser, so it works without this backend. This backend is kept for later, for
> when the data must be shared between devices (it needs a server that runs Python).
>
> **To switch the website to this backend later:**
> 1. Copy the files in `frontend-services/` into `src/work-scheduler/services/`
>    (replace the files with the same name).
> 2. Run this backend (see below). On your computer, add this to `vite.config.js`,
>    inside `server: { ... }`: `proxy: { "/api": "http://127.0.0.1:8001" },`
> 3. For the live site, follow DEPLOY.md and create a file `.env.production` in the
>    website folder with: `VITE_API_URL=https://api.kraftcone.in/api`

---

## 1. Install the tools (first time only)

| Tool | Version | Download |
|---|---|---|
| Python | 3.12 or newer | https://www.python.org/downloads/ |
| Node.js | 18 or newer | https://nodejs.org |
| PostgreSQL | 16 or newer | https://www.postgresql.org/download/ |

While installing PostgreSQL, you choose a password for the `postgres` user. Remember it.

## 2. Create the database (first time only)

Open **SQL Shell (psql)** (Windows: Start menu) or a terminal (`psql -U postgres`),
log in as `postgres`, and run:

```sql
CREATE USER scheduler WITH PASSWORD 'scheduler' CREATEDB;
CREATE DATABASE work_scheduler OWNER scheduler;
```

`CREATEDB` lets Django make a temporary database when you run the tests.
If you choose another name or password, change them in `work-scheduler-backend/config/settings.py`
(the `DATABASES` part).

## 3. Set up the backend (first time only)

In VS Code, open the `kraftcone-exact-react` folder, open a terminal (Ctrl + `) and run:

```bash
cd work-scheduler-backend
python -m venv venv                  # makes a private folder for the Python libraries

venv\Scripts\activate                # Windows
source venv/bin/activate             # macOS / Linux

pip install -r requirements.txt      # installs Django and psycopg
python manage.py migrate             # creates the tables in PostgreSQL
python manage.py createsuperuser     # optional: a user for the Django admin page
```

## 4. Run the app (every time)

You need **two terminals**, both opened in the `kraftcone-exact-react` folder.

**Terminal 1 – this backend**
```bash
cd work-scheduler-backend
venv\Scripts\activate          # or: source venv/bin/activate
python manage.py runserver     # runs on http://127.0.0.1:8001
```

**Terminal 2 – the website** (click **+** in the terminal panel for a second terminal)
```bash
npm install                    # first time only
npm run dev                    # runs on http://localhost:5173
```

Open **http://localhost:5173**, scroll to the footer and click **Work Scheduler**
(or open http://localhost:5173/work-scheduler). The website sends every `/api/...`
request to Django for you (see `vite.config.js`).

To look at the data directly, open **http://127.0.0.1:8001/admin** and log in
with the user from `createsuperuser`.

## 5. Run the tests

```bash
cd work-scheduler-backend
python manage.py test
```

They go through every step, from registering a client to the approved video, and check
the rules (no double booking, unique names and so on). They use a separate test
database, so your data is not touched.

---

## How the backend is organised

One Django **app** (folder) for each part of the work flow:

| Folder | Step | Tables | Website file that uses it (in `src/work-scheduler/services/`) |
|---|---|---|---|
| `clients/` | 1 | Client | `clientService.js` |
| `plans/` | 2–3 | Plan, PlanReviewEvent | `planService.js` |
| `scheduling/` | 4 | Booking | `scheduleService.js` |
| `teams/` | 5 | ShootTeam, TeamMember | `teamService.js` |
| `editing/` | 7–9 | Editor, EditJob, VideoReview | `editorService.js` |
| `notifications/` | all | Notification | `notificationService.js` |
| `uploads/` | 5, 8 | UploadedFile | `fileStorageService.js` |
| `config/` | – | settings, the list of URLs, helpers, tests | – |

Inside each app:

- `models.py`: the database tables (one class = one table)
- `views.py`: what happens when the website calls an address. The list of
  addresses is at the top of each file.
- `urls.py`: connects the addresses to the views
- `admin.py`: shows the tables on the Django admin page
- `migrations/`: made by Django from `models.py`. Don't edit these by hand.

### How the tables are connected

```
Client ─┬─ Plan ─┬─ PlanReviewEvent (history)
        │        ├─ Booking
        │        └─ ShootTeam ─┬─ TeamMember
        │                      ├─ raw file ──→ UploadedFile
        │                      └─ EditJob ──┬─ VideoReview (history)
        │                                   ├─ edited file → UploadedFile
        │                                   └─ Editor
```

Deleting a client deletes everything under it, including the video files on disk.

### Rules the database checks itself

- Two clients can't have the same business name ("ABC Cafe" = "abc cafe").
- The same date + time slot can be booked only once, even if two clients click at the same moment.
- Two editors can't have the same phone number.
- An editor who has jobs can't be deleted.

The server also checks that the steps happen in order. For example, a client can't
answer a plan twice, and raw data can't be sent before "Shooting Completed".

### Where are the videos?

In `work-scheduler-backend/media/uploads/<year>/<month>/`. The database only keeps each file's name,
size and location. Back up this folder together with the database.

---

## Common changes

**Add a field to a table** (e.g. a client's `website`)
1. Add it to the class in `models.py`, e.g. `website = models.CharField(max_length=200, blank=True)`
2. Add it to `to_dict()` in the same class (this is what the website receives)
3. For clients, also add it to `CLIENT_FIELDS` at the bottom of `clients/models.py`
4. Run `python manage.py makemigrations` and then `python manage.py migrate`

**Add a new API address**
1. Write a function in the app's `views.py` (copy an existing one)
2. Add a `path(...)` for it in the app's `urls.py`
3. Call it from the matching file in `src/work-scheduler/services/` (in the website)

---

## Putting it online

See **DEPLOY.md** in this folder: a step-by-step guide to run this backend on a
Hostinger VPS at https://api.kraftcone.in, with the website staying on your web hosting.

`gunicorn` in `requirements.txt` is only used on that server (it runs Django there);
you don't need it on your computer.

The scheduler has **no login yet**: once it's online, anyone who opens
kraftcone.in/work-scheduler/ can see and change its data. Add a login soon.
