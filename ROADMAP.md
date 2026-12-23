# Roadmap

One AI security engineering project, shipped by mid-February 2027. Labels: **Live** (public and running),
**Prototype** (runs locally), **Planned** (not built).

| Item | Status |
| --- | --- |
| Portfolio site and Ask Nitin | Live |
| PaymentOps Workbench | Prototype (synthetic data, mock AI) |
| AgentGuard, a policy gateway between AI agents and their tools (working name) | Planned |

| Milestone | Dates | Done when |
| --- | --- | --- |
| 1. Clean baseline | Dec 21 – Jan 3 | Privacy fix live; every eval miss explained; public claims match the code; scope written down |
| 2. AgentGuard core | Jan 4 – Jan 24 | Four PaymentOps tools go through the gateway, and calling PaymentOps directly is refused |
| 3. Prove it | Jan 25 – Feb 7 | Threat model; about 40 security cases plus 10 held out run in CI without an API key; misses published |
| 4. On the website | Feb 8 – Feb 21 | Project page and a six-scenario demo answered by the real service, inside the server's memory limit |

**If time runs short, cut in this order:** spend budgets (keep rate limits), the approval screen (keep the API), then
the article. Never cut default deny, approval binding, the direct-call check or the held-out cases.

**Known risks:** a Java service may not fit beside Ask Nitin on a 1 GB server, so memory is measured in Milestone 2;
PaymentOps is not deployed, so the demo must run without it; the weekly budget is 8–10 hours.

**Later:** an eval check that a quoted sentence really justifies a fit row's "match" or "partial", a live model in
PaymentOps, outbox and Kafka work, a shared eval framework, load tests.

Scope and reasons: [ADR 0001](docs/adr/0001-agentguard-scope.md).
