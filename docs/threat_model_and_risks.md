# Threat Model and Risk Register

## Accepted risks

| ID | Risk | Existing controls | Treatment and rationale | Review trigger |
|---|---|---|---|---|
| PT02 | Cross-account password spraying is not stopped by a shared or IP-based throttle. | Per-account lockout after repeated failures; failed attempts are audited. | **Accepted for the current local Flet build.** A global throttle blocked valid users after a burst, and the service has no trustworthy client IP for source-scoped throttling. | Reassess when login is exposed through a network service with a trustworthy source identity or a suitable rate-limiting layer. |
| PT10 | There is no configured maximum text length for member and plan fields. | Service-layer type checks; tested 100,000-character input is stored without crashing. | **Accepted for the current build.** No product maximum is currently specified, and the tested input was safely handled. | Reassess when product data limits are defined or inputs can cause measurable storage, memory, or responsiveness issues. |

These are accepted residual risks, not claims that the corresponding controls exist. See
[`test_and_pentest_report.md`](./test_and_pentest_report.md) for the test cases and evidence.
