# ADR 0001: AgentGuard scope

- Status: Proposed (2026-12-21). Nothing here is built yet.
- "AgentGuard" is a working name; the name check is the first task of Milestone 2.

## Context

An AI agent that can call tools can be talked into calling the wrong one. Instructions inside a prompt are advice to
the model, not a control: injected text can override them. PaymentOps Workbench shows the gap today. It takes
`tenantId` from the caller and uses one hard-coded identity as both author and reviewer, and its README says so.

## Decision

Build one Java 21 / Spring Boot service that sits between an agent and its tools. For each requested action it returns
ALLOW, DENY or NEEDS_APPROVAL with a reason, and writes an audit record. Policy decisions are plain code over
versioned policy files. No LLM takes part in a decision.

It covers four PaymentOps tools: `read_case` (own tenant only), `draft_review` (valid evidence IDs only),
`approve_review` (needs a human) and `issue_refund` (always denied, never implemented).

### Where the rule is enforced

| Option | For | Against |
| --- | --- | --- |
| A. Policy library inside PaymentOps | No network hop, one deployment | Each tool owner must adopt it; policy, approvals and audit are spread across apps |
| **B. Separate gateway, and PaymentOps verifies its decision (chosen)** | One place for identity, policy, approvals and audit; can be tested and shown on its own | Extra hop and a new outage mode; needs a signed decision |

A gateway alone can be skipped by calling PaymentOps directly. So ALLOW returns a short-lived, single-use signed permit
bound to the agent, tenant, tool and a hash of the arguments, and PaymentOps refuses any protected call without a
valid one.

### Rules that follow

- Identity, tenant and role come from a signed, short-lived credential, never from the request body.
- Default deny. A missing policy, invalid input, timeout or failed audit write means DENY.
- An approval covers one exact action and its arguments, works once and expires. An agent cannot approve its own request.

## Out of scope

Real payments or real data, detecting prompt injection in text, judging whether an allowed action is wise, user login
and SSO, Kafka, more services, and any compliance claim.

## Consequences

- If AgentGuard is down, agents stop. That is the intended trade: safe rather than available.
- The hash-chained audit log shows edits made after the fact. It does not stop someone who controls the whole
  database from rewriting the entire chain, unless the latest hash is also kept somewhere else.
- The live server has 1 GB of RAM (909 MB usable, about 400 MB available when last measured), and a JVM is the main
  risk. Memory is measured during Milestone 2, not left until the Milestone 4 deploy.

## Revisit when

A second application needs the gateway, or the extra hop's measured p95 latency is unacceptable.
