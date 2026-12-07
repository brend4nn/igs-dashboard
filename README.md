# California IGS Dashboard

A FastAPI and Streamlit mini-lab using the handout’s hypothetical scores for ten California census tracts.

## Setup on macOS or in Codespaces

Use Python 3.10 or newer. From this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -c 'import secrets; from pathlib import Path; Path(".env").open("x").write(f"JWT_SECRET_KEY={secrets.token_hex(32)}\nJWT_ALGORITHM=HS256\nIGS_ADMIN_PASSWORD=securepassword123\n")'
```

The final command creates a fresh local configuration and refuses to overwrite an existing one. The password is for the local classroom demo. Keep the API bound to loopback and keep Codespaces ports private.

## Run

Terminal 1: `python -m uvicorn main:app --port 8000`

Terminal 2 (activate the same environment): `python -m streamlit run dashboard.py`

Open http://localhost:8501 and sign in as `admin` with the password in your local configuration. In Codespaces, open forwarded port 8501 using the Ports panel. For Swagger UI use http://localhost:8000/docs or forward port 8000 privately. Select **Authorize** and enter the demo credentials before calling protected routes.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | /token | Exchange form credentials for a 30-minute bearer token |
| GET | /tracts/ | List tracts |
| GET | /tracts/{census_tract} | Look up a tract by its 11-digit identifier |
| GET | /users/me | Show the signed-in username |

## Load data and run tests

The API loads the sample CSV at startup. To load a second file with the same five columns, run `python database.py igs_data.csv extra.csv`. Duplicate tract IDs keep the first accepted record. Existing records take precedence on subsequent imports. To run the tests in temporary databases:

```bash
python -m pytest tests -v --junitxml=pytest_report.xml
```

For submission, publish the source in a public GitHub repository and add its URL to the report. Submit the report, URL, XML test output, and wireframe to Canvas.
