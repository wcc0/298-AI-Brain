# EC2 + Airflow + Slack Sync DAG (Supabase) Setup Guide

This guide walks you through, from scratch, how to:

- Create an EC2 instance.
- Install Python, Git, tmux, and Apache Airflow.
- Deploy this repo (FP) to the instance.
- Configure environment variables so the `slack_sync_dag` uses:
  - Slack OAuth credentials and bot token.
  - Supabase Postgres as the application database.
- Run Airflow webserver and scheduler in two tmux sessions so they keep running even if SSH disconnects.

> **Goal:** Airflow runs a single-worker `slack_sync_dag` that uses the existing `backend.services.slack_service` and `backend.services.db_service` to pull Slack data and store it in your Supabase database. The DAG is triggered manually from the Airflow UI.

---

## 1. Prerequisites

- An AWS account with permission to create EC2 instances and security groups.
- A Slack app already configured and authorized (OAuth) with a **Bot Token** that works with your local setup.
- A Supabase project already created and working with this application.
- This FP repository available in Git (or ready to `scp` to the server).

You should already have a `.env` in the FP project on your local machine that looks roughly like:

```bash
# PostgreSQL / Supabase
POSTGRES_HOST=db.your-supabase-host.supabase.co
POSTGRES_PORT=5432
POSTGRES_DB=postgres
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your-real-password

# Slack Configuration (for OAuth + API)
SLACK_CLIENT_ID=...
SLACK_CLIENT_SECRET=...
SLACK_REDIRECT_URI=https://your-ngrok-or-domain/api/slack/callback
SLACK_BOT_TOKEN=xoxb-...

# Other settings omitted for brevity
```

The **same values** will be used on the EC2 instance so that:

- `backend.services.db_service` connects to Supabase.
- `backend.services.slack_service` uses the Slack Bot token and OAuth settings.

---

## 2. Create the EC2 Instance

1. Go to **AWS Console → EC2 → Instances → Launch instances**.
2. **Name**: `airflow-slack-sync` (or any name you prefer).
3. **AMI**: Choose an Amazon Linux 2023 AMI (recommended) or Amazon Linux 2. The commands in this guide have been tested on **Amazon Linux 2023**.
4. **Instance type**: `t3.small`.
5. **Key pair**:
   - Create a new key pair or use an existing one.
   - Download the `.pem` file and keep it safe.
6. **Network settings / Security group**:
   - Allow **SSH** (port 22) from your IP.
   - Add an inbound rule for **Airflow UI**:
     - Type: Custom TCP
     - Port: `8080`
     - Source: your IP (recommended). For quick testing you can use `0.0.0.0/0` but this is not secure.
7. **Storage**:
   - 30 GB gp2/gp3 is fine.
8. Launch the instance and wait until it is in the `running` state.

---

## 3. SSH Into the Instance

From your local machine (where `your-key.pem` is stored):

```bash
chmod 400 your-key.pem

ssh -i your-key.pem ec2-user@<EC2_PUBLIC_IP>
```

Replace `<EC2_PUBLIC_IP>` with the public IPv4 address of the instance.

---

## 4. Install System Dependencies

On the EC2 instance (as `ec2-user`):

```bash
sudo yum update -y

# Install Python, pip, git, compiler, and tmux
sudo yum install -y python3 python3-pip git tmux gcc python3-devel

python3 --version
pip3 --version
```

---

## 5. Bring the FP Repo and .env to EC2

### 5.1 Clone the Repo

If your FP project is in a Git repo:

```bash
cd ~

# Replace with your actual repo URL
git clone <YOUR_REPO_URL> FP
cd FP
```

If you do not have Git hosting yet, you can copy the folder directly from your local machine using `scp`:

```bash
# From your local machine (not inside the EC2 SSH session):
scp -i your-key.pem -r /path/to/FP ec2-user@<EC2_PUBLIC_IP>:/home/ec2-user/
```

Then on the EC2 instance:

```bash
cd ~/FP
```

### 5.2 Create the .env on EC2

Inside `/home/ec2-user/FP`, create a `.env` file with your Supabase and Slack config. You can either:

- Copy the file using `scp` from your local machine, or
- Create it manually with `nano` and paste the contents.

Example using `nano` on EC2:

```bash
cd ~/FP
nano .env
```

Paste your existing `.env` content (POSTGRES_*, SLACK_*, etc.) from your local environment and save.

> **Note:** Do **not** commit `.env` to Git. Keep it only on machines that need it.

---

## 6. Create a Python Virtual Environment and Install Airflow

From `/home/ec2-user/FP`:

```bash
cd ~/FP
python3 -m venv venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip
```

### 6.1 Install Apache Airflow (SequentialExecutor)

We’ll install Airflow with the `postgres` extra so we can later use Postgres if desired, and we’ll use the official constraints file.

On **Amazon Linux 2023**, `python3 --version` should report something like `Python 3.9.24`, so we set `PYTHON_VERSION=3.9`:

```bash
export AIRFLOW_VERSION=2.9.3
export PYTHON_VERSION=3.9    # Matches the minor version from `python3 --version` on Amazon Linux 2023
export CONSTRAINT_URL="https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"

pip install "apache-airflow[postgres]==${AIRFLOW_VERSION}" --constraint "${CONSTRAINT_URL}"
```

### 6.2 Install Minimal Runtime Dependencies for the DAG (One-Time)

Next, install the minimal runtime dependencies used by `slack_sync_dag` and the backend services it touches. This step:

- Upgrades `typing_extensions` so Pydantic v2 / `pydantic-core` work correctly (fixes `Sentinel` import errors).
- Installs only the libraries needed by `backend.config`, `backend.services.db_service`, `backend.services.slack_service`, and the embedding service (for storing Slack message embeddings in Supabase).

Run this **inside the same virtualenv** (`source venv/bin/activate`):

```bash
# Upgrade packaging tools and typing_extensions
pip install --upgrade pip setuptools wheel typing_extensions

# Install minimal runtime deps needed by the DAG + backend services it calls
pip install \
  "pydantic>=2.5.0" "pydantic-settings>=2.1.0" python-dotenv \
  httpx asyncpg psycopg2-binary \
  numpy
```

With this, Airflow will have all the Python packages it needs to import `backend.config`, the DAG-specific `backend.dag_services.db_service_dag`, and `backend.dag_services.slack_service_dag`. Embeddings for Slack messages are handled by the main application (which still uses `backend.services.*`), not by the EC2 Airflow worker.

> Your `slack_sync_dag` relies on `backend.dag_services.slack_service_dag` and `backend.dag_services.db_service_dag`, which are part of this FP project. Those will be available once we configure `PYTHONPATH` below.

---

## 7. Initialize Airflow

Set `AIRFLOW_HOME` to a dedicated directory and initialize the Airflow metadata database (SQLite by default, which is fine for a single-worker setup):

```bash
export AIRFLOW_HOME=/home/ec2-user/airflow
mkdir -p "$AIRFLOW_HOME"

airflow db init
```

Create an admin user for the Airflow web UI:

```bash
airflow users create \
  --username admin \
  --firstname Admin \
  --lastname User \
  --role Admin \
  --email admin@example.com \
  --password admin
```

### 7.1 Verify Executor is SequentialExecutor

Airflow will default to `SequentialExecutor` when using SQLite. To confirm:

```bash
cd "$AIRFLOW_HOME"
grep executor airflow.cfg
```

You should see:

```ini
executor = SequentialExecutor
```

This ensures **only one worker/task at a time**, which matches the desired behavior for this DAG.

---

## 8. Make the DAG and Backend Code Visible to Airflow

Your DAG file is at:

```text
/home/ec2-user/FP/dags/slack_sync_dag.py
```

Airflow looks for DAGs in `$AIRFLOW_HOME/dags` by default.

### 8.1 Symlink the DAG into Airflow’s DAGs Folder

```bash
mkdir -p "$AIRFLOW_HOME/dags"

ln -s /home/ec2-user/FP/dags/slack_sync_dag.py \
      "$AIRFLOW_HOME/dags/slack_sync_dag.py"
```

### 8.2 Ensure Python Can Import `backend.*`

Your DAG imports:

```python
from backend.services.slack_service import get_slack_service
from backend.services.db_service import get_db_service
```

This means Python must be able to import the `backend` package, which lives inside `/home/ec2-user/FP`.

To make this work, set `PYTHONPATH` to include the FP project root whenever you run Airflow:

```bash
export PYTHONPATH=/home/ec2-user/FP
```

Also, ensure you have the virtual environment activated:

```bash
cd /home/ec2-user/FP
source venv/bin/activate
```

With these environment variables, when Airflow loads `slack_sync_dag.py`, it will be able to call:

- `get_slack_service()` → uses `SLACK_BOT_TOKEN` and OAuth config from `.env`.
- `get_db_service()` → connects to Supabase using POSTGRES_* values from `.env` via `backend.config.Settings`.

> **Result:** Your Slack sync DAG will use the same OAuth + tools + Supabase DB logic you already use locally.

---

## 9. Run Airflow with Two tmux Sessions (Webserver + Scheduler)

To keep Airflow running even if your SSH session disconnects, we’ll start the webserver and scheduler in separate `tmux` sessions.

### 9.1 Start tmux Session for Airflow Webserver

From the EC2 SSH shell:

```bash
cd /home/ec2-user/FP

# Create a new tmux session named "airflow-web"
tmux new -s airflow-web
```

Inside tmux (you’ll see a new terminal window):

```bash
# Set env and activate venv
export AIRFLOW_HOME=/home/ec2-user/airflow
export PYTHONPATH=/home/ec2-user/FP
source venv/bin/activate

# Start the Airflow webserver on port 8080
airflow webserver --port 8080
```

Leave this running. To detach from tmux (return to normal shell but keep webserver running):

- Press `Ctrl+b`, then `d`.

### 9.2 Start tmux Session for Airflow Scheduler

In the normal shell again:

```bash
cd /home/ec2-user/FP

# Create a new tmux session named "airflow-scheduler"
tmux new -s airflow-scheduler
```

Inside this tmux session:

```bash
export AIRFLOW_HOME=/home/ec2-user/airflow
export PYTHONPATH=/home/ec2-user/FP
source venv/bin/activate

# Start the Airflow scheduler
airflow scheduler
```

Again, detach with `Ctrl+b`, then `d`.

Now you have:

- `airflow-web` tmux session: running the webserver.
- `airflow-scheduler` tmux session: running the scheduler.

Both will continue running even if your SSH session drops.

To list existing tmux sessions:

```bash
tmux ls
```

To reattach to one:

```bash
tmux attach -t airflow-web
# or
 tmux attach -t airflow-scheduler
```

This setup uses **one Airflow worker (SequentialExecutor)**, but the EC2 effectively has two independent "workers" (tmux sessions) for reliability.

---

## 10. Access Airflow UI and Enable the Slack Sync DAG

From your local machine browser:

1. Open: `http://<EC2_PUBLIC_IP>:8080`
2. Log in with the admin credentials you created.
3. Find the DAG named `slack_sync_dag` in the DAG list.
4. Toggle it from **paused** to **unpaused**.
5. Trigger runs manually:
   - Click the play ▶️ icon in the DAG list, or
   - Go to the DAG page and trigger a run. The DAG does not run on a schedule.

### 10.1 Verify DAG Uses Slack OAuth + Supabase

When the DAG runs (`sync_slack` task):

- It calls `get_slack_service()`:
  - Uses `SLACK_BOT_TOKEN`, client ID/secret, and redirect URI from `.env`.
  - Talks to Slack’s Web API to pull channels and messages.
- It calls `get_db_service()`:
  - Uses `POSTGRES_*` values from `.env`.
  - Connects to your **Supabase Postgres** instance over SSL.
- It saves data using `DatabaseService.save_slack_channels` and `save_slack_messages` into the `slack_channels` and `slack_messages` tables in Supabase.
- It updates a `slack_sync_state` entry in the `settings` table, which is visible in your app’s Settings/Slack tab.

You can verify this:

- In Supabase UI → Database → Tables → check `slack_channels` and `slack_messages` for new rows after a run.
- In Supabase UI → `settings` table → look for `key = 'slack_sync_state'`.

---

## 11. Optional: Make Airflow Start Automatically on Reboot

For production-like usage, you might want Airflow to start automatically when the EC2 instance reboots. The simplest approach is to use `tmux` manually, but you can also:

- Create `systemd` service units for:
  - `airflow-webserver.service`
  - `airflow-scheduler.service`
- These services would:
  - `cd /home/ec2-user/FP`
  - `source venv/bin/activate`
  - Set `AIRFLOW_HOME` and `PYTHONPATH`
  - Run `airflow webserver` and `airflow scheduler` respectively.

This is optional and can be added later once everything is working reliably.

---

## 12. Troubleshooting Tips

- **DAG not visible in Airflow UI**:
  - Check that the symlink exists: `ls -l $AIRFLOW_HOME/dags`.
  - Check for import errors in the Airflow webserver logs (`tmux attach -t airflow-web`).
  - Confirm `PYTHONPATH` includes `/home/ec2-user/FP`.

- **Slack errors**:
  - Ensure `.env` on EC2 has the correct `SLACK_BOT_TOKEN` and OAuth settings.
  - Try hitting the local backend’s `/api/slack/channels` (if you expose it) to ensure Slack connectivity.

- **Database / Supabase errors**:
  - Confirm `POSTGRES_*` in `.env` match Supabase connection details.
  - Ensure Supabase allows connections from your EC2 instance IP (public access is typically allowed for Supabase projects; use password auth + SSL).

- **Airflow webserver or scheduler stopped**:
  - Use `tmux ls` to see if sessions still exist.
  - Reattach with `tmux attach -t airflow-web` or `tmux attach -t airflow-scheduler`.
  - If the process crashed, start it again using the commands in sections 9.1 and 9.2.

---

With this setup, you now have:

- An EC2 instance running Apache Airflow.
- Your `slack_sync_dag` using Slack OAuth and your existing Slack tools to pull data.
- All Slack channels and messages stored in your **Supabase Postgres** database via `backend.services.db_service`.
- Airflow webserver and scheduler running in separate tmux sessions so they keep running independently of your SSH connection.
