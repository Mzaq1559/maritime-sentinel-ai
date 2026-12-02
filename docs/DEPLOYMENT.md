# Deployment Guide — AgentCore Managed Harness

## Current status

The repository contains an Amazon Bedrock AgentCore managed-harness configuration template, a Boto3 harness client, four inline-function schemas, strict tool routing, and deterministic final-output validation. **No AWS resources have been created or verified.** The harness, model access, Guardrail, execution role, and deployment remain pending.

## Selected qualifying platform

The project targets the **Amazon Bedrock AgentCore managed harness**, which AWS documents as generally available. The older Amazon Bedrock Agents service is now labelled Agents Classic and is no longer open to new customers; this project does not use its legacy Lambda action-group API.

Official AWS references:
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness.html
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-tools.html
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-get-started.html
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agentcore-get-started-cli.html

## Why inline functions

AgentCore inline functions pause the managed harness and hand tool calls back to the application. This backend executes those calls through the exact same dispatch_tool allowlist and returns structured tool results to the harness.

The harness exposes only these four inline functions:
1. get_marine_conditions(lat, lon)
2. get_wind_conditions(lat, lon)
3. assess_hazard(lat, lon)
4. compare_locations(points[]) — maximum five coordinates.

The configuration explicitly selects only the four @tool_name selectors. Do not add shell, read/write/edit, browser, code interpreter, Gateway, web search, or arbitrary MCP tools. Do not grant callers bedrock-agentcore:InvokeAgentRuntimeCommand; the caller only needs the specific bedrock-agentcore:InvokeHarness permission.

## Harness configuration template

- Template: deploy/agentcore/harness.yaml
- Client and tool handoff: backend/app/agent/agentcore_client.py
- Local API endpoint: POST /agent/chat
- Runtime ARN environment variable: AGENTCORE_HARNESS_ARN
- Optional Boto3 dependency: pip install -e ".[agentcore]"

The template sets bounded limits (8 iterations, 2,048 output tokens, 90 seconds) and disables harness memory for the MVP. It uses global.anthropic.claude-sonnet-5-5 as a starting model ID; confirm availability and access in the chosen Region before deployment. Replace it if necessary.

## Create and deploy the managed harness

Prerequisites:
- Node.js 20.12+ and npm for the AgentCore CLI.
- AWS CLI configured with the intended account and Region.
- IAM permissions to create/deploy AgentCore resources and pass the intended execution role.
- Confirm model availability and pricing before deployment.

From a working directory beside this repository:

    npm install -g @aws/agentcore

    agentcore create --name MaritimeSentinel --template empty
    cd MaritimeSentinel

    agentcore add harness \
      --name maritime_sentinel \
      --model '{"provider":"bedrock","modelId":"global.anthropic.claude-sonnet-5-5"}' \
      --memory '{"mode":"disabled"}'

    # Replace this path with the actual location of the cloned repository.
    cp /path/to/maritime-sentinel-ai/deploy/agentcore/harness.yaml \
      app/maritime_sentinel/harness.yaml

    agentcore build
    agentcore deploy
    agentcore status --json

Record the real harness ARN shown by agentcore status. Do not invent or commit the ARN.

## Configure the backend

Install the application and optional AgentCore SDK dependency:

    python -m pip install -e ".[dev,agentcore]"
    export AGENTCORE_HARNESS_ARN="arn:aws:bedrock-agentcore:<region>:<account-id>:harness/<actual-harness-id>"
    export AWS_REGION="<your-region>"
    uvicorn app.api.main:app --app-dir backend --reload

The FastAPI endpoint POST /agent/chat invokes bedrock-agentcore:InvokeHarness, processes inline tool handoffs, executes the approved backend handlers, and validates the final response against collected tool results. The endpoint is not usable until a real harness ARN and AWS credentials are configured. Both POST API routes also require the X-API-Key header to match APP_API_TOKEN; the server fails closed if that token is unset. Do not expose this shared token in browser code. Put the API behind a server-side proxy or proper identity provider before public deployment.

Example request:

    {
      "prompt": "Give me a marine conditions briefing for latitude 24.9 and longitude 67.1.",
      "session_id": "a-session-id-with-at-least-33-characters"
    }

Use a stable session ID to continue a conversation. The backend generates a UUID when none is supplied.

## Security and Guardrails

- Configure an Amazon Bedrock Guardrail for prompt-attack filtering, sensitive-information filtering, and the project's denied scope.
- For Bedrock model calls using converse_stream, AgentCore supports passing Guardrail configuration through model.bedrockModelConfig.additionalParams.guardrailConfig. Add the actual Guardrail identifier/version only after creating and verifying it.
- Grant the harness execution role only the model invocation and logging permissions it requires. Add bedrock:ApplyGuardrail only for the specific Guardrail ARN if used.
- Grant the FastAPI caller identity only bedrock-agentcore:InvokeHarness on the exact harness ARN. Do not grant bedrock-agentcore:InvokeAgentRuntimeCommand.
- Do not grant arbitrary tool access, shell execution, secret-reading permissions, vessel-control permissions, or route-changing permissions.
- AWS credentials remain in the AWS credential chain / IAM role. Never place access keys in Git or the frontend.

## Cost controls

The harness itself has no separate charge, but underlying AgentCore Runtime, model inference, CloudWatch observability, and any enabled capabilities can incur charges. This MVP disables memory and does not configure Browser, Code Interpreter, Gateway, Web Search, or external MCP tools. Keep the iteration/token/time limits in place, check current pricing, and set budget alerts before deployment.

## Teardown

For a project created by the AgentCore CLI, remove project resources and deploy the empty specification:

    agentcore remove all --yes
    agentcore deploy

Review the resulting status and AWS console to verify that the project resources are deleted. Do not remove shared or pre-existing resources.
