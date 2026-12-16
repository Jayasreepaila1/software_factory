

1. Project Objective
=======
# Software Factory

Software Factory is a local Python application with an AI-assisted workflow for
adding features from plain-text tickets. The application already imports product
data, records synthetic quote requests, and serves released product documents.
Use it to try these workflows locally, or use Copilot Agent to implement a new
requirement with tests and a saved result.

**Local and synthetic only:** use made-up business data and `.test` email
addresses. No mail is sent and no real PIM, CRM, ERP or payment service is contacted.

## What can I use today?

| Feature | Use case |
|---|---|
| Product catalog | Validate a CSV and store/list a local product catalog. |
| Quote requests | Record a consented request for a known SKU and route it to a team. |
| Released documents | Keep one URL for the latest manual in a requested language, with English fallback. |
| AI-assisted factory | Turn a new ticket into code, executed checks and an auditable report. |

The first three features work **without Copilot or a running server**. Only
opening document URLs in a browser needs the optional document HTTP server.
7cda07b (Initial Commit)

The objective of this project is to build an AI-assisted software development workflow that converts plain-text business requirements into implemented, tested, and documented application features.


The solution uses GitHub Copilot Agent for development and Python for automated testing, validation, and reporting.

2. How the Solution Works

The workflow consists of seven stages:

Ticket Submission: A business requirement is provided as a text file.
Requirement Analysis: GitHub Copilot Agent analyzes the requirement and existing code.
Baseline Validation: Python executes existing tests before changes begin.
Code Implementation: GitHub Copilot Agent develops the requested functionality.
Automated Testing: New and existing test cases are executed.
Verification: The factory validates acceptance criteria against passing test evidence.
Reporting: A final report records the implementation, test results, changes, and execution status.

The process is supervised through VS Code rather than running as a fully autonomous service.

3. Implemented Features
Feature	Description
Product Catalog	Imports and validates product information from CSV files
Quote Management	Processes customer quotation requests with regional routing and duplicate prevention
Document Management	Manages released documents, versions, language fallback, and stable URLs
Automated Testing	Executes baseline and regression tests
Acceptance Validation	Maps ticket requirements to passing test cases
Execution Reporting	Generates reports containing results, code changes, and execution details
4. Technology Stack
Programming Language: Python 3.10+
AI Development Assistant: GitHub Copilot Agent
Development Environment: Visual Studio Code
Version Control: Git and GitHub
Testing Framework: Python unittest
Data Storage: Local JSON and CSV files
Automation: Python-based factory workflow

The application does not require cloud infrastructure, databases, Docker, or external business services.

5. Installation and Execution
Step 1: Clone the repository
git clone https://github.com/Jayasreepaila1/software_factory.git
cd software_factory
Step 2: Verify prerequisites
python --version
git --version
Step 3: Run automated tests
python -m unittest discover -s tests -t . -v
Step 4: Check application health
python -m platform_app health
Step 5: Execute a development ticket

Open the repository in VS Code with GitHub Copilot Agent enabled.

Enter:

/factory Process tickets/01-product-data.txt

The agent follows the factory workflow to analyze the requirement, implement changes, execute tests, and generate evidence.

For a new requirement, create a new ticket file and use its path instead.

6. Testing and Validation

The solution includes several quality checks:

Existing tests must pass before implementation.
Previously passing tests must continue to pass.
New functionality must include passing regression tests.
Every planned acceptance criterion must have corresponding passing test evidence.
Final verification must succeed before a ticket can be marked as passed.

Execution outcomes are classified as:

Passed: Verification requirements satisfied.
Failed: Tests or verification unsuccessful.
Blocked: Required information or resources unavailable.
7. Evidence and Reports

Each execution generates records under:

runs/RUN_ID/

Important report files include:

plan.json
result.json
report.json
REPORT.md
 

The execution evidence also includes:

Original ticket
Git baseline
Implementation assumptions
Test execution logs
Acceptance criteria mapping
Code changes
Execution time
Final status

These records allow interview evaluators to review the development process and verify the reported results.

8. Key Design Decisions

AI-assisted development: GitHub Copilot Agent performs implementation work under user supervision.

Automated verification: Python independently executes the configured checks and validates test evidence.

Local business simulations: JSON files simulate product, customer, and document services without requiring external systems.

Traceability: Each ticket has its own implementation plan, test evidence, and execution report.

Controlled execution: The factory does not automatically deploy applications, push changes, or access production business systems.

9. Project Limitations
GitHub Copilot Agent access is required for AI-assisted development.
Human supervision and appropriate permissions are required.
Business integrations are simulated locally.
Automated tests do not replace independent code review.
Actual Copilot token consumption and billing costs are not available to the Python harness.
10. Conclusion

This project demonstrates a structured approach to AI-assisted software development.

By combining GitHub Copilot Agent with Python-based testing and verification, the solution supports development from initial business requirements through implementation, regression testing, and final reporting.

The primary outcome is a repeatable, traceable, and test-driven software development workflow that can be reviewed using the repository history and generated execution evidence.
=======
- **Python 3.10+** for the application; **Git** for the factory and test suite.
  Both commands must be available in your terminal.
- No pip packages, Docker, database server, business-service account or API keys.
- **Only for new tickets:** an editor with GitHub Copilot Agent access, such as
  VS Code, signed in with your own account. The Python runner is not an AI model.

Obtain the repository from the location shared with you, or extract the provided
full-history ZIP. Keep its hidden `.git` directory for the factory and Git history.
Open that folder in your editor and open a **PowerShell terminal at the project
root**, where `factory.py`, `platform_app` and `tests` are located.
If navigating manually, replace the example folder below with your actual path:

```powershell
Set-Location 'C:\path\to\software-factory'
python --version
git --version
python -m platform_app health
python -m platform_app --help
```

Health prints `{"status": "ok", "integrations": "local-only"}`. Help lists
`health`, `products`, `quotes` and `documents`; add `--help` to a subcommand
for its options, for example `python -m platform_app quotes submit --help`.
There is no installation/build step or remote service to connect to.

These examples use Windows PowerShell. If your Python command is `python3`,
substitute it for `python`. On macOS/Linux, also adapt the shell commands and paths.

## Quick start: products to quote to document

Run steps 1-3 in one terminal; they share `$data` and use synthetic data only.
The demo directory is separate from the default catalog. **If it already exists,
choose an unused `$data` path** and use that same path in step 4.

### 1. Import two products

```powershell
$data = '.\local_data\readme-demo'
if (Test-Path $data) { throw 'Demo folder exists. Choose an unused $data path first.' }
New-Item -ItemType Directory -Force -Path "$data\documents" | Out-Null
@'
sku,name,voltage_v,power_w,lifecycle
SYN-PS24,Synthetic 24V supply,24,120,active
SYN-PS12,Synthetic 12V supply,12,60,new
'@ | Set-Content -Encoding utf8 -Path "$data\products.csv"
python -m platform_app --data-dir "$data" products import "$data\products.csv"
python -m platform_app --data-dir "$data" products list
```

The import prints `"imported": 2`; the list contains `SYN-PS24` and `SYN-PS12`.
A successful import **replaces the whole catalog in the selected directory**;
it does not merge products. Invalid imports leave the existing catalog unchanged.

### 2. Submit and inspect a quote

```powershell
$quote = python -m platform_app --data-dir "$data" quotes submit `
  --company 'Synthetic Controls' --email buyer@example.test --country DE `
  --sku SYN-PS24 --quantity 2 --consent --idempotency-key readme-quote-001 |
  ConvertFrom-Json
$quote | ConvertTo-Json -Depth 4
python -m platform_app --data-dir "$data" quotes inspect $quote.request.id
python -m platform_app --data-dir "$data" quotes list
```

The first submission has `"created": true`, a generated `QR-...` request ID and
`"team": "DACH"`. Inspection returns that saved request. Repeating the same
submission returns the same ID with `"created": false`, not a duplicate.

### 3. Register and resolve a released document

The file must already be **inside the selected data directory's `documents`
subdirectory**. Registration records its path; it does not copy an outside file.

```powershell
'Synthetic equipment manual, English release 1.' |
  Set-Content -Encoding utf8 -Path "$data\documents\manual-en-v1.txt"
python -m platform_app --data-dir "$data" documents --port 8000 register `
  --sku SYN-PS24 --type manual --language en --version 1 `
  --file "$data\documents\manual-en-v1.txt"
python -m platform_app --data-dir "$data" documents --port 8000 resolve `
  --sku SYN-PS24 --type manual --language de
```

Registration returns an English document URL. Resolution requests German and
returns `http://127.0.0.1:8000/documents/SYN-PS24/manual/de`, with
`"requested_language": "de"`, `"fallback": true`, and an English version 1 document.
This command reads local storage; it does not fetch the URL or need a server.

### 4. Open the document in a browser

Open a **second PowerShell terminal at the same project root** and run:

```powershell
python -m platform_app --data-dir .\local_data\readme-demo documents --port 8000 serve
```

Use your chosen data directory if you changed it in step 1. Leave this command
running; it prints `"base_url": "http://127.0.0.1:8000"`.
Open **http://127.0.0.1:8000/documents/SYN-PS24/manual/de** in a local browser.
The page displays `Synthetic equipment manual, English release 1.`
Stop the server with **Ctrl+C** in that second terminal.

`127.0.0.1` is loopback: the URL works only on the **same computer**, not from a
phone or another machine. HTTP serves documents only, not a dashboard or a
product/quote API. All other commands run independently of this server.

### 5. Release a newer version without changing the URL

Back in the first terminal, create a new file and register version 2:

```powershell
'Synthetic equipment manual, English release 2.' |
  Set-Content -Encoding utf8 -Path "$data\documents\manual-en-v2.txt"
python -m platform_app --data-dir "$data" documents --port 8000 register `
  --sku SYN-PS24 --type manual --language en --version 2 `
  --file "$data\documents\manual-en-v2.txt"
python -m platform_app --data-dir "$data" documents --port 8000 resolve `
  http://127.0.0.1:8000/documents/SYN-PS24/manual/de
```

The same German URL now resolves to English version 2. To see it in the browser,
keep or restart the step 4 server and refresh the same URL. No URL version change
is needed. Versions are unique per SKU/type/language: rerunning registration of
version 1 or 2 is an error. Use a new version/file or a fresh demo directory;
keep previously released files available and unchanged.

## Practical rules

**Command options and storage.** Put `--data-dir` **before** `products`, `quotes`
or `documents`. Its default is `.\local_data`; the demo explicitly uses a
subdirectory. Keep it consistent across commands or you select different data.
Put document `--port` **immediately after `documents`**, as above. If using another
port, use it for register/resolve/serve and in the browser URL.

**Products.** UTF-8 CSV headers must be exactly `sku,name,voltage_v,power_w,lifecycle`
(any order). SKU/name must be nonempty, voltage/power finite and positive, and
lifecycle `new`, `active` or `end_of_life`. SKUs are case-sensitive and must be
unique. Validation reports row numbers and reasons. Catalog replacement is atomic;
a header-only import clears the catalog, so do not import one accidentally.

**Quotes.** Supply a company, valid `.test` email, assigned two-letter country
code, exact catalog SKU, positive integer quantity and `--consent`.
DE/AT/CH route to `DACH`, US/CA to `North America`, other accepted countries to
`Global`. The optional idempotency key identifies one normalized payload:
surrounding text whitespace is trimmed, email lowercased and country uppercased.
The same key/payload returns the original request, even after catalog removal;
a changed payload returns `idempotency_conflict` (exit 3). Without a key, every
submission creates a new request. No quote is emailed or sent to a real CRM.

**Documents.** Only released UTF-8 text files are supported, not PDFs or a draft
approval workflow. Versions are positive integers. Resolution selects the highest
version for the requested language; only if none exists does it select the highest
English (`en`) version. No matching/English release or a missing selected file is
an explicit error, not a silent older-version substitution. HTTP responses include
the selected language/version and fallback headers and disable caching.
Registration does not require the SKU to exist in the product catalog.
These are stable URLs suitable as QR targets, **not generated QR images**.

## Run the tests

From the project root, with Python and Git available:

```powershell
python -m unittest discover -s tests -t . -v
```

A successful suite ends with `OK`. Tests cover application behavior and factory
evidence checks using temporary local data; no business-service account is needed.

## Implement a NEW ticket with Copilot Agent

The factory is **editor-operated, not an unattended generator**. To add a new
feature, open the repository in your editor's **Agent mode** and give this chat
instruction with your new ticket file (or attach the original plain-text ticket):

```text
Read AGENTS.md and .github\skills\factory\SKILL.md.
Process this NEW ticket: tickets\my-new-ticket.txt.
Execute the complete workflow: edit the application, add regression tests,
run the checks, and save the actual result or a specific blocker.
```

Start from a **clean Git baseline** (`git status --short` has no output).
Review/commit your own pending work first; never discard it. Preserve the original
ticket verbatim. For free-text input, the workflow saves a new `.txt` ticket and
commits intake before recording the baseline.
Use a new requirement, not an already-implemented example ticket.
If your editor discovers `/factory`, it is an optional shortcut; availability
depends on the editor. The explicit instruction above does not rely on it.
Respect workspace trust, sign-in and terminal/file-edit approvals.

Copilot reads the current code, records assumptions and local stand-ins, implements
the change, and runs the harness's `start`, `plan`, `verify` and `finish` commands.
**`python factory.py start` alone does not implement a ticket.** It records intake
and executes baseline tests; the Agent supplies the code and test changes.
See the [factory workflow](.github/skills/factory/SKILL.md) for the exact commands
and evidence schemas, or `python factory.py --help` for command help.

The report status is `passed`, `blocked` or `failed`. Passing requires actual
baseline/final checks, preserved earlier passing tests, and an acceptance-to-test
mapping containing a new passing regression test. Essential missing inputs are
reported as blockers with the reason and exact prerequisite, never as success.
Each ticket ends in a small local commit including its evidence; nothing is pushed.

## Files and saved results

| Path | Purpose |
|---|---|
| [platform_app](platform_app) | Existing local application and CLI. |
| [tests](tests) | Standard-library regression tests. |
| [factory.py](factory.py) | Records work, runs checks and validates evidence; not an LLM. |
| [tickets](tickets) | Plain-text requirements, including the example tickets. |
| [runs](runs) | Per-run ticket, plan/result JSON, check logs, patch and `REPORT.md`/`report.json`. |
| `local_data\` | Git-ignored default storage: `products.json`, `quotes.json`, `documents.json`, and `documents\` files. |

Reports include elapsed wall time and open items. Their saved-text token proxy is
**not measured provider usage or a billing estimate**; no dollar cost is claimed.
The local JSON stores assume one writer at a time. Back up data you need to keep.

## Troubleshooting and limits

| Symptom | Check |
|---|---|
| `python` not found / `No module named platform_app` | Install Python 3.10+ on PATH; open a terminal at the project root. Try `python3` if appropriate. |
| Empty catalog, unknown SKU or missing document | Use the same `--data-dir` throughout; import the exact, case-sensitive SKU before submitting a quote. |
| Quote rejected | Use `.test` contact data, `--consent`, a positive integer quantity and a valid two-letter country. |
| Document registration rejected | Use a UTF-8 file inside the selected `documents\` directory and a previously unused positive version. |
| Browser cannot connect | Run the step 4 server with the same data directory; use the literal document URL, not just the server root. |
| Port 8000 is occupied | Choose another port, e.g. `documents --port 8123 serve`; match the port on register/resolve and in the URL. |
| Factory reports dirty Git state or missing history | Review pending files and use a real checkout or full-history ZIP retaining `.git`; do not reset someone else's work. |

Successful CLI commands print JSON; application errors go to stderr with nonzero
exit codes (2 for invalid input/storage, 3 for quote conflicts, 4 for missing
documents). Argument syntax errors print standard command help diagnostics.
There is no public hosting, web dashboard, real business-system integration,
deployment, outgoing email or payment processing. Repository instructions are
not a security sandbox; use your normal local workspace and approval safeguards.
>>>>>>> 7cda07b (Initial Commit)
