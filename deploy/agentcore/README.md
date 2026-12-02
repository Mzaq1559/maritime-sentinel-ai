# Amazon Bedrock AgentCore managed harness

This project targets the GA AgentCore managed harness. It does not use the legacy Bedrock Agents Classic action-group API.

- Harness configuration template: `harness.yaml`
- Runtime client and inline tool handoff: `backend/app/agent/agentcore_client.py`
- Exactly four inline functions are exposed.
- `allowedTools` lists only those four `@tool_name` selectors. No shell, browser, filesystem, code interpreter, Gateway, or arbitrary MCP tools are enabled.
- The backend executes inline tool calls through `dispatch_tool`, then validates the final model response against the collected sourced tool results.

The harness ARN is supplied at runtime with `AGENTCORE_HARNESS_ARN`. AWS credentials must use the standard AWS credential chain / IAM role. Never put access keys in the repository or frontend.

See `docs/DEPLOYMENT.md` for CLI setup, deployment, IAM boundaries, and invocation.
