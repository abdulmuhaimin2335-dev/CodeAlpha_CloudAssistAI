# Security and privacy

CloudAssist is a public internship demonstration. Use fictional questions only. Do not enter names, contact details, order references, card details, passwords or one-time codes. The store and its contact address are fictional.

## Trust boundaries

- **Static delivery.** CloudFront redirects HTTP to HTTPS. The private S3 REST origin uses [Origin Access Control](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html). The bucket policy scopes distribution access to the site prefix and denies insecure transport. Private code packages stay outside that prefix.
- **Browser.** The site serves local assets. The response policy restricts scripts, fonts, images and styles to the same origin, and connections to the site and assigned API. HSTS, frame denial, nosniff, no-referrer and Permissions-Policy are configured. React renders message content as text. The API client omits credentials and rejects redirects. Browser configuration is public.
- **API.** Only health, chat and feedback routes are configured. Lambda grants are scoped to the API, account, stage and route. CORS restricts browser origins. Anyone can call these public routes directly. There is no account authentication or authorization to perform real commerce.
- **Runtime.** The service checks body size, content type, duplicate fields, structure and text length. The Lambda execution role grants receipt writes and log-stream writes on specific resources. It has no table scan or read grant. No model API key or runtime secret belongs in the frontend.

## Data and retention

The assistant processes the submitted question in memory. The application does not intentionally persist chat text, drafts, names or IP addresses. The visible conversation remains in page state until reset or reload. Platform services can still process request metadata. Application errors use bounded responses and the reference log group retains runtime reports for three days.

DynamoDB stores an opaque receipt, UTC day, decision kind, expiry and optional rating. Treat the receipt as a temporary bearer capability. Anyone with it could submit the first vote. A conditional update requires an existing, unexpired and unrated receipt. Expiry is enforced by the application after seven days. [DynamoDB TTL deletion is asynchronous](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html). Resetting chat does not delete the anonymous receipt.

## Residual risks

- One vote per receipt does not prevent someone from generating many receipts. Ratings are unsuitable for identity, payments or trusted analytics.
- The reference stage targets one request per second with burst two, and chat targets two per second with burst four. [API Gateway throttling is best effort](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-throttling.html). Logs, requests, data transfer and retained resources can incur charges. Neither budgets nor throttles guarantee a spending cap.
- Similar questions can map to the wrong policy. Never use a reply as evidence of a transaction, refund, support ticket or confirmed delivery.
- The repository tests and smoke results cover documented flows. They do not constitute a penetration test or exhaustive accessibility review.

## Responsible reporting

Use a private security advisory if the repository offers one. Otherwise request a private contact channel from the maintainer without disclosing the issue publicly. Include the affected component, expected behavior and a minimal reproduction using synthetic data. Exclude credentials, real receipts, account identifiers, screenshots of cloud consoles, raw logs and network exports. Do not run automated scans or load tests against the hosted demonstration.

Before sharing a fork, inspect the exact staged files and history. Keep environment files, account-specific infrastructure, private research data and deployment artifacts out of Git. Recheck dependencies and rotate any exposed secret at its source.
