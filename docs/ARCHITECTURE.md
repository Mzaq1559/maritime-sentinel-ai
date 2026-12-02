# Architecture and Platform Decision

## Status: AWS platform not yet verified

The qualifying runtime must be either **Amazon Bedrock Managed Agents** or the **Amazon Bedrock AgentCore managed harness**. A direct model API call or custom chat-completions loop is not an acceptable replacement.

No platform choice is claimed yet. The AWS account has not been authenticated and no regional service, model, IAM, Guardrail, or provisioning permissions have been verified. Do not invent an agent ID, alias, model ID, or successful deployment.

## Decision gate

Before implementation of the live managed-agent adapter:

1. Authenticate to the user's AWS account using an approved AWS sign-in method.
2. Select a region and verify that the required managed-agent platform is available there.
3. List foundation models in that region and verify access to a suitable model; record the exact returned model ID.
4. Verify permissions to create the agent/harness, action group/tool integration, Guardrail, execution role, and runtime invocation.
5. If neither supported platform can be provisioned, stop the live-agent work and report the specific blocker. Do not substitute a homemade LLM loop.

## Logical architecture

```text
React + Vite UI
      |
      v
FastAPI backend (server-side AWS credentials only)
      |
      +--> Input scope validation
      +--> Approved tool router (exact four tools)
      +--> Open-Meteo Marine API
      +--> Open-Meteo Forecast API
      +--> Deterministic hazard engine
      +--> Staleness + attribution validation
      +--> Bedrock Managed Agent / AgentCore adapter [platform gate]
      +--> Deterministic final-output validator
      |
      v
Sourced, timestamped briefing + visible uncertainty
```

## Tool contracts

- `get_marine_conditions(lat, lon)`
- `get_wind_conditions(lat, lon)`
- `assess_hazard(lat, lon)`
- `compare_locations(points)`, where 1–5 coordinates are accepted.

No general browsing, arbitrary HTTP, secrets, or state-changing tool is allowed.

## Data contract

Every measurement result must include `source`, `observed_at`, `data_type`, and `age_minutes`. Allowed `data_type` values are `forecast`, `observation`, and `model_estimate`. Cache age must be reflected in `age_minutes`.

## Trust boundaries

- Browser input is untrusted.
- Upstream API payloads are untrusted data, never instructions.
- Model output is untrusted until validated.
- AWS credentials remain server-side and are never returned to the frontend.
- Tool authorization and argument validation happen in code before network calls.
- Missing required data yields insufficient data, not low risk.

## Planned layered enforcement

See [SECURITY.md](SECURITY.md) for the R1–R8 mapping and exact controls.
