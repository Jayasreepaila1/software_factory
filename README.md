# Ticket-to-tested-result software factory

A plain-text ticket is implemented by **GitHub Copilot Agent in VS Code**.
The dependency-free Python harness records the baseline, runs real regression
checks, validates acceptance-to-test evidence, and writes a result or blocker.
This is an **editor-agent-operated factory**, not an unattended LLM CLI.
`factory.py start` alone does not generate application code.

## Requirements and setup

- Python 3.10+ and Git on PATH. No pip packages, Docker, databases or cloud
  business services are required.
- VS Code with GitHub Copilot Agent access, using the reviewer's own account.
  No candidate account, token or API key is embedded in the repository.
- A trusted local checkout with terminal/file-edit approvals as appropriate.
  The local application and tests require no account or internet access.

Open the repository folder in VS Code. In a terminal at its root:

```powershell
python --version
git --version
python -m unittest discover -s tests -t . -v
python -m platform_app health
```

If your system calls Python `python3`, substitute that name in these examples.
On macOS/Linux use native path separators for the ticket file arguments.

## Local application usage

All commands below use synthetic data and local files only. Put the optional
`--data-dir` before the command to select a different stand-in directory.
The default is `local_data`, which is ignored by Git.

### Product catalog (local-file PIM stand-in)

Create and import a synthetic UTF-8 CSV, then list the persisted catalog:

```powershell
New-Item -ItemType Directory -Force local_data | Out-Null
@'
sku,name,voltage_v,power_w,lifecycle
SYN-PS24,Synthetic 24V supply,24,120,active
SYN-PS12,Synthetic 12V supply,12,60,new
'@ | Set-Content -Encoding utf8 -Path local_data\products.csv
python -m platform_app --data-dir local_data products import local_data\products.csv
python -m platform_app --data-dir local_data products list
```

The five headers are required exactly once, in any order. UTF-8 BOMs are
accepted. Field whitespace is trimmed; SKUs remain case-sensitive. SKU/name
must be nonempty, voltage/power finite and positive, and lifecycle one of
`new`, `active`, `end_of_life`. Every bad row is reported as JSON on stderr
with its physical starting line and reasons, including all duplicate-SKU rows.
Malformed CSV or any invalid row leaves `products.json` unchanged. Valid
imports atomically replace it; a header-only CSV explicitly clears it.
Listing a not-yet-created catalog returns an empty list; corrupt files are
errors, not empty catalogs. Successful commands print JSON to stdout; errors
return a nonzero exit code. This is not a connection to a real PIM.

### Quote requests (local fake CRM)

After importing the synthetic products above, submit and inspect a request:

```powershell
$quote = python -m platform_app --data-dir local_data quotes submit `
  --company "Synthetic Controls" --email buyer@example.test --country DE `
  --sku SYN-PS24 --quantity 2 --consent --idempotency-key demo-quote-001 |
  ConvertFrom-Json
$quote
python -m platform_app --data-dir local_data quotes inspect $quote.request.id
python -m platform_app --data-dir local_data quotes list
```

Accepted requests require a nonempty company, a conventional ASCII contact
address ending in `.test`, an assigned two-letter ISO 3166-1 country code,
a SKU in the local catalog, a positive integer quantity, and explicit
`--consent`. No email is sent. DE/AT/CH route to `DACH`, US/CA to
`North America`, and other accepted countries to `Global`. Requests and their
IDs/teams persist in `quotes.json`; no external CRM is contacted.

Company/email/SKU/key whitespace is trimmed, emails lowercased, and countries
uppercased. SKU and key case remain significant. Retrying the same normalized
payload with the same key returns the original request with `created: false`,
even if its product is later removed. Changing the payload for that key
returns a JSON `idempotency_conflict` error and exit code 3 without a write.
Keys are optional, but cannot be blank; without one, each submission is new.
Invalid intake, unknown IDs, and corrupt storage return nonzero errors.
Argument syntax errors use argparse's standard stderr diagnostics.
These file-based stand-ins assume one local writer at a time.

### Released documents and stable QR URLs (local document-service stand-in)

Create a synthetic UTF-8 document **inside** the document storage directory,
then register its released version. Registration does not copy outside files:

```powershell
New-Item -ItemType Directory -Force local_data\documents | Out-Null
"Synthetic equipment manual, English release 1." |
  Set-Content -Encoding utf8 -Path local_data\documents\manual-en-v1.txt
python -m platform_app --data-dir local_data documents register `
  --sku SYN-PS24 --type manual --language en --version 1 `
  --file local_data\documents\manual-en-v1.txt
$document = python -m platform_app --data-dir local_data documents resolve `
  --sku SYN-PS24 --type manual --language de | ConvertFrom-Json
$document
$qrUrl = $document.url
python -m platform_app --data-dir local_data documents resolve $qrUrl
```

The version-independent URL is
`http://127.0.0.1:8000/documents/SYN-PS24/manual/de`. Its requested language
stays `de` even when resolution returns an English release with
`fallback: true`. Register a newer English release, then reuse **the same URL**:

```powershell
"Synthetic equipment manual, English release 2." |
  Set-Content -Encoding utf8 -Path local_data\documents\manual-en-v2.txt
python -m platform_app --data-dir local_data documents register `
  --sku SYN-PS24 --type manual --language en --version 2 `
  --file local_data\documents\manual-en-v2.txt
python -m platform_app --data-dir local_data documents resolve $qrUrl
```

To make the URL serve the actual text, run this command in another local
terminal and open `$qrUrl` in a browser. Stop the server with Ctrl+C:

```powershell
python -m platform_app --data-dir local_data documents serve
```

The server binds only `127.0.0.1`; this is not an external document service.
Responses include `Content-Language`, `X-Document-Version`,
`X-Requested-Language`, and explicit `X-Language-Fallback: true/false` headers.
Responses disable caching so a subsequent release is not hidden by a stale QR
response or an earlier not-found result.
For another fixed port, put `--port 8123` immediately after `documents` on
register/resolve/serve commands. Keep the port and data directory stable for
printed QR URLs; URL-based CLI resolution reads the registry without fetching
the URL or requiring the server.

Versions must be positive integers, unique per SKU/type/language; all registered
versions are released, with no draft workflow. Highest requested-language
version wins even over a newer English version. Only if that language has none
does the highest `en` release win. If neither exists, CLI resolution returns
`document_not_found` (exit 4), and HTTP returns 404. A missing selected file is
also an explicit error, never a silent downgrade to an older release.

Files must remain within `local_data\documents` (or the selected data
directory's `documents` subdirectory), including after symlink resolution.
Missing files, directories, invalid UTF-8, duplicate versions, and escaping
paths cannot be registered. Keep released files available and unchanged.
The registry is `documents.json` and is atomically replaced on registration.
SKU/type case is significant; URL components are escaped. Languages are
case-normalized two/three-letter codes with optional hyphenated subtags such
as `de-CH`. Standalone dot segments and control characters are rejected.
Document links remain independent of current catalog membership.

## Give the factory a ticket

In a new Copilot **Agent** chat, type `/factory` followed by the plain-text
ticket or attach its `.txt` file. Workspace skill discovery supports the
factory skill. A `.github/prompts/factory.prompt.md` compatibility entry is also
provided as `/factory-legacy` for VS Code's Local prompt-file harness.

Example:

```text
/factory Process tickets/01-product-data.txt
```

If `/factory` is not discovered by your VS Code version/harness, use this
equivalent explicit instruction in Agent mode:

```text
Read .github/skills/factory/SKILL.md and execute its complete workflow
for the attached plain-text ticket. Edit the repository and run the commands;
do not just give me a plan.
```

Approve legitimate local terminal actions when VS Code requests permission.
Do not bypass a trust, account or permission prompt. Start each ticket from a
clean Git state; evidence from the previous ticket is committed before the next.
The three example features must accumulate in the SAME repository.
For a new unseen ticket, use a fresh filename rather than rerunning an example
whose requested feature has already been implemented.

## Inside the factory

```text
Plain-text ticket
  -> Copilot reads current code and constraints
  -> Python captures Git baseline and executes current tests
  -> Agent writes explicit assumptions + acceptance plan
  -> Agent implements code and meaningful new tests
  -> Python executes all tests; agent repairs failures (bounded retries)
  -> Python reruns verification and validates acceptance evidence
  -> Immutable run report + patch + logs; commit; next ticket
```

Manual harness commands (the Agent normally runs these):

```powershell
python factory.py start --ticket tickets\01-product-data.txt
python factory.py plan --run RUN_ID
python factory.py verify --run RUN_ID
python factory.py finish --run RUN_ID --status passed
```

The agent writes `plan.json` and `result.json` in `runs\RUN_ID` using the schemas
in the factory skill. A passed run requires a green nonempty baseline and final
suite, preservation of earlier passing test IDs, at least one new passing
regression test, and real passing test IDs for EVERY planned acceptance criterion.
Finalization reruns checks instead of trusting an old green log.

For a blocker or exhausted repair budget:

```powershell
python factory.py finish --run RUN_ID --status blocked --reason "Missing source document" --needs "A synthetic local datasheet"
python factory.py finish --run RUN_ID --status failed --reason "Regression still fails" --needs "Resolve the failing case recorded in checks"
```

No blocker is reported as a tested success. Baseline failures and command errors
are surfaced explicitly. There is only one active run at a time.

## Evidence and usage

Each `runs\RUN_ID` retains:

- The original ticket, starting commit and source hashes.
- The acceptance plan, engineering assumptions and declared local stand-ins.
- Baseline/verification/final test output, exit codes, test IDs and timings.
- Acceptance-to-test mapping, a change patch and changed-file hashes.
- `report.json` and `REPORT.md`, including elapsed wall time and open items.

**Cost limitation:** editor Copilot does not expose provider billing/token
telemetry to this Python harness. Reports give a reproducible approximate
saved-text token proxy (`ceil(retained characters / 4)`), never an invented
dollar price or a claim of measured model usage. Unretained context, reasoning,
caching, retries and tool traffic are excluded. This is not a billing estimate.
Elapsed time includes any pauses between commands.

## Decisions and boundaries

- Python standard library: portable, no paid runtime dependencies, quick setup.
- A small local reference app starts with `health`; tickets add real behavior.
  There is no ticket-name lookup or canned code generator.
- File-based local stand-ins replace PIM, CRM and document services.
- The coding agent can reason about all ten areas. Missing real integrations
  are simulated explicitly; essential unsupported requirements get blockers.
- Plans and test mappings make claims inspectable, not infallible. Tests written
  by an agent are not an independent review.
- This is NOT a security sandbox. Repository instructions constrain the agent;
  reviewer-controlled workspace trust, terminal approvals and OS isolation
  remain important. Test timeouts are not a general process/network sandbox.
- No automatic push, deployment, outgoing mail or payment. Only synthetic data.
- Business-ticket runs may not alter factory controls to weaken their gates.

## Submission

Provide this repository with its complete `.git` history, or a ZIP that includes
`.git`. Do not submit `local_data`, `.factory`, credentials or editor account data.
Inspect the per-run reports and `git log --oneline` to follow the sequential
demonstrations. Setup uses the reviewer's own Copilot access; local replay of
the application and checks is free of business-service accounts.
