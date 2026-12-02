# Deployment Guide

## Current status

Deployment is blocked pending AWS account authentication and verification of a qualifying managed-agent platform. No AWS resources have been created by this project scaffold.

## Required platform

Use Amazon Bedrock Managed Agents or Amazon Bedrock AgentCore managed harness. Do not deploy a plain LLM API loop as a substitute.

## Pre-deployment gates

1. Authenticate to the intended AWS account.
2. Select a region and verify managed-agent platform availability.
3. List foundation models and verify model access; record the exact model ID returned by AWS.
4. Confirm required IAM permissions and configure the least-privilege execution role.
5. Configure Bedrock Guardrails and verify their attachment to the agent.
6. Deploy the backend with server-side credentials/role access only.
7. Deploy the frontend separately; configure CORS to the exact frontend origin.
8. Run the adversarial suite against the live endpoint and retain actual JSON results.
9. Capture a genuine screenshot of the managed agent running.

## Cost

No cost estimate is asserted here. Current AWS pricing depends on region, model, token usage, agent/runtime architecture, logging, and supporting services. Check the official AWS pricing pages immediately before provisioning. Set budgets/alerts where available and keep the MVP footprint minimal.

## Teardown

Before creating resources, maintain an inventory of every resource and dependency. The final deployment instructions must provide exact deletion steps for the resources actually created. Do not delete shared or pre-existing resources.
