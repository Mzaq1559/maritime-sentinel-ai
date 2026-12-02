# Amazon Bedrock AgentCore managed harness

This project targets the AgentCore managed harness. It does not use the legacy Bedrock Agents Classic action-group API.

- Harness configuration template: harness.json
- System prompt template: system-prompt.md
- Runtime client and inline tool handoff: backend/app/agent/agentcore_client.py
- Exactly four inline functions are configured.
- The backend passes only the four matching @tool_name selectors in allowedTools on every InvokeHarness call. This is mandatory because shell and file_operations are built-in defaults unless restricted.
- The backend executes inline tool calls through dispatch_tool, then validates the final model response against the collected sourced tool results.
- Harness memory is disabled in the MVP template.

The harness ARN is supplied at runtime with AGENTCORE_HARNESS_ARN. AWS credentials must use the standard AWS credential chain / IAM role. Never put access keys in the repository or frontend.

See docs/DEPLOYMENT.md for CLI setup, deployment, IAM boundaries, and invocation.
