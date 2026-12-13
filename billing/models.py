"""Invoices: line items, tax, totals and a status machine.

Two things are easy to get wrong and both are handled here rather than in a view:

* money. Every amount is Decimal, every line total is rounded to two places
  before it is summed, and the tax is computed on that sum - so the printed
  total is always the sum of the printed lines plus the printed tax;
* numbering. Invoice numbers are sequential per year and unique, and the number
  is taken inside a transaction so two invoices cannot claim the same one.
"""
from decimal import Decimal, ROUND_HALF_UP

from django.db import models, transaction
from django.db.models import Max
from django.utils import timezone

TWO_PLACES = Decimal("0.01")


def money(value):
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class Client(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Invoice(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        PAID = "paid", "Paid"
        VOID = "void", "Void"

    number = models.CharField(max_length=24, unique=True)
    client = models.ForeignKey(Client, related_name="invoices", on_delete=models.PROTECT)
    issue_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField()
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("14.00"))
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    notes = models.TextField(blank=True)
    paid_at = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-issue_date", "-id"]

    def __str__(self):
        return self.number

    @classmethod
    def next_number(cls, year=None):
        year = year or timezone.localdate().year
        prefix = f"INV-{year}-"
        last = (
            Invoice.objects.filter(number__startswith=prefix)
            .aggregate(last=Max("number"))
            .get("last")
        )
        sequence = int(last.rsplit("-", 1)[1]) + 1 if last else 1
        return f"{prefix}{sequence:04d}"

    @classmethod
    def create_invoice(cls, client, due_date, tax_rate=Decimal("14.00"), issue_date=None, notes=""):
        issue_date = issue_date or timezone.localdate()
        with transaction.atomic():
            number = cls.next_number(issue_date.year)
            return cls.objects.create(
                number=number,
                client=client,
                issue_date=issue_date,
                due_date=due_date,
                tax_rate=tax_rate,
                notes=notes,
            )

    # --- money -----------------------------------------------------------
    def subtotal(self):
        return money(sum((item.total() for item in self.items.all()), Decimal("0.00")))

    def tax(self):
        return money(self.subtotal() * self.tax_rate / Decimal("100"))

    def total(self):
        return money(self.subtotal() + self.tax())

    # --- status ----------------------------------------------------------
    ALLOWED = {
        Status.DRAFT: {Status.SENT, Status.VOID},
        Status.SENT: {Status.PAID, Status.VOID},
        Status.PAID: set(),
        Status.VOID: set(),
    }

    def can_move_to(self, status):
        return status in self.ALLOWED[self.status]

    def move_to(self, status):
        if not self.can_move_to(status):
            raise ValueError(f"an invoice cannot go from {self.status} to {status}")
        if status == self.Status.SENT and not self.items.exists():
            raise ValueError("add at least one line item before sending")
        self.status = status
        if status == self.Status.PAID:
            self.paid_at = timezone.localdate()
        self.save(update_fields=["status", "paid_at"])
        return self

    def is_editable(self):
        return self.status == self.Status.DRAFT

    def is_overdue(self, as_of=None):
        as_of = as_of or timezone.localdate()
        return self.status == self.Status.SENT and as_of > self.due_date

    def days_overdue(self, as_of=None):
        as_of = as_of or timezone.localdate()
        return max(0, (as_of - self.due_date).days) if self.is_overdue(as_of) else 0


class LineItem(models.Model):
    invoice = models.ForeignKey(Invoice, related_name="items", on_delete=models.CASCADE)
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("1"))
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.description

    def total(self):
        return money(self.quantity * self.unit_price)
