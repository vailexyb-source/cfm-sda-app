# CFM App — Business Requirements Specification (BRS)

| Item | Value |
|---|---|
| System | CFM — Church Financial, Asset & Membership Management System |
| Client | Seventh-day Adventist Church, Mikongeni (Southern-Eastern Tanzania Conference) |
| Document | Business Requirements Specification |
| Version | 1.0 (Draft for review) |
| Date | 2026-12-04 |
| Source material | `HAZINA - ORIGINAL.xlsx`, `HAZINA - ORIGINAL COPY.xlsx` (12 monthly sheets), `Fomu ya maombi ya Fedha.pdf` |

---

## 1. Introduction

### 1.1 Purpose
This document states **what** the church needs from the CFM system: the business processes it must support, the rules it must enforce, and the outcomes it must deliver. How the system meets them is covered in the Design, Database Design, Security and Technology documents.

### 1.2 Background
The church treasury (Hazina) records all giving and spending in an Excel workbook. Each month is one sheet. Each sheet holds up to five weekly receipt blocks, a monthly report for the Conference, an expenditure register by department, a year-to-date income and expenditure statement against budget, and the annual budget. Membership records, leadership lists and the asset register are kept on paper or in separate files. Fund requests are made on a paper form (*Fomu ya Maombi ya Fedha*).

### 1.3 Scope
In scope:

1. Membership management: registration, updates, status changes, transfers in and out, baptisms.
2. Departments and leadership: departments, yearly elected leaders, current leader of each department.
3. Asset management: register, expiry tracking (optional date), disposal.
4. Financial management: weekly receipting, the Conference / local split, bank deposits, Conference remittance, fund requests, payment vouchers, budgets, monthly and annual reports.
5. Users, roles, audit trail, Excel import of historical data.

Out of scope for version 1: payroll, a full double-entry general ledger, online giving gateways, SMS bulk messaging (an integration point is reserved), a member self-service mobile app.

### 1.4 Glossary (Swahili → English)

| Term | Meaning |
|---|---|
| Hazina / Mhazini | Treasury / Treasurer |
| Karani | Church Clerk (keeps membership records) |
| Mzee wa Kanisa / Mzee Kiongozi | Church Elder / Head (First) Elder |
| Mchungaji | Pastor |
| Shemasi / Shemasi Mkuu | Deacon / Head Deacon |
| Idara | Department |
| Konferensi | Conference (the higher church organization that receives trust funds) |
| Mtaa | District (group of churches under one pastor) |
| Zaka | Tithe — 100% belongs to the Conference |
| Sadaka ya Pamoja | Combined Offering — split 58% Conference / 42% local church |
| Makambi | Camp Meeting offering (Conference) |
| Sadaka Zingine | Other offerings (exists both as a Conference and a local column) |
| Fedha za Amana | Trust funds (money held in trust for the Conference) |
| Fedha za Kanisa Mahalia | Local church funds |
| Majengo | Building fund |
| Wahitaji | Needy / welfare fund |
| Kwaya | Choir |
| AMO / Dorkas | Adventist Men's Organization / Dorcas society |
| Mnacho | A separate local fund; its column replaces AMO/Dorkas in some weeks of the workbook (board answer, §8.3 Q2) |
| Vijana | Youth |
| Wanawake | Women's Ministries |
| Uinjilisti / Huduma | Evangelism / Personal Ministries |
| ATAPE / Uchapishaji | Publishing |
| Shule ya Sabato | Sabbath School |
| Wiki inayoishia tarehe | Week ending (Sabbath) date |
| Rec. No. | Receipt number (pre-printed receipt book) |
| Jumla Kuu / Jumla Ndogo | Grand total / Sub-total |
| Zilizopelekwa Benki | Amount deposited in the bank |
| Tofauti | Difference / variance |
| Matumizi | Expenditure |
| PV No. | Payment Voucher number |
| Salio / Salio Halisi Benki | Balance / Actual bank balance |
| Bajeti | Budget |

---

## 2. Current Process (As-Is)

### 2.1 Weekly receipting
1. After each Sabbath, the treasurer enters one row per giver: name, receipt number, and amounts per column.
2. Input columns: **Zaka (F)** and **Sadaka ya Pamoja (H)**, plus Conference columns **Makambi (L)** and **Sadaka Zingine (M)**, plus local columns **Majengo, Wahitaji, Kwaya, AMO/Dorkas, Vijana, Wanawake, Uinjilisti, ATAPE, Shule ya Sabato, Sadaka Zingine (Q–Z)**.
3. Formulas derive each row's figures:
   - Conference: `Zaka (J) = F`, `Sadaka 58% (K) = H × 0.58`, `Jumla (N) = J + K + L + M`
   - Local: `Sadaka 42% (P) = H × 0.42`, `Jumla Ndogo (AA) = P + Q … Z`
   - `Jumla Kuu (D) = N + AA`
4. The first row is normally **"SHEMASI MKUU"**: loose plate offerings counted by the deacons, not tied to a named giver.
5. Givers can be individuals, couples ("MR & MRS …") or families ("FAMILIA YA …").
6. Each block ends with column totals for the week.

### 2.2 Monthly report to the Conference (Taarifa ya Mwezi)
Headed *"Seventh-day Adventist Church — Southern-Eastern Tanzania Conference — Taarifa ya Mwezi ya Fedha za Amana na Kanisa Mahalia"*, with Church and District (Mtaa):

- **Trust funds:** Zaka, Sadaka 58%, Makambi and Sadaka Zingine for each week (up to 5), the total, the amount banked, and the difference.
- **Local funds:** each local column for each week, the total, the amount banked, and the difference.
- **Total income** (trust + local).
- Signed by the **Treasurer**, a **Church Elder** and the **Pastor**.

### 2.3 Expenditure
- Register *Matumizi ya Kanisa Mahalia*: one row per payment with Date, PV No., the amount under the department column, and a description (*Maelezo*).
- Expense departments: Mashemasi, Huduma/Uinjilisti, Hazina, Wanawake, Mawasiliano, Kwaya, Karani, Vijana, Sauti ya Unabii, Majengo, Elimu, Afya, Kaya na Familia, Watoto, Wazee wa Kanisa, AMO/Dorkas, Uwakili/Mipango, Chaplensia, Uchapaji, Shule ya Sabato, VBS, ATAPE, Uhuru wa Dini, Huduma ya Walemavu, AMR, Roho ya Unabii.

### 2.4 Fund requests (Fomu ya Maombi ya Fedha)
1. **Applicant** fills in name, department, amount requested (TSh) and purpose.
2. **Department elder** approves.
3. **Treasurer** confirms whether funds are available (*Fedha ipo / haipo*).
4. **The Pastor** approves or rejects and sets the **approved amount** (only the Pastor, §8.3 Q6).
5. **Treasurer** records the amount paid out.
6. **Recipient** acknowledges the amount received.

Each step records a name, signature and date.

### 2.5 Year-to-date statement and budget
- *Taarifa ya Mapato na Matumizi ya Mwezi*: for each Conference line, local income line and department expense, it shows the year-to-date actual, the year-to-date budget (`annual ÷ 12 × month number`) and the variance. It ends with the balance (*Salio*) and the actual bank balance (*Salio Halisi Benki*).
- Annual budget: Conference lines (Zaka, Sadaka 58%, Makambi set at 4% of Zaka, other), church income lines (Sadaka 42%, *Mfuko wa Bajeti ya Kanisa*, other income) and an expense budget per department.

### 2.6 Problems found in the current workbook
These problems were found when the workbook was reviewed. The system must make each of them impossible.

| # | Problem | Evidence (sheet/cell) | Impact |
|---|---|---|---|
| P1 | Total formulas leave out rows | Week 3 total `Q618 = SUM(Q423:Q617)` skips the first two rows | Building fund understated |
| P2 | Monthly trust total leaves out columns | `D1053 = SUM(D1049:D1050)` leaves out Makambi and Sadaka Zingine (H1053 includes them) | Inconsistent Conference totals |
| P3 | Local totals cover only some rows or weeks | `J1071 = SUM(J1061:J1062)`; `L1063` leaves out week 5; `D1179 = SUM(D1168:D1173)` leaves out 5 local lines | Wrong local income figures |
| P4 | Totals typed over formulas | `F618 = 124750`, `L1071 = 4032477` | Figures no longer agree with the rows |
| P5 | Month number fixed in the budget formula | `F1161 = D1222/12*7` (always July) | Wrong budget comparison in every other month |
| P6 | Fragile links between sheets | `=L1049+JUNE!D1165` | Breaks when a sheet is renamed or copied |
| P7 | Column meanings change | Column T is "AMO/DORKAS" in some weeks and "MNACHO" in others; R and Z swap between "WAHITAJI" and "SADAKA ZINGINE" in week 5 | Money posted to the wrong fund |
| P8 | Dates stored as free text | `'16/\`12/2023'`, template date `16/7/2016` | Cannot sort, filter or report by date |
| P9 | Givers identified only by typed name | No member ID; spellings vary | No giving history per member, no statements |
| P10 | Fixed 197 rows per week, 5 weeks per month | Layout of each sheet | Rows can run out; empty rows clutter the sheet |
| P11 | No record of changes and no approval controls | Any cell can be edited | Weak fraud prevention; audit is difficult |
| P12 | Signatures, bank deposits and fund requests on paper | PDF form | Slow; documents get lost; no tracking |

---

## 3. Stakeholders and User Roles

| Role | Main responsibilities in the system |
|---|---|
| **System Administrator** | Users, roles, church profile, reference data, backups |
| **Pastor (Mchungaji)** | Final approval of fund requests and disposals; read access to all reports |
| **Head Elder (Mzee Kiongozi)** | Reads the church's records and signs reports; does **not** approve fund requests or disposals (§8.3 Q6) |
| **Church Elder (Mzee wa Kanisa)** | Approves department fund requests for departments assigned to them; read access to reports |
| **Treasurer (Mhazini)** | Receipting, deposits, remittances, vouchers, budgets, financial reports, funds-availability check |
| **Assistant Treasurer** | Data entry of receipts and vouchers (cannot verify their own entries) |
| **Church Clerk (Karani)** | Membership registration, updates, transfers, baptisms, leadership records |
| **Department Leader** | Submits fund requests for their department; views their department's budget, spending and assets |
| **Head Deacon (Shemasi Mkuu)** | Records loose-offering counts; counts offerings jointly with the treasurer |
| **Auditor** | Read-only access to all financial records, reports and audit logs |
| **Asset Custodian** | Updates the condition and location of assets in their care |

---

## 4. Business Objectives

| ID | Objective | Measure |
|---|---|---|
| OBJ-1 | Calculate splits and totals with no errors | 0 differences between receipt totals and reports; no manual total entry possible |
| OBJ-2 | Produce the Conference monthly report quickly | Report generated in under 1 minute after month close |
| OBJ-3 | Keep one trusted membership register | Every giver can be linked to a member or household; duplicate checks |
| OBJ-4 | Make spending transparent and controlled | 100% of payments linked to an approved request or voucher; full approval trail |
| OBJ-5 | Know what the church owns | Every asset tagged; expiry alerts; disposals approved and recorded |
| OBJ-6 | Keep a full history | Complete audit log; posted transactions are never deleted |

---

## 5. Business Requirements

Priority: **M** = Must have, **S** = Should have, **C** = Could have.

### 5.1 Membership (MEM)

| ID | Requirement | Pri |
|---|---|---|
| BR-MEM-01 | Register a church member with personal details (names, gender, date of birth, marital status, phone, email, residence, occupation), membership details (member number, date joined, how they joined: baptism, profession of faith or transfer in), and baptism details (date, place, officiating pastor). | M |
| BR-MEM-02 | Generate a unique member number automatically (format configurable, e.g. `MKG-000123`). | M |
| BR-MEM-03 | Update member records. Each change is kept in history with who changed it and when. | M |
| BR-MEM-04 | Group members into households/families so that joint giving ("Mr & Mrs", "Familia ya …") can be recorded. | M |
| BR-MEM-05 | Keep membership status: Active, Inactive, Transferred Out, Deceased, Removed (disfellowshipped/missing). Each status change records the reason, the effective date and the board minute reference. | M |
| BR-MEM-06 | Search and filter members by name, number, phone, status, gender, age group, department or household. | M |
| BR-MEM-07 | Warn about possible duplicates (same name and date of birth, or same phone) during registration. | S |
| BR-MEM-08 | Optionally upload a member photo. | C |
| BR-MEM-09 | Export the member list and produce membership statistics (totals by status, gender, age band, year joined). | M |
| BR-MEM-10 | Never physically delete a member. Members are archived by status. | M |

### 5.2 Membership Transfers (TRF)

| ID | Requirement | Pri |
|---|---|---|
| BR-TRF-01 | **Transfer out:** record a member's request to move to another church (church name, district, conference), the request date and the reason. | M |
| BR-TRF-02 | Track transfer-out stages: Requested → Board Approved → Letter Sent → Completed (receiving church confirms), or Rejected / Cancelled. | M |
| BR-TRF-03 | The member stays **Active** until the transfer is **Completed**. Completion sets status to **Transferred Out** with the effective date. | M |
| BR-TRF-04 | Print a transfer letter (*Barua ya Uhamisho*) using the church letterhead and the member's details. | S |
| BR-TRF-05 | **Transfer in:** record a member arriving from another church, with the letter details and the date voted in. This creates or reactivates the member record with join method "Transfer In". | M |
| BR-TRF-06 | Keep a list of other churches (name, district, conference) that can be reused across transfers. | M |
| BR-TRF-07 | Show the full transfer history on the member's profile. | M |

### 5.3 Baptisms (BAP)

| ID | Requirement | Pri |
|---|---|---|
| BR-BAP-01 | Record a baptism event: date, location, officiating pastor, notes. | M |
| BR-BAP-02 | Add new baptized persons to an event. Each one is created as a new member with join method **Baptism**, and the baptism date is taken from the event. | M |
| BR-BAP-03 | Allow an existing record (for example a child or a person already in the system who was not yet a member) to be linked to a baptism instead of creating a duplicate. | S |
| BR-BAP-04 | Issue a baptism certificate number and a printable certificate. | S |
| BR-BAP-05 | Report baptisms by period (month, quarter, year). | M |

### 5.4 Departments and Leadership (DEP)

| ID | Requirement | Pri |
|---|---|---|
| BR-DEP-01 | Keep the list of church departments (Idara) with a code, Swahili name, English name and active flag. Departments are pre-loaded from the workbook (see §2.3) and can be maintained by the administrator. | M |
| BR-DEP-02 | Keep leadership years (terms). Elections happen yearly; each term has a year, start date, end date and election date. Only one term is **current**. | M |
| BR-DEP-03 | Record the leaders selected for each term: church officers (Head Elder, Elders, Deacons, Deaconesses, Treasurer, Clerk, etc.) and each department's Leader, Assistant and Secretary. | M |
| BR-DEP-04 | Show each department's **current leader**, derived from the current term. | M |
| BR-DEP-05 | Record mid-term changes (resignation, replacement) with an effective date, without losing the history. | M |
| BR-DEP-06 | When a new term starts, copy the previous term's leadership as a draft to be edited. | S |
| BR-DEP-07 | Show the leadership history of any member and of any department. | S |
| BR-DEP-08 | Only active members can be appointed as leaders. | M |

### 5.5 Assets (AST)

| ID | Requirement | Pri |
|---|---|---|
| BR-AST-01 | Register an asset: asset tag (auto), name, category, description, owning department, location, serial number, acquisition date, how acquired (purchase, donation, construction), donor or supplier, cost or value, custodian, condition. | M |
| BR-AST-02 | **Expiry date is optional.** If the asset has an expiry (warranty, insurance, licence, registration, certificate), enter the date and the expiry type. If not, leave it empty. | M |
| BR-AST-03 | Alert on the dashboard (and by email if configured) when assets are within N days of expiry (default 30), and flag expired assets. | M |
| BR-AST-04 | Update condition, location and custodian. Changes are kept in history. | M |
| BR-AST-05 | **Dispose of an asset**: request disposal (method: sale, donation, scrap, write-off, theft/loss, trade-in; reason; expected proceeds) → approval by the Pastor (with board minute reference; only the Pastor, §8.3 Q6) → completion (date, actual proceeds, buyer/recipient). The asset status becomes **Disposed** and it can no longer be edited. | M |
| BR-AST-06 | Disposal proceeds from a sale can be receipted as local income ("Other income"), linked to the disposal. | S |
| BR-AST-07 | Asset reports: register by category, department and status; expiring and expired assets; disposals by period; total asset value. | M |
| BR-AST-08 | Optionally upload photos or documents (purchase receipt, title deed). | C |

### 5.6 Finance — Income Configuration (FIN-CFG)

| ID | Requirement | Pri |
|---|---|---|
| BR-CFG-01 | Income categories (what a giver gives towards) are **configurable records**, not hard-coded columns. They are pre-loaded from the workbook columns. | M |
| BR-CFG-02 | Each income category has allocation rules that say which **fund account(s)** it goes to and in what percentage, with effective dates. Default: Zaka → 100% Conference Tithe; Sadaka ya Pamoja → 58% Conference Offering + 42% Local Offering; Makambi → 100% Conference; other Conference offerings → 100% Conference; each local column → 100% its local fund. | M |
| BR-CFG-03 | Fund accounts are of type **Conference (trust)** or **Local**. A local fund account may be linked to a department (for example Kwaya → Choir department) so that department fund balances can be reported. | M |
| BR-CFG-04 | Changing a split percentage affects only transactions on or after the new effective date. Historical figures never change. | M |

### 5.7 Finance — Weekly Receipting (FIN-RCP)

| ID | Requirement | Pri |
|---|---|---|
| BR-RCP-01 | Create a **collection batch** for each week, identified by the week-ending (Sabbath) date. Additional batches (for example a mid-week service or special event) are allowed. | M |
| BR-RCP-02 | Enter receipts in a fast grid like the Excel sheet: one row per receipt with giver, receipt number and amounts per income category. The keyboard must be enough for entry. | M |
| BR-RCP-03 | The giver is a **member**, a **household**, a **visitor** (name typed) or **anonymous loose offering** (e.g. "Shemasi Mkuu"). Member and household are picked with type-ahead search. | M |
| BR-RCP-04 | The receipt number is entered from the pre-printed receipt book and must be unique. Gaps and duplicates in the sequence are reported. Automatic numbering is available as an option. | M |
| BR-RCP-05 | Record the payment method (cash, mobile money, bank transfer, cheque) and its reference. | S |
| BR-RCP-06 | The system calculates all splits, row totals, Conference totals, local totals and the grand total. Users cannot type over any calculated figure. | M |
| BR-RCP-07 | Batch workflow: **Draft** → **Submitted** (by the person entering) → **Verified** (by a different user, the treasurer or head deacon, against the counted cash) → **Posted**. Posted batches are read-only. | M |
| BR-RCP-08 | A posted receipt can only be corrected by **voiding** it (with a reason) and issuing a new one. The void is kept and appears in the audit trail. | M |
| BR-RCP-09 | Record the cash count per batch (optionally by denomination) and show any difference from the receipt totals. | S |
| BR-RCP-10 | Print or send a receipt to the giver (PDF or SMS hook). | C |

### 5.8 Finance — Banking and Remittance (FIN-BNK)

| ID | Requirement | Pri |
|---|---|---|
| BR-BNK-01 | Keep the church's bank and mobile-money accounts, each marked Conference or Local. | M |
| BR-BNK-02 | Record bank deposits (date, account, amount, slip number, deposited by) and link them to one or more batches. | M |
| BR-BNK-03 | Show **Banked vs Collected** and the difference (*Tofauti*) per batch, per week and per month, separately for trust and local funds. | M |
| BR-BNK-04 | Record monthly **remittances to the Conference** (date, reference, amount per Conference fund) and show what is still owed. | M |
| BR-BNK-05 | Record the actual bank balance at month end (*Salio Halisi Benki*) and compare it with the balance in the system. | M |

### 5.9 Finance — Fund Requests and Expenditure (FIN-EXP)

| ID | Requirement | Pri |
|---|---|---|
| BR-EXP-01 | A department leader (or the treasurer on their behalf) submits a **fund request**: department, amount, purpose, needed-by date, and optional attachments (quotations). | M |
| BR-EXP-02 | The request follows the paper form's approval chain: **Submitted → Department Elder approved → Treasurer confirmed funds (available / not available) → Pastor approved, with an approved amount (or rejected) → Disbursed (amount paid) → Received (recipient acknowledges)**. | M |
| BR-EXP-03 | Each step records who acted, when, the decision and a comment. A user cannot approve their own request. | M |
| BR-EXP-04 | When funds are checked, the treasurer sees the department's budget, spending to date, remaining budget and the balance of the paying fund. | M |
| BR-EXP-05 | Disbursement creates a **payment voucher** (PV) with a unique PV number, date, department, payee, description, amount, paying fund and payment method. | M |
| BR-EXP-06 | Payment vouchers can also be raised directly (for routine bills such as utilities) by the treasurer, with an approver. | M |
| BR-EXP-07 | Recipients can record how the money was used (retirement), attach receipts, and return any unspent amount. | S |
| BR-EXP-08 | A posted voucher is corrected only by voiding it with a reason. | M |
| BR-EXP-09 | The expenditure register shows all vouchers by period with a column (or group) per department, like the workbook's *Matumizi* sheet. | M |
| BR-EXP-10 | Notify the next approver (in-app; email or SMS optional). | S |

### 5.10 Finance — Budget (FIN-BUD)

| ID | Requirement | Pri |
|---|---|---|
| BR-BUD-01 | Prepare an annual budget for each fiscal year: Conference income lines, local income lines and an expense line per department. | M |
| BR-BUD-02 | Budget states: Draft → Approved (board minute reference). An approved budget can only be changed through a recorded revision. | M |
| BR-BUD-03 | Budget helpers, such as Makambi = 4% of the Zaka budget, as configurable formulas. | C |
| BR-BUD-04 | Year-to-date budget = annual budget ÷ 12 × number of months elapsed, **calculated from the report month** (fixes P5). | M |
| BR-BUD-05 | Copy last year's budget or last year's actuals as a starting point. | S |

### 5.11 Finance — Period Close (FIN-PRD)

| ID | Requirement | Pri |
|---|---|---|
| BR-PRD-01 | Months can be closed by the treasurer once all batches are posted and deposits recorded. A closed month accepts no new transactions. | M |
| BR-PRD-02 | Only the Administrator, at the Pastor's request and with a recorded reason, can reopen a closed month. | M |

### 5.12 Reports (RPT)

All reports can be filtered by period, shown on screen, exported to **PDF** and **Excel**, and printed with the church letterhead.

| ID | Report | Pri |
|---|---|---|
| BR-RPT-01 | **Weekly Collection Sheet**: the same layout as the workbook week block (giver rows, Conference and local columns, totals). | M |
| BR-RPT-02 | **Taarifa ya Mwezi** (Conference monthly report): trust funds and local funds by week, totals, banked, difference, total income, and signature lines for the Treasurer, Elder and Pastor. | M |
| BR-RPT-03 | **Expenditure register** (Matumizi) by department for a period. | M |
| BR-RPT-04 | **Income & Expenditure vs Budget** (year to date): actual, budget, variance; balance; actual bank balance. | M |
| BR-RPT-05 | **Department statement**: budget, requests, spending, earmarked income and fund balance per department. | M |
| BR-RPT-06 | **Member giving statement** for a member or household for a period (tithe and offerings). Restricted access. | M |
| BR-RPT-07 | **Conference remittance statement**: amount owed vs remitted. | M |
| BR-RPT-08 | **Receipt number audit**: gaps, duplicates and voids. | S |
| BR-RPT-09 | **Membership reports**: register, statistics, transfers, baptisms, deaths. | M |
| BR-RPT-10 | **Leadership list** for the current or any term. | M |
| BR-RPT-11 | **Asset reports**: register, expiring, disposed, by department. | M |
| BR-RPT-12 | **Dashboard**: this week's and this month's income, Conference vs local, trend chart, pending approvals, expiring assets, membership counts. | M |

### 5.13 Administration and Audit (ADM)

| ID | Requirement | Pri |
|---|---|---|
| BR-ADM-01 | Manage users and assign one or more roles. A Department Leader role is limited to the department(s) assigned to that user. | M |
| BR-ADM-02 | Church profile: name, district, conference, address, logo, fiscal year start, currency (TZS). | M |
| BR-ADM-03 | **Audit trail** of every create, update, delete, approval, login and export, with user, time, IP address, and values before and after. | M |
| BR-ADM-04 | **Import historical data** from the Hazina workbooks: giver names, receipt numbers and amounts per week, with a preview and a matching step to link names to members. | S |
| BR-ADM-05 | The user interface is available in **Swahili and English**, chosen per user. | S |
| BR-ADM-06 | Automated daily database backups with an easy restore procedure. | M |

---

## 6. Business Rules

| ID | Rule |
|---|---|
| BRL-01 | 100% of Zaka (Tithe) is a Conference trust fund. It is never available for local spending. |
| BRL-02 | Sadaka ya Pamoja is split **58% Conference / 42% Local** (configurable with effective dates). Amounts are rounded to 2 decimals and any rounding remainder goes to the local share, so that Conference + Local always equals the amount given. |
| BRL-03 | Makambi and Conference "Sadaka Zingine" are 100% Conference. |
| BRL-04 | Row total = Conference subtotal + Local subtotal. Batch, week and month totals are always the sums of their posted receipts. They are never typed in. |
| BRL-05 | The month of a receipt is the month of its batch's week-ending date. A week that crosses two months belongs to the month of its Sabbath date (as in the current practice). |
| BRL-06 | Expenses can only be paid from **local** funds. Trust funds can only leave the system through a Conference remittance. |
| BRL-07 | Maker-checker: the user who enters a batch, voucher or request cannot verify or approve the same record. |
| BRL-08 | Posted financial records are immutable. Corrections are made by voiding or reversing with a reason. |
| BRL-09 | A member with status Transferred Out, Deceased or Removed cannot be chosen as a new giver or leader. Their history remains. |
| BRL-10 | An asset with status Disposed cannot be edited, transferred or disposed again. |
| BRL-11 | The expiry date of an asset is optional. If it is empty, no expiry alerts are raised for that asset. |
| BRL-12 | Only one leadership term can be current at a time. A member can hold several positions in a term. |
| BRL-13 | The year-to-date budget for month *m* of the fiscal year = annual budget × *m* / 12. |
| BRL-14 | Amounts are in Tanzanian Shillings (TZS) with 2 decimal places. Negative amounts are not allowed on receipts or vouchers. |

---

## 7. Non-Functional Requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-01 | Usability | Entering a week of about 100 receipts takes less than 30 minutes using only the keyboard. Works on laptops and tablets; members and approvals screens work on phones. |
| NFR-02 | Performance | Pages respond in under 2 s; the monthly report generates in under 5 s with 5 years of data. |
| NFR-03 | Availability | Available during weekly treasury sessions; target 99% uptime per month. |
| NFR-04 | Connectivity | Tolerates poor internet: draft batch entries are saved locally and synced when the connection returns. |
| NFR-05 | Security | Role-based access, encrypted transport (HTTPS), hashed passwords, full audit trail (see the Security Document). |
| NFR-06 | Privacy | Member personal data and individual giving are confidential and visible only to authorized roles, in line with the Tanzania Personal Data Protection Act, 2022. |
| NFR-07 | Data retention | Financial records are kept for at least 10 years; membership records permanently. |
| NFR-08 | Backup | Daily automatic backup with 30-day retention and monthly off-site copies; restore tested every quarter. |
| NFR-09 | Maintainability | Categories, departments, splits and positions are changed through configuration, not code. |
| NFR-10 | Localization | Swahili and English; dates as DD/MM/YYYY; currency TSh with thousands separators. |

---

## 8. Assumptions, Constraints and Open Questions

### 8.1 Assumptions
1. One deployment serves one local church (Mikongeni). The data model keeps church identity in a profile so that later multi-church use is possible.
2. Receipt numbers come from pre-printed receipt books (seen in the workbook, e.g. 1341121…).
3. The fiscal year is the calendar year (January–December), as in the workbook.
4. The Conference report layout follows the Southern-Eastern Tanzania Conference template found in the workbook.

### 8.2 Constraints
- Frontend: **React.js with Tailwind CSS**. API: **FastAPI**. Database: **MariaDB**.
- Low-cost hosting; internet in the church may be unreliable.

### 8.3 Questions for the church board (answered 2026-12-18)
1. Is the 58/42 split fixed by the Conference, and have past rates been different (needed for importing historical data)?
   **Answer:** the church decides the split. It is changed in the app by a proposal the Pastor confirms. Whether past rates differed is still to be confirmed before old workbooks are imported.
2. Should "AMO/Dorkas" and "Mnacho" be one fund or two?
   **Answer:** two different funds, each with its own receipt column and local fund.
3. Should members be able to log in and see their own giving statements (later phase)?
   **Answer:** yes (Phase 4).
4. Which mobile-money channels are used (M-Pesa, Tigo Pesa/Mixx, Airtel Money, HaloPesa)?
   **Answer:** M-Pesa only. The payment method is shown as "M-Pesa" and the reference holds the M-Pesa transaction code.
5. Does the Conference require any submission format other than the printed report?
   **Answer:** no.
6. Who besides the Pastor can approve disposals and fund requests, and is there an amount limit above which the church board must approve?
   **Answer:** only the Pastor approves, with no amount limit. When the Pastor is away, approvals wait for the Pastor's return.

---

## 9. Sign-off

| Role | Name | Signature | Date |
|---|---|---|---|
| Pastor (Mchungaji) | | | |
| Head Elder (Mzee Kiongozi) | | | |
| Treasurer (Mhazini) | | | |
| Church Clerk (Karani) | | | |
