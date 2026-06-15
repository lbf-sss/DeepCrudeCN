# DeepCrudeCN

DeepCrudeCN is a prototype platform for crude-oil research, monitoring, and decision support in the Chinese market context. It combines inventory monitoring, SC-Brent spread analysis, risk scenario simulation, and local sentiment/policy signal extraction into a web demo backed by FastAPI.

> This repository is prepared for public release. Runtime caches, local environments, model checkpoints, logs, and generated research outputs are excluded by `.gitignore`.

## Features

- **Inventory monitoring**: normalizes depot-level inventory signals and exposes overview/history APIs.
- **SC-Brent arbitrage analysis**: tracks spread changes, Z-score regimes, and heuristic trading signals.
- **Risk scenario simulation**: estimates market pressure under policy, macro, supply, demand, and geopolitical shocks.
- **Sentiment and policy signals**: aggregates Chinese-market news/comment signals and returns trend, ratio, word-cloud, and news endpoints.
- **Research modules**: includes exploratory pipelines for causal graphs, price forecasting, inventory inference, and sentiment structuring.

## Repository Layout

```text
huaqi/
├── backend/                 # FastAPI app and service layer
│   ├── app.py
│   └── services/
├── frontend/                # Static single-page dashboard
│   └── index.html
├── research/                # Research and modelling pipelines
│   ├── causal_graph/
│   ├── inventory_market/
│   ├── price_forecast/
│   └── sentiment_policy/
├── scripts/                 # Local demo and report utilities
├── docs/                    # Technical reports, screenshots, and media
├── promo-video/             # Optional Remotion promotional video project
├── .env.example             # Environment variable template
├── .gitignore
├── README.md
├── README_WINDOWS.md
└── requirements.txt
```

## Quick Start

### 1. Create an environment

Python 3.10 or 3.11 is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

For Windows-specific setup notes, see [README_WINDOWS.md](README_WINDOWS.md).

### 2. Configure environment variables

Copy the example file and fill in only the credentials you need:

```bash
cp .env.example .env
```

Supported variables:

```bash
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
TUSHARE_TOKEN=
TINYSHARE_TOKEN=
```

The web demo can run with degraded/mock fallbacks when some external data credentials are not configured.

### 3. Start the backend

```bash
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

Backend URLs:

- API root: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`

### 4. Start the frontend

In another terminal:

```bash
python -m http.server 8080 --bind 127.0.0.1 --directory frontend
```

Open:

```text
http://127.0.0.1:8080
```

### 5. Optional helper scripts

On macOS/Linux:

```bash
./scripts/start_demo.sh
./scripts/smoke_test.sh
./scripts/stop_demo.sh
```

## API Overview

The FastAPI backend exposes the main dashboard data through these endpoint groups:

- `GET /inventory/overview`
- `GET /inventory/history`
- `GET /arbitrage/spread`
- `GET /arbitrage/signals`
- `POST /arbitrage/thresholds`
- `GET /risk/features`
- `POST /risk/calculate`
- `GET /sentiment/trend`
- `GET /sentiment/overview`
- `GET /sentiment/ratio`
- `GET /sentiment/wordcloud`
- `GET /sentiment/news`

Use `http://127.0.0.1:8000/docs` for the interactive OpenAPI documentation.

## Research Modules

Run research scripts from the repository root:

```bash
python research/price_forecast/run_prediction.py
python research/causal_graph/main.py
python research/inventory_market/run_inference_new.py
```

Notes:

- Large model checkpoints and generated outputs are intentionally not committed.
- Some research scripts require local data, trained weights, or external API credentials.
- The checked-in datasets under `research/causal_graph/data/` and `research/price_forecast/data/` are example inputs used by the research pipelines.

## Documentation

- [Windows setup guide](README_WINDOWS.md)
- [Chinese technical report](docs/DeepCrudeCN_技术报告中文.pdf)
- [English technical report](docs/DeepCrudeCN_技术报告英文.pdf)
- [Frontend page export](docs/DeepCrudeCN_前端页面.pdf)
- [Promotional video](docs/DeepCrudeCN_宣传短片.mp4)

Selected visual assets are available in [docs/tech_doc_assets](docs/tech_doc_assets).

## Optional Promo Video Project

The `promo-video/` directory contains a Remotion project for generating promotional material.

```bash
cd promo-video
npm install
npm run dev
```

Generated video outputs, Remotion caches, and `node_modules/` are ignored by Git.

## GitHub Release Checklist

Before publishing, verify:

- No `.env` file or real API credential is committed.
- No local virtual environment, `node_modules/`, logs, PID files, caches, or test results are committed.
- No model checkpoint files such as `*.pt`, `*.pth`, `*.pkl`, or generated `research/**/output/` files are committed.
- A project license is added if you want others to legally reuse the code.
- Large media files are acceptable for the target repository, or moved to Git LFS/releases if needed.

## License

No license file is currently included. Add a `LICENSE` file before public release if this project is intended for open-source reuse.
