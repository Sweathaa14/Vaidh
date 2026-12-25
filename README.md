# Vaidh — Legal Document Collaboration Platform

**A collaborative legal workspace for document drafting, review, version control, and AI-assisted suggestions.**

Vaidh is a legal document collaboration platform designed to help law firms manage case-related documents, collaborate across teams, track revisions, and review proposed changes through a structured workflow.

The platform focuses on making legal document workflows more organised, traceable, and permission-aware.

---

## Overview

Legal teams often work with multiple versions of agreements, supporting documents, comments, and client-specific information. Managing these independently can make it difficult to track changes, maintain consistency, and control access.

Vaidh brings these workflows into a unified workspace.

### Key Features

- **Workspace and Case Management:** Organise legal workspaces, folders, cases, and members.
- **Authentication and Permissions:** Manage user access and case-level permissions.
- **Document Management:** Create, access, and manage case-related legal documents.
- **Version Control:** Maintain document revisions and work with separate branches.
- **Branch and Merge Workflow:** Review proposed changes and manage document merges.
- **Comments and Collaboration:** Support discussion and collaboration around documents.
- **Approval Workflow:** Manage document review and approval states.
- **Source Document Management:** Maintain supporting source documents and their revisions.
- **AI-Assisted Suggestions:** Generate proposed document changes for user review.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js, React, TypeScript |
| Backend | Python, FastAPI |
| Database | SQLite |
| API Communication | REST APIs |
| Package Management | npm, pip |
| Version Control | Git, GitHub |

---

## Project Structure

```text
Vaidh/
│
├── backend/
│   ├── main.py
│   ├── auth.py
│   ├── database.py
│   ├── models.py
│   ├── permissions.py
│   ├── memberships.py
│   ├── documents.py
│   ├── revisions.py
│   ├── branches.py
│   ├── merges.py
│   ├── approvals.py
│   ├── comments.py
│   ├── collaboration.py
│   ├── source_documents.py
│   ├── ai_proposals.py
│   ├── audit.py
│   ├── search.py
│   ├── folders.py
│   ├── requirements.txt
│   └── source_files/
│
├── frontend/
│   ├── app/
│   ├── components/
│   ├── public/
│   ├── package.json
│   └── package-lock.json
│
├── project-data/
│   ├── sample_data/
│   │   ├── sources/
│   │   ├── ai_cases.json
│   │   ├── seed_data.json
│   │   └── source_manifest.json
│   └── seed_data.json
│
└── README.md
```

---

## Getting Started

### Prerequisites

- Python 3.10 or later
- Node.js and npm
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/Sweathaa14/Vaidh.git
cd Vaidh
```

### 2. Set Up the Backend

```bash
cd backend
```

Create and activate a virtual environment.

**Windows:**

```cmd
python -m venv .venv
.venv\Scripts\activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

Start the backend:

```bash
uvicorn main:app --reload
```

The API documentation is generally available at:

```text
http://127.0.0.1:8000/docs
```

### 3. Set Up the Frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the frontend at:

```text
http://localhost:3000
```

> **Configuration note:** Confirm any required environment variables, database initialisation, and seed-data commands against the current implementation before running the application in a fresh environment.

---

## Sample Project Data

The `project-data/sample_data/` directory contains the sample data and source documents used by the application.

It includes:

- Sample legal case data
- AI case configuration
- Source document manifest
- Acquisition agreement versions
- Commercial terms and supporting documents
- Additional case-related documents

These materials support the sample legal document workflows demonstrated by the project.

---

## Core Workflows

The platform is designed around the following workflows:

1. Authenticate and enter an authorised workspace.
2. Access case-specific documents according to user permissions.
3. Work with document revisions and branches.
4. Review proposed document changes.
5. Manage comments and approvals.
6. Generate AI-assisted suggestions and review them before applying changes.
7. Maintain traceability across document updates.

---

## Testing

Testing should cover both individual features and complete user workflows.

| Area | Suggested verification |
|---|---|
| Authentication | Login and session handling |
| Permissions | Access restrictions between users and cases |
| Documents | Document creation and retrieval |
| Revisions | Saving and retrieving document versions |
| Branches | Creating and switching branches |
| Merging | Previewing and resolving merge conflicts |
| Comments | Adding and retrieving comments |
| Approvals | Reviewing and recording approval states |
| AI Suggestions | Generating and reviewing proposals |
| Recovery | Verifying saved data after backend restart |

Only mark a workflow as successfully tested after verifying it in the running application.

---

## AI Assistance Disclosure

AI tools were used during development to support requirement analysis, implementation planning, debugging, code suggestions, and documentation.

Generated suggestions were reviewed and adapted during development. The final implementation, integration, and verification remain the developer's responsibility.

---

## Future Enhancements

Potential areas for further development include:

- Advanced legal document analysis and clause comparison
- Legal research with verifiable source citations
- More robust real-time collaboration and offline recovery
- Enhanced audit trails and enterprise-level access controls
- Multilingual legal document intelligence
- Contract lifecycle management
- Integration with calendars, email, and electronic signature platforms

---

## Author

**Sweathaa G.**

GitHub: [@Sweathaa14](https://github.com/Sweathaa14)

**Project Repository:** [Vaidh](https://github.com/Sweathaa14/Vaidh)
