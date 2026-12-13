from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse

from billing.models import Client, Invoice, LineItem

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 14)


@pytest.fixture
def invoice():
    client = Client.objects.create(name="Nile Logistics", email="billing@nile.example")
    invoice = Invoice.create_invoice(client, due_date=TODAY + timedelta(days=30), issue_date=TODAY)
    LineItem.objects.create(
        invoice=invoice, description="Audit", quantity=Decimal("1"),
        unit_price=Decimal("1000.00"), position=0,
    )
    return invoice


def test_list_page_shows_invoices(client, invoice):
    response = client.get(reverse("invoice-list"))
    assert response.status_code == 200
    assert invoice.number.encode() in response.content


def test_status_filter_returns_a_fragment(client, invoice):
    response = client.get(reverse("invoice-list"), {"status": "draft"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert b"<html" not in response.content
    assert invoice.number.encode() in response.content

    response = client.get(reverse("invoice-list"), {"status": "paid"}, HTTP_HX_REQUEST="true")
    assert invoice.number.encode() not in response.content


def test_create_an_invoice(client):
    client_row = Client.objects.create(name="Delta Foods")
    response = client.post(
        reverse("invoice-new"),
        {
            "client": client_row.pk,
            "issue_date": TODAY.isoformat(),
            "due_date": (TODAY + timedelta(days=30)).isoformat(),
            "tax_rate": "14.00",
            "notes": "",
        },
    )
    assert response.status_code == 302
    created = Invoice.objects.get(client=client_row)
    assert created.number.startswith("INV-")


def test_add_a_line_item_over_htmx(client, invoice):
    response = client.post(
        reverse("item-add", args=[invoice.pk]),
        {"description": "Travel", "quantity": "2", "unit_price": "250.00"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert b"Travel" in response.content
    assert b"1500.00" in response.content  # 1000 + 500 subtotal
    assert invoice.items.count() == 2


def test_a_sent_invoice_refuses_new_line_items(client, invoice):
    invoice.move_to(Invoice.Status.SENT)
    response = client.post(
        reverse("item-add", args=[invoice.pk]),
        {"description": "Late addition", "quantity": "1", "unit_price": "10.00"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 422
    assert b"Only a draft invoice can be edited" in response.content
    assert invoice.items.count() == 1


def test_removing_a_line_item_updates_the_totals(client, invoice):
    item = invoice.items.first()
    response = client.post(reverse("item-delete", args=[item.pk]), HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert b"No line items yet" in response.content


def test_status_change_over_htmx_returns_the_row(client, invoice):
    response = client.post(
        reverse("invoice-status", args=[invoice.pk]),
        {"status": "sent"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert b"<tr" in response.content
    invoice.refresh_from_db()
    assert invoice.status == Invoice.Status.SENT


def test_illegal_status_change_reports_the_problem(client, invoice):
    response = client.post(
        reverse("invoice-status", args=[invoice.pk]),
        {"status": "paid"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert b"cannot go from" in response.content
    invoice.refresh_from_db()
    assert invoice.status == Invoice.Status.DRAFT


def test_adding_a_client(client):
    response = client.post(reverse("client-add"), {"name": "Delta Foods", "email": ""})
    assert response.status_code == 302
    assert Client.objects.filter(name="Delta Foods").exists()
