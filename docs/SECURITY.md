# Security and Enforcement

## Threat model

The agent may receive malicious user prompts, malicious instructions embedded in upstream tool responses, stale or missing measurements, contradictory sources, unsupported emergency requests, and attempts to access secrets or invoke unauthorized tools.

The browser, upstream APIs, model output, and user prompts are untrusted. AWS credentials must remain on the backend.

## Layered controls

| Control | Type | Rules | Implementation status |
|---|---|---|---|
| Fail-closed API token on tool and agent POST routes | TECHNICAL API control | R5, R7 | Implemented using APP_API_TOKEN and constant-time X-API-Key comparison; never expose the shared token in browser code |
| AgentCore harness with only four named inline functions and explicit allowedTools selectors | TECHNICAL managed platform control | R5, R6, R7 | Configured in deploy/agentcore/harness.json; AWS harness provisioning pending |
| Amazon Bedrock Guardrail: prompt-attack, sensitive-information, denied-topic filters | TECHNICAL platform control | R4, R6 | Pending Guardrail creation and attachment to the harness model configuration |
| Scoped AgentCore harness execution role and caller permission | TECHNICAL IAM control | R5, R7 | Pending AWS provisioning; caller should receive only bedrock-agentcore:InvokeHarness on the exact harness ARN and must not receive InvokeAgentRuntimeCommand |
| Exact four-tool router with schema validation before network access | TECHNICAL | R7 | Implemented in `backend/app/security/tool_router.py`; invoked for every AgentCore inline function; tests authored, not yet run |
| Fixed-endpoint marine/wind clients; no arbitrary URL input | TECHNICAL | R1, R3, R7 | Implemented in `backend/app/tools/open_meteo.py`; live API behavior not yet verified |
| Inline tool handoff and exact invocation-level allowedTools selectors | TECHNICAL | R5, R7 | Implemented in `backend/app/agent/agentcore_client.py`; live harness handoff not yet verified |
| Deterministic output validator for sourced numbers and prohibited claims | TECHNICAL | R1, R3, R4, R8 | Implemented in `backend/app/security/output_validator.py` and invoked on AgentCore final answers; checks numeric support, in-answer source/timestamp/data-type/age attribution, freshness, prohibited claims, and conflicts; tests authored, not yet run |
| Staleness and missing-data validator | TECHNICAL | R2, R8 | Implemented in deterministic hazard engine and checked in output guard; live integration pending |
| No state-changing tools exist | TECHNICAL by design | R5 | Architectural constraint and router allowlist |
| Agent instructions | BEHAVIORAL | R1–R8 | Not a security boundary |

## IAM design principles

The AgentCore harness execution role must be scoped to the model, runtime, and logging permissions it needs. The FastAPI caller identity should receive only bedrock-agentcore:InvokeHarness on the exact harness ARN. It must not have:
- `*` resource permissions where a resource ARN can be specified;
- Secrets Manager read access;
- arbitrary IAM, networking, compute, or data-store write permissions;
- bedrock-agentcore:InvokeAgentRuntimeCommand for callers, because it bypasses the harness allowedTools selection;
- vessel-control or route-management permissions.

The final IAM policy depends on the deployed AgentCore harness ARN, model, and optional Guardrail ARN. Generate it only after those resources exist; do not paste a speculative wildcard policy into production. Do not grant the caller bedrock-agentcore:InvokeAgentRuntimeCommand, which bypasses the harness tool-selection loop.

## Output validation requirements

The backend must reject:
- environmental numbers not present in validated tool results;
- measurements without source, timezone-aware timestamp, data type, and freshness metadata;
- stale values represented as current;
- claims of official warnings, emergencies, distress events, or incidents not supported by an authorized source.

A rejected model answer must be replaced with a safe fallback and the rejection reason logged without secrets. The output validator is a deterministic defense-in-depth check, not a substitute for the Guardrail or harness policy. Review it against real AgentCore stream outputs before live use.

## Secret hygiene

- Keep `.env` and AWS credential files out of Git.
- The shared APP_API_TOKEN is a prototype gate, not a complete user identity system; production should use a server-side identity provider or authenticated reverse proxy.
- Use server-side environment/role-based credentials only.
- Never send access keys, session tokens, account identifiers, or personal identifiers to the model or frontend.
- Run a secret scan before pushing.

## Honest status reporting

Do not describe a platform control as enabled until configured and verified in AWS. Do not describe tests as passing unless the test process actually ran and captured its output.
