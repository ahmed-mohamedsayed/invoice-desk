# Invoice desk

Invoicing for a small studio: clients, draft invoices, line items, tax, and a
status machine that only allows the moves that make sense. Django plus HTMX, so
adding a line updates the totals without a page load.

```
INV-2026-0004   Nile Logistics   due 13 Jan 2027
  Audit       1 x 1000.00  = 1000.00
  Travel      2 x  250.00  =  500.00
  Subtotal 1500.00   Tax (14%) 210.00   Total 1710.00
```

## The parts worth reading

**Money that reconciles.** Each line total is rounded to two places *before* it
is summed, so the printed total is always the sum of the printed lines. Tax is
computed on that subtotal and rounded once. The alternative - summing unrounded
values and rounding at the end - produces invoices whose lines do not add up to
the total, which is the kind of bug a client notices before you do.

**Sequential numbering.** `INV-<year>-0001`, taken inside a transaction, with a
unique constraint on the column as the backstop. Numbers are per year, so a new
year starts at 0001 without a migration or a settings change.

**A status machine, not a free-text field.** `draft -> sent -> paid`, anything can
be voided until it is paid, and a paid invoice is final. Sending requires at least
one line item, because an empty invoice is always a mistake. Line items are only
editable while the invoice is a draft.

**Overdue is computed.** An invoice is overdue when it has been sent and the due
date has passed; nothing writes an "overdue" flag to the database, so the answer
is right the morning after the due date without a cron job.

## Data model

```
Client     name, email
Invoice    number, client, issue_date, due_date, tax_rate, status, paid_at
LineItem   invoice, description, quantity, unit_price, position
```

## Screens

| Page | What it does |
| --- | --- |
| `/` | Counters (draft, sent, paid, overdue, outstanding), status filter, invoice table with a per-row status dropdown, and a client form |
| `/invoices/new/` | Create a draft; the number is assigned on save |
| `/invoices/<id>/` | Invoice, status control, line items with subtotal/tax/total, add-line form |
| `POST /invoices/<id>/items/` | Add a line, returns the items panel with new totals |
| `POST /items/<id>/delete/` | Remove a line, returns the items panel |
| `POST /invoices/<id>/status/` | Move the invoice, returns the row (or a redirect without HTMX) |

## Running it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

The seed creates three clients and four invoices: a draft, a sent one, one nine
days overdue, and a paid one.

## Tests

```bash
pytest
```

21 tests:

- numbering: sequential within a year, restarting in a new year;
- money: a line total rounded before it is summed, a full invoice with tax
  (2850.75 + 399.11 = 3249.86), and a zero-rated invoice;
- the status machine: an empty invoice cannot be sent, a draft cannot jump to
  paid, sent-then-paid records the date, a paid invoice is final, and only drafts
  are editable;
- overdue: only when sent and past due, the day count, and paid invoices never
  overdue;
- the views: listing, the status filter returning a fragment, creating an
  invoice, adding and removing lines over HTMX with the totals updating, a sent
  invoice refusing edits with a 422, an illegal status change reporting why, and
  adding a client.

## Layout

```
config/                 settings, urls
billing/models.py       Client, Invoice, LineItem; numbering, totals, status machine
billing/views.py        list, detail, HTMX endpoints
billing/templates/      base, list, row, detail, items panel
billing/tests/          model and view tests
```

## What I would do next

- Credit notes: a negative invoice that references the original, instead of
  editing history.
- A PDF export with the same numbers the screen shows.
- Sending by email with a public, expiring link to view the invoice.

## بالعربي

برنامج فواتير صغير بـ Django وHTMX: عملاء، فواتير مسودة، بنود، ضريبة، وحالة الفاتورة بتتغير بترتيب محدد.

أهم حاجتين: الأول الفلوس، كل بند بيتقرب لرقمين عشريين قبل ما يتجمع، فاللي مكتوب في الفاتورة بيطابق المجموع بالظبط، والضريبة بتتحسب على المجموع ده مرة واحدة. التاني الترقيم: `INV-2026-0001` وبيزيد لوحده، والرقم بيتاخد جوه ترانساكشن وفيه قيد unique في قاعدة البيانات كضمان.

الحالة ماشية draft ثم sent ثم paid، وأي فاتورة ممكن تتلغي قبل الدفع، والمدفوعة نهائية. مش ممكن تبعت فاتورة فاضية، والبنود بتتعدل في المسودة بس. التأخير بيتحسب من تاريخ الاستحقاق مش متخزن.

التشغيل:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

الاختبارات بـ `pytest` (21 اختبار).
