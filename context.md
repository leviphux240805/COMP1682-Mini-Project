# Project Context: Corporate Budget Assistant Agent

## 1. Project Overview
This is a mini-project for a university course involving three key components:
1.  **Agent**: An AI assistant built with Python and Gemini.
2.  **RAG (Retrieval-Augmented Generation)**: To answer questions about static corporate budget policies.
3.  **MCP (Model Context Protocol)**: To connect the Agent to a live Supabase database for retrieving employee data and calculating remaining budget balances.
4. Data is prepared in data folder

I already had the "collab.txt" file which is a copy of a google collab file, there I had rag running, follow that to reimplement it. it will be a kickstart for you to move on to MCP.

## 2. Tech Stack
-   **Backend**: Python.
-   **Frontend**: Streamlit.
-   **LLM**: Google Gemini (Model: `gemini-2.5-flash`).
-   **Database**: Supabase (PostgreSQL).
-   **Environment**: `.env` for API keys (GOOGLE_API_KEY, SUPABASE_URL, SUPABASE_KEY).

## 3. Knowledge Base (RAG Data)
The agent must use the following policy table to answer general questions (e.g., "What is the budget for WFH setup?").

| Category | Expense Item | Limit / Budget (USD) | Details & Conditions |
| :--- | :--- | :--- | :--- |
| *Growth & Development (G&D)* | Tuition, Conferences, Certifications | *$10,000 / year* | Tuition, conference tickets, technical books. Excludes travel (flights, hotels). |
| | Programming/Tech Books | (Included in $10k G&D) | Books for technical skills/career development. |
| *Work From Home (WFH)* | Office Setup (New Hire) | *$1,500 (one-time)* | For new employees in the first year (desk, chair, monitor, etc.). |
| | Equipment Refresh | *$500 / year* | For employees who completed the full previous calendar year to upgrade equipment. |
| | Home Internet | *~$80 / month* | Monthly service fee. Excludes installation or router fees. |
| | Office Supplies | *$50 / month* | Paper, pens, ink, notebooks, etc. |
| | Co-working Space | *$700 / month* | Professional seat rental only (excludes food/parking). |
| *Travel* | Hotel | *$300 / night* | Includes tax. Book via Navan preferred. |
| | Meals (Personal) | *$100 / day* | Applicable during business travel. |
| | Meals (Group/Client)| *$80 / person / meal* | For group meals or client/partner meetings. |
| | Ground Transport | *$150 (one-way) / $300 (round-trip)* | Taxi, Uber, Lyft to/from airport or work location. |
| | Car Rental | Intermediate Class | Gas max *$300/day*. |
| | Travel Internet | *$50 / day* | In-flight or hotel Wi-Fi if not free. |
| *Utilities & Others* | Gifts (Life Events) | *$125 / event* | Sickness, bereavement, major life events (excludes baby gifts). |
| | Books (General Development) | *$60 / year* | Productivity books (distinct from G&D tech books). |
| | Business Cards | *$150 / quarter* | Order via Moo. |
| | Personal VPN | *$150 / year* | VPN service subscription fees. |
| | Phone Bill | *~$80 / month* | Only for positions where phone is essential. |

## 4. Database Schema (MCP Data)
The agent must query Supabase to answer specific questions (e.g., "How much does Brian Tran have left for G&D?").

**Table: `employees`**
```sql
create table public.employees (
  id uuid not null default gen_random_uuid (),
  full_name text not null, -- Example: "Brian Tran"
  email text not null,
  department text null,
  start_date date not null,
  created_at timestamp with time zone null default now(),
  constraint employees_pkey primary key (id),
  constraint employees_email_key unique (email)
);
Table: expense_claims

SQL

create table public.expense_claims (
  id uuid not null default gen_random_uuid (),
  employee_id uuid null, -- Links to employees.id
  policy_id uuid null, -- Links to expense_policies.id
  amount_claimed numeric(10, 2) not null,
  expense_date date not null default CURRENT_DATE,
  description text null,
  status public.claim_status null default 'pending'::claim_status,
  constraint expense_claims_pkey primary key (id),
  constraint expense_claims_employee_id_fkey foreign KEY (employee_id) references employees (id)
);
Table: expense_policies

SQL

create table public.expense_policies (
  id uuid not null default gen_random_uuid (),
  category_group text not null,
  item_name text not null, -- Matches "Expense Item" in the RAG table roughly
  limit_amount numeric(10, 2) null,
  frequency public.policy_frequency not null, -- e.g., 'yearly', 'monthly', 'one_time'
  conditions text null
);