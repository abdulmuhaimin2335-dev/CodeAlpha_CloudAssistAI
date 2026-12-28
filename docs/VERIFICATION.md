# Verification report

[Open the demo](https://d3csq5ju1qcpo0.cloudfront.net/) · [Model evaluation](EVALUATION.md) · [Security](../SECURITY.md)

## Live demonstration

The operator reported a successful deployment in Live mode with Lambda version 3. These observations come from one production smoke run and a manual walkthrough. Times below are HTTP client measurements. They do not measure the time from a visitor's click to a rendered reply.

| Operation | Expected | Observed | Elapsed |
| --- | ---: | ---: | ---: |
| GET health | 200 | 200 | 1,747 ms |
| POST whitespace-only chat | 400 | 400 | 928 ms |
| POST valid shipping question | 200 | 200 | 3,904 ms |
| POST first rating | 200 | 200 | 1,007 ms |
| POST repeated rating | 409 | 409 | 889 ms |

HTTPS redirection, anonymous S3 access denial, nine frontend file hashes, MIME and caching checks, security headers and CORS isolation passed in the reported run. The operator confirmed chatbot replies, feedback, clarification, fallback, mobile layout, reset and reload behavior. Detailed browser timings and accessibility checks were **not recorded in production**. No claims about uptime, concurrent load, production accessibility compliance or real-user engagement follow from this run.

## Why the runtime settings changed

The first release returned a gateway error for blank input. The handler initialized dependencies before rejecting invalid messages. Deferring that work removed the dependency calls from the invalid path. There is insufficient evidence to attribute the original gateway error to a single cause.

The next published version rejected invalid input in 2.11 ms. A valid request exhausted its 3,000 ms deadline with 60 MB of memory used. Five isolated local processes pointed to SDK startup as a significant cost. The production repair reused the same code with a larger CPU allocation through 256 MB memory, a 10-second Lambda timeout and a 15-second integration timeout.

| Version 3 private invocation | Handler | Reported initialization | Observed sum |
| --- | ---: | ---: | ---: |
| Valid question | 3,308.90 ms | 137.39 ms | 3,446.29 ms |
| Invalid question | 1.77 ms | Absent | 1.77 ms |

These were separate private invocations reported by the operator. The valid handler alone exceeded the earlier timeout. The browser aborts after 10 seconds, including network and request handling. Do not add these private timings to the public HTTP measurements.

## Repository checks

The public source copy was tested locally on Windows with Python 3.14, Node 24 and Edge 159.0.4402.78.

| Check | Evidence |
| --- | --- |
| Python | 55 tests passed across retrieval, policy boundaries, evaluation, HTTP handling, receipt storage, Lambda validation and infrastructure assertions |
| Frontend | Production build and 4 Node tests passed. The gzip-compressed JavaScript stayed within the 100 KiB test budget. |
| Browser | Eight layouts from 320×640 to 1920×1080 including 844×390 landscape. Chat and rating flows at widths 390 and 1440. Network interruption, timeout, reset during a request and manual retry passed. |
| Keyboard and layout | Focus wrapping, Escape and restoration passed at 360×800 and 390×844. Eleven launcher placement checks passed including simulated 100%, 200% and 400% zoom. |
| Automated accessibility | 18 local axe scans reported no violations under the selected rules. Screen-reader testing and a full accessibility audit are outstanding. |
| Model | Integrity check and grouped development reproduction passed. Independent human evaluation remains pending. |
| Release | Rebuilt the 35,700-byte Lambda package with the same SHA-256 as the deployed code. The public infrastructure reference passed offline assertions and cfn-lint 1.64.0 for Sydney. |
| Dependencies | npm audit reported zero known vulnerabilities at review time. This result is time-sensitive and covers the npm dependency tree only. |

The public suite omits tests for private deployment helpers and historical incident tooling. No live AWS tests run during local setup.

## Reproduce the browser checks

Follow the [local setup](../README.md#run-locally) first. Leave the loopback API and production preview running. With Microsoft Edge installed, open a third terminal at the repository root.

```sh
cd frontend
npm run qa
node tests/modal-launcher.mjs
```

The browser suite sends synthetic questions to loopback and writes screenshots under the ignored `frontend/test-results/` directory. The packaged images in [docs/images](images/) came from a local preview. Test ratings demonstrate that a vote can be submitted and deduplicated. They cannot measure whether customers were satisfied.

## Internship criteria

| CodeAlpha Task 4 objective | Implementation and evidence |
| --- | --- |
| Retrieval-based chatbot | [Ranking and decision logic](../cloudassist/model.py) and [policy renderer](../cloudassist/assistant.py) |
| Website responses | [Browser client](../frontend/src/api.js), public smoke timings above and retry/timeout coverage |
| Predefined commercial patterns | [550 examples](../cloudassist/data/training.json) across 22 intents for a fictional retailer |
| Website integration | [Responsive widget](../frontend/src/Chat.jsx), feedback, keyboard navigation and layout regression tests |
| Accuracy and engagement testing | [Grouped synthetic evaluation](EVALUATION.md), clarification, fallback and functional testing of the rating flow. No independent accuracy or engagement study has been completed. |
