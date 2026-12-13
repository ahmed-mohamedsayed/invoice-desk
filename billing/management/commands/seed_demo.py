from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from billing.models import Client, Invoice, LineItem


class Command(BaseCommand):
    help = "Seed clients and a few invoices in different states"

    def handle(self, *args, **options):
        LineItem.objects.all().delete()
        Invoice.objects.all().delete()
        Client.objects.all().delete()

        today = timezone.localdate()
        clients = [
            Client.objects.create(name="Nile Logistics", email="billing@nile.example"),
            Client.objects.create(name="Cairo Design Studio", email="hello@cairod.example"),
            Client.objects.create(name="Delta Foods", email="accounts@delta.example"),
        ]

        draft = Invoice.create_invoice(clients[0], due_date=today + timedelta(days=30))
        LineItem.objects.create(
            invoice=draft, description="Warehouse stock audit", quantity=Decimal("2"),
            unit_price=Decimal("1800.00"), position=0,
        )
        LineItem.objects.create(
            invoice=draft, description="Travel to Alexandria", quantity=Decimal("1"),
            unit_price=Decimal("450.75"), position=1,
        )

        sent = Invoice.create_invoice(clients[1], due_date=today + timedelta(days=7))
        LineItem.objects.create(
            invoice=sent, description="Brand identity workshop", quantity=Decimal("3"),
            unit_price=Decimal("1200.00"), position=0,
        )
        sent.move_to(Invoice.Status.SENT)

        late = Invoice.create_invoice(
            clients[2], due_date=today - timedelta(days=9), issue_date=today - timedelta(days=39)
        )
        LineItem.objects.create(
            invoice=late, description="Cold chain report", quantity=Decimal("1"),
            unit_price=Decimal("5400.00"), position=0,
        )
        late.move_to(Invoice.Status.SENT)

        paid = Invoice.create_invoice(clients[0], due_date=today - timedelta(days=2))
        LineItem.objects.create(
            invoice=paid, description="Monthly retainer", quantity=Decimal("1"),
            unit_price=Decimal("9000.00"), position=0,
        )
        paid.move_to(Invoice.Status.SENT)
        paid.move_to(Invoice.Status.PAID)

        self.stdout.write(f"seeded {Invoice.objects.count()} invoices")
