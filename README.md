# PM Internship Scheme Flask App

This project is a Flask web application for internship matching and allocation. It is already structured for AWS Elastic Beanstalk:

- `app.py` exposes the Flask app as `application`
- `Procfile` starts Gunicorn with `app:application`
- `requirements.txt` contains the Python dependencies

## Deployment Notes

This app uses a local SQLite file:

- `app.py` connects to `database.db`
- `database.db` must exist in the project root when you deploy
- Elastic Beanstalk instance storage is not persistent across rebuilds or instance replacement

For a demo, SQLite is acceptable. For production, move the database to Amazon RDS.

## Files To Deploy

Your source bundle should contain:

- `app.py`
- `Procfile`
- `requirements.txt`
- `templates/`
- `static/`
- `database.db`

Do not include:

- `.venv/`
- `.idea/`
- `__pycache__/`
- `.DS_Store`
- old zip files such as `dishan.zip`
- macOS metadata folders such as `__MACOSX/`

## If `database.db` Does Not Exist

If you already have a working local `database.db`, use that file and upload it with the app.

If you do not have one yet, create it before deployment. The following schema is the minimum schema inferred from `app.py`:

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS seeker_profiles (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    phone TEXT,
    age INTEGER,
    marks10 REAL,
    marks12 REAL,
    gpa REAL,
    qualification TEXT,
    degree TEXT,
    branch TEXT,
    college_name TEXT,
    college_type TEXT,
    skills TEXT,
    experience_level TEXT,
    sector_interest TEXT,
    preferred_mode TEXT,
    preferred_location TEXT,
    caste_category TEXT,
    rural_urban TEXT,
    aspirational_district TEXT,
    lor_available TEXT,
    first_time_intern TEXT,
    pwd TEXT,
    income_bracket TEXT,
    employed_fulltime TEXT,
    student_fulltime TEXT,
    distance_online_student TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS internships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_user_id INTEGER NOT NULL,
    company_name TEXT NOT NULL,
    role_title TEXT NOT NULL,
    sector TEXT NOT NULL,
    required_skills TEXT NOT NULL,
    seats INTEGER NOT NULL DEFAULT 0,
    stipend TEXT,
    mode TEXT NOT NULL,
    location TEXT NOT NULL,
    min_gpa REAL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    FOREIGN KEY (company_user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    seeker_user_id INTEGER NOT NULL,
    internship_id INTEGER NOT NULL,
    match_score REAL DEFAULT 0,
    match_reason TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    UNIQUE(seeker_user_id, internship_id),
    FOREIGN KEY (seeker_user_id) REFERENCES users(id),
    FOREIGN KEY (internship_id) REFERENCES internships(id)
);
```

You can create the file from Terminal with:

```bash
sqlite3 database.db
```

Paste the SQL above, then type:

```sql
.quit
```

## Create a Clean Zip for Elastic Beanstalk

Do not upload a Finder-generated zip that contains `__MACOSX`. Create the bundle from Terminal:

```bash
zip -r pm-internship-eb.zip app.py Procfile requirements.txt templates static database.db
```

## Deploy With The AWS Console

1. Open the AWS Elastic Beanstalk console.
2. Click `Create application`.
3. Enter an application name such as `pm-internship-scheme`.
4. Choose `Web server environment`.
5. For platform, choose the latest supported Python 3 platform in your region.
6. Under application code, upload `pm-internship-eb.zip`.
7. For a demo deployment, a single-instance environment is enough.
8. Create the environment and wait until health becomes `Ok`.
9. Open the environment URL.

## Deploy With The EB CLI

Install and configure the EB CLI first, then run from the project root:

```bash
eb init
```

During `eb init`:

- choose your AWS region
- choose the Elastic Beanstalk application name
- choose a Python platform
- optionally set up SSH

Then create the environment:

```bash
eb create pm-internship-env
```

Deploy updates later with:

```bash
eb deploy
```

Open the deployed app:

```bash
eb open
```

## Recommended `.ebignore`

If you use the EB CLI, add a `.ebignore` file so Elastic Beanstalk does not upload local junk files. A good starting point is:

```gitignore
.venv/
.idea/
__pycache__/
*.pyc
.DS_Store
__MACOSX/
dishan.zip
pm-internship-eb.zip
```

## Post-Deployment Check

After deployment, verify:

- `/` loads the landing page
- `/login` loads
- `/signup` loads
- static CSS and JS are loading
- you can create users and log in without SQLite errors

## Common Problems

### `502 Bad Gateway`

Usually means the app did not start correctly. Check:

- `Procfile` exists at the bundle root
- `Procfile` uses `web: gunicorn --bind :8000 app:application`
- `requirements.txt` includes `gunicorn`

### `500 Internal Server Error` on login or signup

Usually means:

- `database.db` is missing
- one or more tables are missing

### Data disappears after a redeploy

This is expected with SQLite on Elastic Beanstalk instance storage. Use Amazon RDS if you need persistent data.

### Deployment bundle contains extra macOS files

Recreate the zip from Terminal instead of compressing from Finder.

## Security Note

The current code hardcodes:

```python
application.secret_key = "hackathon_secret_key"
```

That is fine for a classroom or hackathon demo, but not for a public deployment. Before a real deployment, move the secret key to an environment variable and read it from the app.

## References

- AWS Elastic Beanstalk Python deployment guide: https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/create-deploy-python-apps.html
- AWS Elastic Beanstalk Python platform guide: https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/create-deploy-python-container.html
- AWS Elastic Beanstalk Procfile and Gunicorn guide: https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/python-configuration-procfile.html
- AWS EB CLI setup: https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/eb-cli3.html
- AWS EB CLI deploy command: https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/eb3-deploy.html
