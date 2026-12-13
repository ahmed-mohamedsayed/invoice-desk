from datetime import date, timedelta
from decimal import Decimal

import pytest

from billing.models import Client, Invoice, LineItem

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 14)


@pytest.fixture
def client():
    return Client.objects.create(name="Nile Logistics", email="billing@nile.example")


def make_invoice(client, **kwargs):
    return Invoice.create_invoice(
        client, due_date=kwargs.pop("due_date", TODAY + timedelta(days=30)),
        issue_date=kwargs.pop("issue_date", TODAY), **kwargs
    )


def add_item(invoice, description="Audit", quantity="1", price="100.00"):
    return LineItem.objects.create(
        invoice=invoice, description=description, quantity=Decimal(quantity),
        unit_price=Decimal(price), position=invoice.items.count(),
    )


def test_numbers_are_sequential_per_year(client):
    first = make_invoice(client)
    second = make_invoice(client)
    assert first.number == "INV-2026-0001"
    assert second.number == "INV-2026-0002"


def test_numbering_restarts_each_year(client):
    old = make_invoice(client, issue_date=date(2025, 12, 20), due_date=date(2026, 1, 10))
    new = make_invoice(client)
    assert old.number == "INV-2025-0001"
    assert new.number == "INV-2026-0001"


def test_line_total_is_rounded_before_it_is_summed(client):
    invoice = make_invoice(client)
    # 2.5 * 3.33 = 8.325, which must print and add as 8.33
    add_item(invoice, quantity="2.5", price="3.33")
    assert invoice.items.first().total() == Decimal("8.33")
    assert invoice.subtotal() == Decimal("8.33")


def test_totals_add_up(client):
    invoice = make_invoice(client, tax_rate=Decimal("14.00"))
    add_item(invoice, "Design", "2", "1200.00")
    add_item(invoice, "Travel", "1", "450.75")

    assert invoice.subtotal() == Decimal("2850.75")
    assert invoice.tax() == Decimal("399.11")  # 2850.75 * 0.14 = 399.105 -> 399.11
    assert invoice.total() == Decimal("3249.86")


def test_zero_rated_invoice_has_no_tax(client):
    invoice = make_invoice(client, tax_rate=Decimal("0.00"))
    add_item(invoice, "Retainer", "1", "9000.00")
    assert invoice.tax() == Decimal("0.00")
    assert invoice.total() == Decimal("9000.00")


def test_an_empty_invoice_cannot_be_sent(client):
    invoice = make_invoice(client)
    with pytest.raises(ValueError):
        invoice.move_to(Invoice.Status.SENT)


def test_a_draft_cannot_be_paid_directly(client):
    invoice = make_invoice(client)
    add_item(invoice)
    with pytest.raises(ValueError):
        invoice.move_to(Invoice.Status.PAID)


def test_sent_then_paid_records_the_payment_date(client):
    invoice = make_invoice(client)
    add_item(invoice)
    invoice.move_to(Invoice.Status.SENT)
    invoice.move_to(Invoice.Status.PAID)
    assert invoice.status == Invoice.Status.PAID
    assert invoice.paid_at is not None


def test_a_paid_invoice_is_final(client):
    invoice = make_invoice(client)
    add_item(invoice)
    invoice.move_to(Invoice.Status.SENT)
    invoice.move_to(Invoice.Status.PAID)
    with pytest.raises(ValueError):
        invoice.move_to(Invoice.Status.VOID)


def test_only_drafts_are_editable(client):
    invoice = make_invoice(client)
    add_item(invoice)
    assert invoice.is_editable() is True
    invoice.move_to(Invoice.Status.SENT)
    assert invoice.is_editable() is False


def test_overdue_only_when_sent_and_past_due(client):
    invoice = make_invoice(client, due_date=TODAY - timedelta(days=5))
    add_item(invoice)
    assert invoice.is_overdue(TODAY) is False  # still a draft
    invoice.move_to(Invoice.Status.SENT)
    assert invoice.is_overdue(TODAY) is True
    assert invoice.days_overdue(TODAY) == 5


def test_paid_invoices_are_never_overdue(client):
    invoice = make_invoice(client, due_date=TODAY - timedelta(days=5))
    add_item(invoice)
    invoice.move_to(Invoice.Status.SENT)
    invoice.move_to(Invoice.Status.PAID)
    assert invoice.is_overdue(TODAY) is False
