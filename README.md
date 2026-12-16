Software Factory: AI-Assisted Software Development and Automated Testing

Candidate: Paila Jayasree
Project Repository: GitHub: Software Factory

1. Project Objective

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
