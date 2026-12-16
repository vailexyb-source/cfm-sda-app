# CFM App — Documentation

Church Financial, Asset & Membership Management System for the Seventh-day Adventist Church, Mikongeni.

| # | Document | Contents |
|---|---|---|
| 1 | [Business Requirements Specification](01-BRS.md) | Current (Excel/paper) process, workbook defects found, roles, numbered business requirements, business rules, NFRs, open questions |
| 2 | [System Design](02-System-Design.md) | Architecture, backend modules, API endpoint catalog, allocation engine, state machines, report logic, frontend screens, deployment, testing, phases |
| 3 | [Security](03-Security.md) | Threat model, authentication, RBAC permission matrix, separation of duties, privacy (PDPA 2022), OWASP controls, audit, backups, incident response |
| 4 | [Database Design](04-Database-Design.md) | ERDs, full MariaDB DDL, reporting views, seed data from the workbook, integrity rules, backup, Excel migration plan |
| 5 | [Technology Stack](05-Technology-Stack.md) | React + Tailwind, FastAPI, MariaDB and supporting libraries, with reasons; dev and production environments |
| 6 | [Deployment and Installation Guide](06-Deployment.md) | Native installation on Ubuntu with systemd (no Docker): server layout, first install, releases and rollback, services, backups and restore, monitoring |
| — | [Project Status and Tracking](PROJECT-STATUS.md) | Progress by step, test status, open decisions, known gaps, design changes made during build |

## Source material
- `HAZINA - ORIGINAL.xlsx`, `HAZINA - ORIGINAL COPY.xlsx`: the current manual treasury workbook (weekly receipts, monthly Conference report, expenditure, YTD vs budget, annual budget). **Not in the repository**: they hold real givers' names and amounts (PDPA 2022). They are kept on the developer's PC outside the repository (`cfm-private/`), and `.gitignore` refuses any workbook.
- `Fomu ya maombi ya Fedha.pdf`: the paper fund request and approval form.
