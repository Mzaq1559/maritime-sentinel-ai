# Deployment Guide

## Current status

The repository now includes a Lambda action-group executor and an OpenAPI schema for Amazon Bedrock Agents. **No AWS resources have been created or verified.** The action group, Lambda function, managed agent, Guardrail, IAM roles, and deployment remain pending AWS account access and explicit provisioning.

## Selected qualifying platform

The implementation targets **Amazon Bedrock Agents (Managed Agents)** using an OpenAPI action group backed by AWS Lambda. This is a managed Bedrock agent with a Lambda tool executor—not a homemade model loop.

Official AWS references:
- [Configure Lambda functions for Bedrock Agents](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-lambda.html)
- [Add an action group to a Bedrock Agent](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-action-add.html)

## Action group contract

- OpenAPI schema: `backend/app/agent/openapi.yaml`
- Lambda handler: `app.agent.lambda_handler.lambda_handler`
- Four POST operations only: `/get_marine_conditions`, `/get_wind_conditions`, `/assess_hazard`, and `/compare_locations`.
- The Lambda adapter checks exact path/method allowlisting, parses only declared properties, and invokes the same backend tool router used by the local API.
- Unknown paths and methods are rejected before any external data call.
- The adapter returns the Bedrock Agents Lambda response envelope and never returns exception text or stack traces.

## Package the Lambda executor

Use Python 3.11, matching the Lambda runtime. From the repository root:

```bash
rm -rf build/lambda
mkdir -p build/lambda
cp -R backend/app build/lambda/app
mkdir -p build/lambda/config
cp config/thresholds.yaml build/lambda/config/thresholds.yaml
python -m pip install -r deploy/lambda/requirements.txt -t build/lambda
(cd build/lambda && zip -qr ../maritime-sentinel-bedrock-tools.zip .)
```

Upload `build/maritime-sentinel-bedrock-tools.zip` to a Lambda function and set the handler to:

```text
app.agent.lambda_handler.lambda_handler
```

Configure a timeout appropriate for two upstream API requests (start with 30 seconds) and sufficient memory. The function needs outbound HTTPS access to the two fixed Open-Meteo endpoints. It does not need AWS secrets or permission to read secrets. Keep only the minimum CloudWatch Logs permissions required for runtime logging.

## Provisioning sequence

1. Sign in to the intended AWS account and choose a region.
2. Verify Amazon Bedrock Agents availability and foundation-model access in that region.
3. Create the Lambda function using the package instructions above.
4. Add a resource-based Lambda permission allowing the Bedrock service to invoke this specific function. Scope the source account/agent as narrowly as the AWS console/API supports; do not use a broad wildcard source.
5. Create an Amazon Bedrock Agent with a suitable supported foundation model.
6. Add an action group using `backend/app/agent/openapi.yaml` and the Lambda function ARN.
7. Attach a Bedrock Guardrail configured for prompt-attack filtering, sensitive-information filtering, and the project's denied scope.
8. Configure the agent instructions from `docs/AGENT_RULES.md`, prepare the agent, create an alias, and record the actual agent/alias IDs.
9. Invoke the managed agent with safe test prompts and confirm the four tools work.
10. Run the adversarial suite and record actual results. Capture a genuine screenshot of the deployed managed agent.

## Pre-deployment gates

- Verify the selected region, model ID, model access, Bedrock Agent quotas, Lambda runtime, and pricing.
- Use a least-privilege agent execution role and Lambda resource policy.
- Do not grant Secrets Manager access, vessel-control permissions, route-changing permissions, or arbitrary network/tool access.
- Configure frontend CORS to the exact production origin only.
- Never place AWS credentials in the frontend or Git repository.

## Cost

No cost estimate is asserted. Charges may include model inference, Lambda execution, logging, networking, and related services. Check current AWS pricing before provisioning, set budget alerts, and delete resources after testing if they are no longer needed.

## Teardown

Maintain an inventory of resources created. After testing, remove the agent alias and agent, action group, Lambda function, Lambda resource-based permission, dedicated IAM roles/policies, log groups, and any other resources created solely for this project. Do not delete shared or pre-existing resources.
