# Deployment and publication checklist

## Public research studio (GitHub Pages)
The free, read-only [live demo](https://bobby4525.github.io/CertaintyEdge/) requires no installation. It contains measured forecast results, all 27 scenario choices and product-level traces, not the source workbook or a live model service. To reproduce the static export, install Python requirements and run:

    python scripts/build_public_demo.py
    node --test tests/public_demo.test.mjs
    python -m http.server 8000 --directory public-demo

The Pages workflow builds, tests and deploys that export. The GitHub Pages site and simulator controls have been verified in a live browser. The full FastAPI application remains available locally.

## Local run
See README.md for Python 3.12 setup. Start the API with uvicorn and open /lab. Confirm /health returns artifact_files_ready true. Run Python tests and Node helper tests.

## React build verification
On a Node 22 environment with registry access, install and build the frontend. Commit the generated lockfile after successful installation for reproducible future builds (not available in this package). Open /studio/ and exercise the controls in a browser. Test mobile width and error states.

## Container
Dockerfile uses a multi-stage Node build and Python runtime, non-root API process, only source and aggregate artifacts, and a health check. It does not package the SQLite warehouse or raw workbook. Build and run:

    docker build -t retailiq:2.0 .
    docker run --rm -p 127.0.0.1:8000:8000 retailiq:2.0

Or docker compose up --build. The public-facing host needs to expose its assigned network port and HTTPS according to the chosen service. Select the hosting service, region, visibility and resource limits before deployment. No host account, payment or remote deployment is included.

## PostgreSQL 
For a local Docker setup copy .env.example to .env, set a strong RETAILIQ_DB_PASSWORD, and run docker compose --profile warehouse up -d postgres (starts a persistent local database on loopback only). Set RETAILIQ_POSTGRES_DSN with the same credentials. Run the source check then the migration as described in README. No raw transaction rows should be uploaded to public demo infrastructure.

## Publication
Create an empty, user-approved public or private GitHub repository; publish source, docs, tests and aggregate result artifacts only. Confirm that raw data, database files, secrets and caches are excluded. Run GitHub Actions and correct any failures before claiming a deployable React bundle. Configure a live HTTPS demo only after confirming the user-approved platform and costs. The source repository is now public at https://github.com/bobby4525/CertaintyEdge. [The release CI run](https://github.com/bobby4525/CertaintyEdge/actions/runs/52244320380) passed. Live static dashboard hosting is complete; external FastAPI hosting and container/PostgreSQL runtime validation remain outstanding.
