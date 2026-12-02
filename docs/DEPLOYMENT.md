# Deployment Guide — AgentCore Managed Harness

## Current status

The repository contains an Amazon Bedrock AgentCore managed-harness configuration template, a Boto3 harness client, four inline-function schemas, strict tool routing, and deterministic final-output validation. **No AWS resources have been created or verified.** The harness, model access, Guardrail, execution role, and deployment remain pending.

## Selected qualifying platform

The project targets the **Amazon Bedrock AgentCore managed harness**. The older Amazon Bedrock Agents service is labelled Agents Classic and is no longer open to new customers; this project does not use its legacy Lambda action-group API.

Official AWS references:
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness.html
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-tools.html
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-get-started.html
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-models.html
- https://github.com/aws/agentcore-cli

## Why inline functions

AgentCore inline functions pause the managed harness and hand tool calls back to the application. This backend executes those calls through the exact same dispatch_tool allowlist and returns structured tool results to the harness.

The harness exposes only these four inline functions:
1. get_marine_conditions(lat, lon)
2. get_wind_conditions(lat, lon)
3. assess_hazard(lat, lon)
4. compare_locations(points[]) — maximum five coordinates.

The backend passes the four tool definitions and the four matching @tool_name allowedTools selectors on every InvokeHarness call. This matters because AgentCore also provides built-in shell and file_operations tools by default; allowedTools must be restricted on every invocation. Do not grant the caller bedrock-agentcore:InvokeAgentRuntimeCommand, which bypasses the LLM tool-selection path.

## Harness configuration files

- Harness resource template: deploy/agentcore/harness.json
- System prompt: deploy/agentcore/system-prompt.md
- Harness client and tool handoff: backend/app/agent/agentcore_client.py
- Local API endpoint: POST /agent/chat
- Runtime ARN environment variable: AGENTCORE_HARNESS_ARN
- Optional Boto3 dependency: pip install -e ".[agentcore]"

The template disables memory for the MVP and uses the documented Bedrock global inference profile global.anthropic.claude-sonnet-4-6. This model is billed through AWS Marketplace, not under the Amazon Bedrock line item. Confirm account access, Marketplace terms, regional availability, and current pricing before deployment. Replace the model ID if necessary.

The application sets limits of 8 iterations, 2,048 output tokens, and 90 seconds on every invocation.

## Container build and local smoke test

The repository includes a minimal non-root Docker image for the FastAPI API and same-origin dashboard. It does not install the optional Boto3 dependency by default, does not contain AWS credentials, and does not provision AWS resources.

    docker build -t maritime-sentinel-ai .
    docker run --rm -p 8000:8000 \
      -e APP_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" \
      maritime-sentinel-ai

Verify `http://localhost:8000/health` returns the prototype health response and open `http://localhost:8000` for the dashboard. The health check verifies process availability only; it does not verify upstream marine data or AgentCore connectivity.

For a cloud runtime, inject `APP_API_TOKEN` through the platform secret manager. Attach a least-privilege IAM role to the workload for AgentCore invocation; never copy AWS access keys into the image or environment file. The default container does not enable public unauthenticated API access.

## Create and deploy the managed harness

Prerequisites:
- Node.js 20+ and npm for the AgentCore CLI.
- AWS CLI configured with the intended account and Region.
- IAM permissions to create/deploy AgentCore resources and pass the intended execution role.
- Confirm model availability, Marketplace terms, and pricing before deployment.

From a working directory beside this repository:

    npm install -g @aws/agentcore

    agentcore create --name MaritimeSentinel --memory none
    cd MaritimeSentinel

    # Replace this path with the actual location of the cloned repository.
    cp /path/to/maritime-sentinel-ai/deploy/agentcore/harness.json app/MaritimeSentinel/harness.json
    cp /path/to/maritime-sentinel-ai/deploy/agentcore/system-prompt.md app/MaritimeSentinel/system-prompt.md

    agentcore validate
    agentcore deploy
    agentcore status --json

Record the real harness ARN shown by agentcore status. Do not invent or commit the ARN.

## Configure the backend

Install the application and optional Boto3 dependency:

    python -m pip install -e ".[dev,agentcore]"
    export AGENTCORE_HARNESS_ARN="arn:aws:bedrock-agentcore:<region>:<account-id>:harness/<actual-harness-id>"
    export AWS_REGION="<your-region>"
    export APP_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
    uvicorn app.api.main:app --app-dir backend --reload

The FastAPI endpoint POST /agent/chat invokes bedrock-agentcore:InvokeHarness, processes inline tool handoffs, executes the approved backend handlers, and validates the final response against collected tool results. The endpoint is not usable until a real harness ARN and AWS credentials are configured. Both POST API routes require the X-API-Key header to match APP_API_TOKEN; the server fails closed if that token is unset. Do not expose this shared token in browser code. Put the API behind a server-side proxy or proper identity provider before public deployment.

Example request body:

    {
      "prompt": "Give me a marine conditions briefing for latitude 24.9 and longitude 67.1.",
      "session_id": "a-session-id-with-at-least-33-characters"
    }

Send the X-API-Key header with the server-side token. Use a stable session ID to continue a conversation. The backend generates a UUID when none is supplied.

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

Remove the harness from the AgentCore CLI project, deploy the updated project, and verify the resource is gone in agentcore status and the AWS console. Delete any project-specific execution role, log groups, and other resources only after confirming they are not shared or pre-existing.
