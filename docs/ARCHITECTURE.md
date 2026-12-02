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

![MARITIME SENTINEL AI logical architecture](architecture.svg)

The diagram is a logical view of the intended system. The AgentCore Harness is **not yet deployed**. The browser dashboard calls the authenticated FastAPI service. Direct condition panels call the same allowlisted backend tools; the chat path invokes the managed Harness with only four inline functions. Inline calls return to the backend, which validates the tool name and arguments before network dispatch. Results are checked for provenance, timestamp, data type, freshness, and contradictions before a briefing is returned.

### Editable Mermaid diagram

```mermaid
flowchart TB
    U["Browser dashboard<br/>Map · coordinates · conditions · chat"]
    API["FastAPI application<br/>API token auth · request validation"]
    HC["Amazon Bedrock AgentCore Harness<br/>Managed model orchestration<br/>(deployment pending)"]
    TOOLS["Exactly four inline functions<br/>marine · wind · hazard assessment · location comparison"]
    ROUTER["Backend allowlist router<br/>authorize before dispatch"]
    MARINE["Open-Meteo Marine API"]
    WIND["Open-Meteo Forecast API"]
    HAZARD["Deterministic hazard engine<br/>prototype thresholds"]
    VALID["Output validator<br/>source · timestamp · data type · freshness · conflicts"]
    OUT["Sourced briefing<br/>uncertainty · triggered criteria · safety disclaimer"]

    U --> API
    API --> HC
    HC --> TOOLS
    TOOLS --> ROUTER
    ROUTER --> MARINE
    ROUTER --> WIND
    ROUTER --> HAZARD
    MARINE --> VALID
    WIND --> VALID
    HAZARD --> VALID
    VALID --> HC
    HC --> API
    API --> OUT
    OUT --> U
```

### Trust boundaries

- Browser input is untrusted and authenticated API requests are validated server-side.
- AgentCore tool calls are not trusted merely because the model requested them; the backend checks the exact allowlist and schemas.
- Upstream API payloads are untrusted data, never instructions.
- Model output is untrusted until the output validator accepts it.
- AWS credentials remain server-side and are never returned to the frontend.
- Missing required data yields insufficient data, not low risk.

## Managed-agent integration files

- AgentCore harness template: `deploy/agentcore/harness.yaml`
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
