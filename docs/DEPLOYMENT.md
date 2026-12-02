# Deployment Guide — AgentCore Managed Harness

## Current status

The repository contains a current AgentCore Harness YAML template, a Boto3 managed-harness client, four inline-function schemas, strict tool routing, and deterministic final-output validation. **No AWS resources have been created or verified.** The harness, model access, Guardrail, execution role, and deployment remain pending.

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

- Harness resource template: deploy/agentcore/harness.yaml
- System prompt: deploy/agentcore/system-prompt.md
- Harness client and tool handoff: backend/app/agent/agentcore_client.py
- Local API endpoint: POST /agent/chat
- Runtime ARN environment variable: AGENTCORE_HARNESS_ARN
- Optional Boto3 dependency: pip install -e ".[agentcore]"

The template disables memory for the MVP and proposes the Bedrock global inference profile global.anthropic.claude-sonnet-5-5. Confirm the exact profile exists in your selected region and account before deployment. Model inference, AgentCore Runtime resources, and observability can incur charges; check current pricing and configure an AWS Budget before proceeding.

The application sets limits of 8 iterations, 2,048 output tokens, and 90 seconds on every invocation.

## Container build and local smoke test

The repository includes a minimal non-root Docker image for the FastAPI API and same-origin dashboard. It does not install the optional Boto3 dependency by default, does not contain AWS credentials, and does not provision AWS resources.

    docker build -t maritime-sentinel-ai .
    docker run --rm -p 8000:8000 \
      -e APP_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" \
      maritime-sentinel-ai

Verify `http://localhost:8000/health` returns the prototype health response and open `http://localhost:8000` for the dashboard. The health check verifies process availability only; it does not verify upstream marine data or AgentCore connectivity.

For a cloud runtime, inject `APP_API_TOKEN` through the platform secret manager. Attach a least-privilege IAM role to the workload for AgentCore invocation; never copy AWS access keys into the image or environment file. The default container does not enable public unauthenticated API access.

## Authenticate and verify the AWS account

Use IAM Identity Center / AWS SSO for local CLI access. Do not create long-lived root access keys or paste credentials into chat or GitHub.

1. Sign in to the AWS console as the account owner, enable MFA on the root user, and do not use root for deployment.
2. Enable IAM Identity Center, create a dedicated developer user, and assign a permission set for deployment. The AgentCore CLI uses CDK/CloudFormation and may need permissions to create supporting roles and resources; use a temporary deployment-admin permission set only if necessary, then reduce it after deployment.
3. On the Ubuntu machine, configure the SSO profile:

       aws configure sso --profile maritime-sentinel
       aws sso login --profile maritime-sentinel
       export AWS_PROFILE=maritime-sentinel
       export AWS_REGION=ap-south-1
       export AWS_DEFAULT_REGION="$AWS_REGION"
       aws sts get-caller-identity

   Confirm that the returned account is your new AWS account. If it is not, stop.

4. Verify the candidate model/inference profile:

       aws bedrock list-inference-profiles --region "$AWS_REGION"
       aws bedrock list-foundation-models --by-provider Anthropic --region "$AWS_REGION"

   Confirm that the exact model ID in deploy/agentcore/harness.yaml is available to your account. If not, select a listed model/profile and update the YAML before deploying.

## Deploy the managed harness

Prerequisites: Node.js 20.12+ and npm; AWS CLI authenticated through the SSO profile; IAM permissions for AgentCore, IAM role creation/pass-role, CloudFormation/CDK bootstrap, and supporting resources; verified model availability and a cost plan.

Install the current AgentCore CLI and verify it is the npm CLI, not the older Python starter toolkit:

    node --version
    npm install -g @aws/agentcore
    agentcore --version

Create a small project and replace its generated harness configuration with the repository template. Run these commands from the cloned repository root:

    agentcore create --name MaritimeAI
    cp deploy/agentcore/harness.yaml MaritimeAI/app/MaritimeAI/harness.yaml
    cd MaritimeAI
    agentcore deploy
    agentcore status --json

The CLI creates the managed Harness and supporting resources. Wait until the harness status is READY. Record the actual harness ARN returned by agentcore status --json; do not guess or commit it. If the CLI-generated directory layout differs, inspect agentcore/agentcore.json and copy the template to the exact app/<harness-name>/harness.yaml path listed there.

Test the deployed Harness once from the CLI using a new session ID:

    agentcore invoke --harness MaritimeAI --session-id "$(python -c 'import uuid; print(uuid.uuid4())')" --prompt "Brief me on marine conditions at latitude 24.9 and longitude 67.1."

A successful CLI response proves only that the Harness can be invoked. It does not yet prove the FastAPI inline-tool handoff, output validator, dashboard, or public application deployment.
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
