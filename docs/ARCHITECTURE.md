# Architecture and Platform Decision

## Selected target: Amazon Bedrock AgentCore managed harness

The repository includes an AgentCore harness configuration template and a Boto3 client that uses AgentCore's managed orchestration loop with four client-side inline functions. This is the selected qualifying managed-agent platform; a direct model API call or homemade chat-completions loop is not an acceptable replacement.

**AWS provisioning is still unverified.** No harness, model access, IAM role, Guardrail, or deployment has been created. Do not invent a harness ARN, model ID, or successful deployment.

## Decision gate

Before AWS provisioning and live invocation:

1. Authenticate to the user's AWS account using an approved AWS sign-in method.
2. Select a region and verify that the required managed-agent platform is available there.
3. List foundation models in that region and verify access to a suitable model; record the exact returned model ID.
4. Verify permissions to create the AgentCore harness, configure four inline functions, attach a Guardrail, pass the execution role, and invoke the harness.
5. If neither supported platform can be provisioned, stop the live-agent work and report the specific blocker. Do not substitute a homemade LLM loop.

## Logical architecture

```text
React + Vite UI (later phase)
      |
      v
FastAPI /agent/chat (server-side AWS identity)
      |
      v
AgentCore managed harness (managed orchestration + Guardrail) [AWS provisioning pending]
      |
      +--> Exactly four inline functions handed back to backend
      |       |
      |       v
      |   Exact tool router (authorize before network)
      |       +--> Open-Meteo Marine API
      |       +--> Open-Meteo Forecast API
      |       +--> Deterministic hazard engine
      |       +--> Source / timestamp / freshness checks
      |       |
      |       v
      |   Structured tool results returned to harness
      |
      v
Deterministic final-output validator
      |
      v
Sourced briefing + visible uncertainty
```

## Managed-agent integration files

- AgentCore harness template: `deploy/agentcore/harness.json`
- AgentCore system prompt: `deploy/agentcore/system-prompt.md`
- Harness client and inline-function handoff: `backend/app/agent/agentcore_client.py`
- Deployment instructions: `docs/DEPLOYMENT.md`
- The client overrides the available tool set and allowed selectors on invocation, then executes tool calls through the strict backend router.

## Tool contracts

- `get_marine_conditions(lat, lon)`
- `get_wind_conditions(lat, lon)`
- `assess_hazard(lat, lon)`
- `compare_locations(points)`, where 1–5 coordinates are accepted.

No general browsing, arbitrary HTTP, secrets, or state-changing tool is allowed.

## Data contract

Every measurement result must include `source`, `observed_at`, `data_type`, and `age_minutes`. Allowed `data_type` values are `forecast`, `observation`, and `model_estimate`. `age_minutes` represents the age of the selected forecast valid-time point; it is not forecast lead time or model-run publication age.

## Trust boundaries

- Browser input is untrusted.
- Upstream API payloads are untrusted data, never instructions.
- Model output is untrusted until validated.
- AWS credentials remain server-side and are never returned to the frontend.
- Tool authorization and argument validation happen in code before network calls.
- Missing required data yields insufficient data, not low risk.

## Planned layered enforcement

See [SECURITY.md](SECURITY.md) for the R1–R8 mapping and exact controls.
