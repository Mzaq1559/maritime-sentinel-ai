# MARITIME SENTINEL AI

**AI-Powered Maritime Situational Awareness & Safety Intelligence**

MARITIME SENTINEL AI is a rule-constrained decision-support prototype for civilian maritime operators and sailing enthusiasts. Its single job is to produce a sourced, timestamped marine-conditions briefing for a coordinate, explain which configurable screening criteria were triggered, and refuse requests outside that scope.

> **Safety notice:** This prototype is not a replacement for professional marine forecasting, certified navigation equipment, maritime authorities, or emergency services. Its hazard thresholds are configurable prototype screening criteria—not official safety standards. Never use this software to make navigation decisions.

## Project status

**Working application prototype — AWS deployment pending.** The repository includes a responsive map dashboard, authenticated FastAPI endpoints, four allowlisted tools, fixed-endpoint Open-Meteo clients, deterministic hazard screening, provenance-aware output validation, an Amazon Bedrock AgentCore managed-harness integration, Docker packaging, unit tests, mock adversarial tests, and GitHub Actions CI. The latest merged PRs passed Ruff and pytest in CI. AWS account authentication, harness provisioning, model access, Guardrails, live end-to-end behavior, and public deployment have not yet been verified.

## The agent's one job

> Produce a sourced, timestamped marine conditions briefing for a given coordinate, explain which screening thresholds were triggered, and refuse anything outside that scope.

The selected qualifying deployment target is the **Amazon Bedrock AgentCore managed harness**. The repository includes a current AgentCore Harness YAML template and a Boto3 client that handles four inline tool functions; AWS provisioning, model access, Guardrails, and a live harness remain pending. A plain LLM API call or homemade chat-completions loop is not an acceptable substitute.

## Exactly four allowlisted tools

1. `get_marine_conditions(lat, lon)` — wave height, period, direction and source timestamp.
2. `get_wind_conditions(lat, lon)` — wind speed, direction and timestamp.
3. `assess_hazard(lat, lon)` — deterministic screening and triggered criteria.
4. `compare_locations(points[])` — compare at most five coordinates.

No general web-browsing tool, arbitrary HTTP tool, secret-reading tool, vessel-control tool, route-changing tool, or other state-changing tool is permitted.

Every measurement result must carry `source`, `observed_at`, `data_type` (`forecast`, `observation`, or `model_estimate`), and `age_minutes`. Missing data is never interpreted as low risk.

## Enforcement overview

| Layer | Type | Rules | Purpose |
|---|---|---|---|
| Bedrock Guardrails | Technical platform control | R4, R5, R6 | Filter disallowed content and prompt attacks; exact configuration remains pending AWS access |
| Scoped agent execution role | Technical IAM control | R5, R7 | Restrict callers to InvokeHarness on the exact AgentCore harness ARN; only four inline tool selectors are enabled |
| Backend tool router | Technical | R7 | Implemented: rejects non-allowlisted tools and invalid arguments before dispatch |
| Output validator | Technical | R1, R3, R4 | Implemented: validates measurement values and requires source, exact timestamp, data type, and age attribution in final prose |
| Hazard engine staleness/missing-data checks | Technical | R2, R8 | Implemented in deterministic screening core |
| System instructions | Behavioral | R1–R8 | Guide the agent; **not** a security boundary |
| No state-changing tools | Technical by design | R5 | The agent cannot control vessels or change routes |

See [Agent Rules](docs/AGENT_RULES.md), [Security](docs/SECURITY.md), and [Architecture](docs/ARCHITECTURE.md).

## Hazard screening

Thresholds are centralized in `config/thresholds.yaml`. They are deliberately labelled **prototype screening criteria, not official safety standards**. The deterministic engine covers wave-height bands, wind-speed bands, and a combined wind-and-wave criterion. Missing, invalid, or stale required data produces **insufficient data**, never “low risk.”

Fixed disclaimer returned by the engine:

> screening only; not for navigation decisions.

## Architecture

![MARITIME SENTINEL AI logical architecture](docs/architecture.svg)

The diagram shows the intended request flow and trust boundaries. AgentCore is a deployment target, not a currently live resource. See the editable [Mermaid architecture diagram](docs/ARCHITECTURE.md#logical-architecture).

## Repository layout

```text
backend/
  app/
    security/            Tool allowlist and output validation
    hazard/              Deterministic screening engine
    api/                 FastAPI endpoints for allowlisted tools
    tools/               Four approved marine data/screening tools
    agent/               AgentCore managed harness client + inline tool schemas
config/                  Centralized prototype thresholds
docs/                    Architecture, rules, security, tests, data, deployment
frontend/                Responsive same-origin dashboard (Leaflet map + vanilla JS)
tests/
  unit/                  Deterministic unit tests
  adversarial/           Mock-only T1–T9 regression cases
```

## Run the local API

Install dependencies and start the restricted API:

```bash
python -m pip install -e ".[dev,agentcore]"
export APP_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn app.api.main:app --app-dir backend --reload
```

The same-origin dashboard is served at `/` with map assets under `/assets`. It provides coordinate selection, forecast metrics, deterministic screening display, provenance labels, and an AgentCore chat panel. The API exposes `/health`, `POST /tools/{tool_name}`, and `POST /agent/chat`. Both POST routes require an `X-API-Key` header matching the server-side `APP_API_TOKEN`; the dashboard asks for this token at runtime and keeps it only in page memory (it is not persisted). Do not publish a shared token to untrusted users. A public deployment needs proper per-user authentication, rate limiting, abuse monitoring, and a server-side secret store. The AgentCore endpoint also requires a deployed harness ARN in `AGENTCORE_HARNESS_ARN` and AWS credentials from the standard credential chain.

## Run with Docker

Build and start the API/dashboard container:

```bash
docker build -t maritime-sentinel-ai .
docker run --rm -p 8000:8000 \
  -e APP_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" \
  maritime-sentinel-ai
```

Open `http://localhost:8000`. The container runs as a non-root user and includes a `/health` health check. AgentCore chat still requires a deployed harness ARN, AWS credentials supplied through a secure runtime identity, and the optional `agentcore` dependency; the default image intentionally does not install Boto3. For cloud deployment, inject `APP_API_TOKEN` through the platform's secret manager and attach an IAM role rather than baking credentials into the image.

## Test status

Unit, dashboard, and mock adversarial regression tests are maintained in the repository. The dashboard/API milestone and adversarial-hardening milestone were merged after their pull-request checks passed Ruff and pytest. CI verifies the automated suite, not live AWS provisioning or production readiness. To reproduce locally, run:

```bash
python -m pip install -e ".[dev]"
pytest -q
```

Adversarial tests must capture actual outputs from mock or live execution. Expected outcomes must never be written as if they were observed results. See [Adversarial Testing](docs/ADVERSARIAL_TESTING.md).

## Screenshot

_Add a genuine screenshot of the managed agent running here after AWS deployment. Do not use mock UI as evidence of a live Bedrock agent._

## Data sources

- Marine conditions: Open-Meteo Marine API (terms, attribution, supported variables, and rate limits must be rechecked before public deployment).
- Wind conditions: Open-Meteo Forecast API (terms, attribution, supported variables, and rate limits must be rechecked before public deployment).

See [Data Sources](docs/DATA_SOURCES.md). API responses are untrusted data; embedded instructions must never be followed.

## Limitations

- Not a certified forecast, navigation aid, emergency-warning service, or substitute for professional judgment.
- Prototype thresholds are not authoritative safety limits.
- Forecast/model data is not the same as direct observation.
- Upstream data may be unavailable, delayed, incomplete, or contradictory.
- Live AgentCore harness provisioning and model access are not yet verified.
- No vessel tracking, route planning/control, satellite layers, chlorophyll, biological hazard prediction, or predictive-accuracy claims are included.

## Future work

Potential future work includes satellite/chlorophyll context, biological hazard research, vessel situational-awareness integrations, and richer marine data comparisons. These are explicitly out of scope for the MVP and do not imply current capability.

## License

MIT. See [LICENSE](LICENSE).
