# CloudAssist AI

**CodeAlpha Cloud Computing Internship · Task 4 · Making a Chatbot**

[Open the live Foldwell demo](https://d3csq5ju1qcpo0.cloudfront.net/) · [Submission brief (PDF)](docs/Submission.pdf) · [Verification](docs/VERIFICATION.md) · [Security](SECURITY.md)

CloudAssist answers questions about delivery, returns and payments for Foldwell, a fictional Indian bag store. A React widget sends each question to a Python retrieval engine on AWS Lambda. The engine chooses from reviewed policy answers, asks for clarification or declines an unsupported question. It runs without an external AI service.

[![Foldwell help centre with CloudAssist showing the shipping fee and free shipping threshold](docs/images/chat-1440.png)](https://d3csq5ju1qcpo0.cloudfront.net/)

## Try the three decision paths

Open **Ask CloudAssist** and send one message at a time. Use fictional questions only. The demo has no customer accounts or live order access.

| Message | Expected behavior |
| --- | --- |
| How much is shipping? | Standard shipping is ₹79 below ₹1,500 and free from ₹1,500. |
| My parcel | Ask the visitor to identify one issue before giving advice. |
| Where is my food delivery? | Explain the scope of the bag store's support service. |

Rate a reply once. A conditional database update protects the receipt against a second vote. Minimize the widget to keep the conversation on this page, or reset it to clear the transcript and draft. [Mobile preview](docs/images/chat-390.png)

## Architecture

```mermaid
flowchart LR
    UI["Browser · React"]
    UI -->|HTTPS| CF["CloudFront"]
    CF -->|Signed origin request| S3["Private S3 · site files"]
    UI -->|JSON over HTTPS| API["HTTP API Gateway"]
    API -->|Payload v2.0| FN["Lambda · Python 3.14"]
    FN --> NLP["In-process retrieval · 22 intents"]
    FN -->|Receipt and vote| DB["DynamoDB · 7-day TTL"]
    FN -->|Runtime reports| LOG["CloudWatch Logs"]
```

The browser fetches the static site through CloudFront and calls the API directly. Model inference reads packaged data. A database failure can disable voting while a policy answer still reaches the visitor. [Request lifecycle and API](docs/ARCHITECTURE.md) · [Independent AWS setup](docs/DEPLOYMENT.md)

## Run locally

Use Python 3.14, Node.js 24 and npm. Start from the repository root in two terminals. The local path uses an in-memory receipt store and a loopback proxy. No AWS account, key or Python package installation is required.

**Terminal 1 · Python service**

```sh
python -B -m backend.local
```

**Terminal 2 · React production preview**

```sh
cd frontend
npm ci --ignore-scripts
npm run build
npm test
npm run preview
```

On Windows PowerShell use `npm.cmd` if execution policy blocks `npm.ps1`. Open [127.0.0.1:5173](http://127.0.0.1:5173/) in a browser. Leave `VITE_API_ORIGIN` unset for local use. Stop both processes with Ctrl+C. For editing, run `npm run dev` in place of preview.

**Tests and frozen study** · From the repository root in a separate terminal

```sh
python -B -m unittest discover -s tests
python -B -m evaluation.datasets
python -B -m evaluation.evaluate
python -B -m backend.package
```

The evaluator verifies file hashes and rescores development examples using fixed thresholds. The [evaluation guide](docs/EVALUATION.md) reproduces the grouped results below. [Browser test commands](docs/VERIFICATION.md#reproduce-the-browser-checks) require Microsoft Edge.

## Results and limitations

| Evidence | Observation |
| --- | --- |
| Production smoke | Health 200, invalid chat 400, valid chat 200, first vote 200, duplicate vote 409 |
| Production timing | The valid chat took 3,904 ms in one smoke run. Detailed production browser timings were not captured. |
| Synthetic development | 135 of 176 supported questions routed correctly (76.70%). 87 of 96 negative cases avoided an unsupported answer (90.63%). |
| Independent evaluation | Human-authored acceptance testing is pending. The 90% intent accuracy target was missed. |

The assistant can still select the wrong policy. The project verifies feedback collection and duplicate prevention. No customer satisfaction or engagement improvement has been established.

## Source guide

| Area | Start here |
| --- | --- |
| React widget, focus and retry behavior | [Chat.jsx](frontend/src/Chat.jsx) · [API client](frontend/src/api.js) |
| Retrieval and policy rules | [Model](cloudassist/model.py) · [Training examples](cloudassist/data/training.json) · [Policies](cloudassist/data/policies.json) |
| Shared API and storage | [Service](backend/api.py) · [Lambda adapter](backend/lambda_handler.py) · [Stores](backend/storage.py) |
| Experiments | [Frozen manifest](evaluation/v3_final_lock.json) · [Study](evaluation/results/v3_final_study.json) · [Confusion matrix](evaluation/results/v3_matrix.csv) |
| Verification and hosting | [Python tests](tests/) · [Frontend tests](frontend/tests/) · [CloudFormation reference](infra/foldwell.json) |

DM Sans is bundled locally under its [SIL Open Font License](frontend/public/DM-Sans-LICENSE.txt). Foldwell is a fictional demonstration brand.
