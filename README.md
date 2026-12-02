# School Management System

Production-oriented modular monolith with a Next.js frontend and FastAPI backend.

## Phase 1

- Next.js App Router frontend
- FastAPI `/api/v1` backend
- PostgreSQL and SQLAlchemy 2.0 configuration
- Alembic baseline migration
- Environment examples
- Backend health endpoint

## Phase 2

- Argon2 password hashing and email/password login
- Short-lived JWT access tokens and one-time rotating refresh sessions
- CSRF-protected refresh/logout endpoints
- Database-backed per-IP/account rate limits
- Backend role checks and super-admin user management
- Super-admin account creation and paginated account directory at
  `/dashboard/users`
- SMTP-backed, single-use password reset links
- Protected, role-aware school portal with branded sign-in and dashboard

## Phase 3

- Student and parent profiles, including optional student login accounts
- Multi-parent/student guardian links with primary and fee-payment permissions
- Academic years, classes, sections, and year-specific enrollments
- Historical records are retained; student and class records are archived instead of hard-deleted
- Parent and student dashboards show only their authorized student/enrollment records
- Administrative student, parent, and academic APIs are role-protected and audited

## Phase 4

- Fee categories and class/academic-year fee structures with category items and sequential installment schedules
- A student can receive multiple fee structures in one academic year, one active assignment per structure; assignments require an active enrollment matching the structure's class and year
- Use a structure with 12 dated installments for monthly fees, and a separate one-installment structure for competition or other one-off fees
- Assignment-level discounts, scholarships, waivers, and corrections are immutable, approved, and audited
- Invoice generation is transactional and idempotent; each invoice snapshots its configured installment name, and integer-paise allocations preserve totals across installments and categories
- Invoice balances and `UNPAID`/`PARTIAL`/`PAID`/`OVERDUE`/`CANCELLED` states are derived from invoice totals, adjustments, and `CAPTURED` payment allocations
- Parents and students can view only their linked/own outstanding invoices; fee configuration, assignments, and invoices are managed by accountants (with super-admin oversight)
- Payment records and allocations provide the Phase 5 data model only; Phase 4 intentionally exposes no payment-success endpoint or simulated payment flow

All monetary API values are integer paise. For example, `3900000` represents ₹39,000.00. Do not send rupee decimals.

## Staff management UI

Authorized staff can now configure academic years, classes, sections, fee
categories, and class fee structures from the protected dashboard:

- `/dashboard/academics` — SUPER_ADMIN and ADMIN
- `/dashboard/students` — SUPER_ADMIN and ADMIN; profile creation and guardian linking are SUPER_ADMIN-only
- `/dashboard/fees` — SUPER_ADMIN and ACCOUNTANT
- `/dashboard/fee-operations` — SUPER_ADMIN and ACCOUNTANT; assignments, audited adjustments, invoice generation/cancellation
- `/dashboard/payments` — SUPER_ADMIN, ADMIN, and ACCOUNTANT; history, Razorpay reconciliation, receipts, and refunds
- `/dashboard/users` — SUPER_ADMIN only; create accounts, change roles, and activate or deactivate accounts

The fee setup screen accepts rupees for readability but converts each amount to
integer paise before sending it to the API. It validates that fee-category
amounts equal installment amounts and that installment dates and ordering fit
the selected academic year. Server-side validation remains authoritative.

The backend continues to enforce permissions and financial constraints; no UI
action can mark a payment successful or bypass Razorpay verification.
Account/profile linking is handled with role-filtered account selectors; only
active accounts that do not already have the selected profile are offered.

Phase 4 endpoints are documented at `/docs`:

- `GET/POST /api/v1/fees/categories`, `PATCH /api/v1/fees/categories/{category_id}`
- `GET/POST /api/v1/fees/structures`, `PUT /api/v1/fees/structures/{structure_id}`
- `PATCH /api/v1/fees/structures/{structure_id}/activation`
- `GET /api/v1/fees/students` returns only active enrolled student identifiers and names for fee staff selection
- `GET/POST /api/v1/fees/assignments`, `GET /api/v1/fees/assignments/{assignment_id}`
- `POST /api/v1/fees/assignments/{assignment_id}/adjustments`
- `POST /api/v1/fees/invoices/generate`, `GET /api/v1/fees/invoices`
- `GET /api/v1/fees/invoices/{invoice_id}`, `POST /api/v1/fees/invoices/{invoice_id}/adjustments`
- `POST /api/v1/fees/invoices/{invoice_id}/cancel`, `GET /api/v1/fees/my-dues`

Invoice generation snapshots the assignment's net amount and the structure's installment plan. After an assignment exists, its fee structure cannot be edited; deactivate it to prevent future assignments while preserving historical fees. Assignment adjustments must be recorded before invoice generation. Late fines and post-issuance credits/corrections are recorded against an invoice.

Create parent/student logins from **User accounts**, then select the matching
account while creating its profile from **Students and families**. The
`GET /api/v1/users/profile-candidates?role=PARENT|STUDENT` API returns only
active, unlinked accounts to super administrators. Student profiles can also be
created without a login. Super administrators create student, parent, staff,
and teacher profiles and guardian links; administrators continue to manage
enrollments and edit/archive existing student and parent profiles.

Phase 3 endpoints are documented at `/docs` while the backend is running:

- `/api/v1/students`, `/api/v1/parents`
- `/api/v1/academic-years`, `/api/v1/classes`, `/api/v1/sections`
- `/api/v1/enrollments`
- `/api/v1/parents/me/students`, `/api/v1/students/me`

## Phase 5: Razorpay payments

The backend creates INR Razorpay orders from server-validated invoice allocations.
Request amounts are integer paise; parents explicitly select which outstanding
invoices to pay, can pay part of a selected invoice, or split one payment across
selected invoices belonging to the same student. Only an active guardian link
with `can_pay_fees=true` can create an order. Students cannot initiate payments.

An order reserves its invoice allocations until captured. A failed checkout
attempt does not release the reservation because Razorpay permits retrying the
same order; parents can resume open payments from the dashboard or payment
history. Do not delete or manually cancel an open provider order to release
fees. Accountants and admins can reconcile an order through the API.

Configure Razorpay **Test Mode** credentials only in `backend\.env`:

```text
RAZORPAY_KEY_ID=your_test_key_id
RAZORPAY_KEY_SECRET=your_test_key_secret
RAZORPAY_WEBHOOK_SECRET=your_webhook_signing_secret
```

Keep the key secret and webhook signing secret private. Never put them in
frontend variables, source control, or chat. Configure the Razorpay Dashboard
webhook URL as `https://<backend-host>/api/v1/webhooks/razorpay` and subscribe
to `payment.failed`, `payment.authorized`, `payment.captured`, `order.paid`,
`refund.created`, `refund.processed`, and `refund.failed`. The webhook secret
must match `RAZORPAY_WEBHOOK_SECRET`.

For a local test-card checkout, use Razorpay's current [test card details](https://razorpay.com/docs/payments/payments/test-card-details/).
For example, the documented Visa test card is `4100 2800 0000 1007`; use any
random CVV and a future expiry. When the mock bank page appears, enter a random
4–10 digit OTP and submit it. Checkout failures are surfaced in the parent
portal so the payer can see the provider's error and retry.

Payment endpoints:

- `POST /api/v1/payments/create-order` — parent-only; requires invoice IDs,
  integer-paise allocations, and an idempotency key.
- `POST /api/v1/payments/{payment_id}/verify` — verifies the server-stored
  Razorpay order ID, Checkout HMAC signature, and provider payment status.
- `POST /api/v1/payments/{payment_id}/retry` — returns the same open order for
  Checkout retry.
- `GET /api/v1/payments/history` and `GET /api/v1/payments/{payment_id}` —
  parent-owned history or authorized staff access.
- `GET /api/v1/payments/{payment_id}/receipt` — dynamically generates a PDF
  only after capture; receipt metadata and unique numbers remain in PostgreSQL.
- `POST /api/v1/payments/{payment_id}/refund` — admin/accountant-only;
  requires explicit invoice-allocation splits and an idempotency key.
- `GET /api/v1/payments/{payment_id}/refunds` and
  `POST /api/v1/payments/{payment_id}/reconcile` — refund history and
  staff-initiated provider reconciliation.
- `POST /api/v1/webhooks/razorpay` — verifies the signature against the raw
  request body and deduplicates deliveries by Razorpay event ID.

Refunds initiated through the school API require explicit invoice splits.
Refunds initiated directly in the Razorpay Dashboard are recorded and allocated
to the payment's invoices in due-date order so the fee ledger reflects the
provider's refunded amount. Prefer initiating refunds through the school API.

## Phase 6: Dashboards and reports

The parent and student portals show linked student records, open invoice
balances, and payment history. Students can view only their own payment history
and download receipts; they cannot resume or initiate a payment. Super-admin
and accountant dashboard metrics and financial report endpoints are enforced
on the backend for `SUPER_ADMIN` and `ACCOUNTANT` roles.

Financial reports use invoice totals and approved invoice adjustments for
demand, captured payment allocations for collections, and processed refund
allocations to calculate retained collections and outstanding balances. Failed
checkout attempts do not reduce balances. Report date filters and collection
periods use UTC dates; refunds are recognized on the timestamp of their latest
provider-state update.

Available report endpoints:

- `GET /api/v1/reports/dashboard` — current academic-year KPIs and
  daily/monthly, class, installment, payment-method, and failed-attempt
  summaries. Accepts optional `academic_year_id` and `class_id`.
- `GET /api/v1/reports/fee-collection` and
  `GET /api/v1/reports/fee-collection/export` — fee-collection totals and
  authenticated CSV export. Accepts optional `academic_year_id`, `from_date`,
  and `to_date`.
- `GET /api/v1/reports/pending-fees` — paginated invoice balances, with
  optional academic-year, class, and overdue filters.
- `GET /api/v1/reports/daily-collection` and
  `GET /api/v1/reports/monthly-collection` — collections net of processed
  refunds by date/month.
- `GET /api/v1/reports/class-wise-collection` and
  `GET /api/v1/reports/installment-wise-collection` — demand, retained
  collections, and outstanding balances by grouping.
- `GET /api/v1/reports/failed-payments` — paginated failed checkout attempts.
- `GET /api/v1/reports/student-ledger?student_id=...` — invoice-level demand,
  adjustments, captured allocations, processed refunds, and outstanding
  balances for an authorized school staff user.

Open `/dashboard` as an accountant or super administrator to view financial
KPIs and charts, then select **View reports and export** for filters, pending
fees, failed attempts, student ledger, and CSV export. Parent and student
accounts see their own fee and payment views instead. No migration is required
for Phase 6.

## Phase 7: Public school website

The public website is branded for SHEYN INTERNATIONAL SCHOOL in Jamshedpur.
It includes Home, About, Academics, Facilities, Admissions, Announcements,
Events, Gallery, and Contact pages. The supplied school logo is served from
`frontend/public/sheyn-logo.jpg`. The parent/student portal and fee-payment
calls-to-action lead to the existing sign-in flow.

Announcements, events, and gallery items are stored in PostgreSQL. Only
published items are exposed to public read endpoints. `SUPER_ADMIN` and `ADMIN`
users can create, edit, publish, and unpublish them from
`/dashboard/website-content`. Content changes are recorded in the existing
school audit log. Gallery images use persistent HTTPS URLs or same-site paths;
the application does not upload image files or depend on local disk storage.

The public contact form stores submissions in PostgreSQL. The contact-message
inbox is restricted to `SUPER_ADMIN` and `ADMIN`; public submissions are limited
to five per client IP in a ten-minute window. Do not include sensitive student
or payment information in a contact message.

Public API:

- `GET /api/v1/public/announcements`
- `GET /api/v1/public/events?upcoming_only=true`
- `GET /api/v1/public/gallery`
- `POST /api/v1/public/contact`

Staff content API (administrator-only):

- `GET/POST /api/v1/site-content/announcements`,
  `PATCH /api/v1/site-content/announcements/{id}`
- `GET/POST /api/v1/site-content/events`,
  `PATCH /api/v1/site-content/events/{id}`
- `GET/POST /api/v1/site-content/gallery`,
  `PATCH /api/v1/site-content/gallery/{id}`
- `GET /api/v1/site-content/contact-messages`,
  `PATCH /api/v1/site-content/contact-messages/{id}`

## Phase 8: Attendance, assessments, timetables, and notifications

The additive `20261201_0012` migration adds staff and teacher profiles, subjects,
year/section-specific teaching assignments, attendance, examinations and marks,
timetable entries, and persisted in-app notifications. Historical enrollments
and financial records are not modified.

Open `/dashboard/school-life` as an administrator or teacher to manage school
operations. Teachers (and super administrators) manage attendance, examinations,
marks, and result publication; teachers can work only within assigned sections
and subjects. Administrators (and super administrators) manage subjects,
teaching assignments, timetables, and notices. Only super administrators create
staff and teacher profiles. Parents and
students can use `/dashboard/my-school` to view their authorized attendance,
current timetable, published examination results, and notices; parent access is
limited to currently linked children.

Attendance is unique per enrollment and session date; resubmitting the same
date updates the existing record. Marks are decimal values (not binary floats),
cannot exceed the subject maximum, and published exams require marks for every
active enrollment in every exam subject. Published marks are immutable. The
timetable service rejects intersecting periods for either the section or the
teacher. Notification broadcasts are scoped to active students or guardians in
the selected current-year section and are stored in-app; external email/SMS
delivery remains a future integration.

Phase 8 API endpoints:

- `GET/POST /api/v1/staff`, `GET /api/v1/staff/candidates`,
  `PATCH /api/v1/staff/{staff_id}`
- `GET/POST /api/v1/subjects`, `PATCH /api/v1/subjects/{subject_id}`
- `GET/POST /api/v1/teaching-assignments`
- `GET /api/v1/sections/{section_id}/enrollments?academic_year_id=...`
- `GET /api/v1/attendance`, `PUT /api/v1/attendance/bulk`,
  `GET /api/v1/attendance/my`
- `GET/POST /api/v1/examinations`, `GET/PUT /api/v1/examinations/{id}/marks`,
  `POST /api/v1/examinations/{id}/publish`,
  `GET /api/v1/examinations/my-results`
- `GET/POST /api/v1/timetable`, `PATCH/DELETE /api/v1/timetable/{entry_id}`
- `GET /api/v1/notifications`, `PATCH /api/v1/notifications/{id}/read`,
  `POST /api/v1/notifications/broadcast`

Apply database changes with `python -m alembic upgrade head` before starting
the backend.

To use Supabase as the managed PostgreSQL host, set the backend's
`DATABASE_URL` to the PostgreSQL connection string from the Supabase project and
apply schema changes with Alembic. The application continues using FastAPI,
SQLAlchemy, its existing JWT authentication, and PostgreSQL migrations; it does
not require Supabase Auth or the Supabase JavaScript SDK. Keep database
credentials only in the backend environment, never in `NEXT_PUBLIC_*` values.
Choose a Supabase connection mode compatible with the backend host and its
networking, and use the provider's SSL requirements.

Apply the Phase 7 migration (`20261201_0009`) with the existing migration
command before using the public content APIs.

Apply migrations before starting the API:

```powershell
cd backend
python -m alembic upgrade head
python -m app.bootstrap_admin
```

Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and
`SMTP_FROM_EMAIL` in `backend\.env` for password reset delivery. Password reset
requests return a service-unavailable error until delivery is configured.

Auth routes are under `/api/v1/auth`: `/login`, `/refresh`, `/logout`,
`/forgot-password`, `/reset-password`, and `/me`. Super-admin user management is
under `/api/v1/users`. After signing in as `SUPER_ADMIN`, use
**User accounts** in the portal navigation to create accounts and view the
account directory. New accounts require a password of at least 8 characters;
share initial passwords only through a secure channel. The API does not send
account invitations or initial passwords by email.

## Local development

Start PostgreSQL:

```powershell
docker compose up -d postgres
```

Create the backend environment file and replace the development JWT secret with a random value of at least 32 characters:

```powershell
Copy-Item backend\.env.example backend\.env
```

Start the backend:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m uvicorn app.main:app --reload
```

The backend exposes `/api/v1/health` for liveness and `/api/v1/health/ready` for database readiness.

Start the frontend:

```powershell
cd frontend
npm install
npm run dev
```
