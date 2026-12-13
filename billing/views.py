from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ClientForm, InvoiceForm, LineItemForm, StatusForm
from .models import Client, Invoice, LineItem


def _is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def invoice_list(request):
    status = request.GET.get("status", "all")
    invoices = Invoice.objects.select_related("client")
    if status in dict(Invoice.Status.choices):
        invoices = invoices.filter(status=status)
    today = timezone.localdate()
    all_invoices = list(Invoice.objects.select_related("client"))
    counters = {
        "count": len(all_invoices),
        "draft": sum(1 for i in all_invoices if i.status == Invoice.Status.DRAFT),
        "sent": sum(1 for i in all_invoices if i.status == Invoice.Status.SENT),
        "paid": sum(1 for i in all_invoices if i.status == Invoice.Status.PAID),
        "overdue": sum(1 for i in all_invoices if i.is_overdue(today)),
        "outstanding": sum(
            (i.total() for i in all_invoices if i.status == Invoice.Status.SENT), start=0
        ),
    }
    context = {
        "invoices": invoices,
        "counters": counters,
        "status": status,
        "statuses": Invoice.Status.choices,
        "today": today,
        "client_form": ClientForm(),
        "clients": Client.objects.all(),
    }
    template = "billing/_invoice_table.html" if _is_htmx(request) else "billing/invoice_list.html"
    return render(request, template, context)


@require_POST
def client_add(request):
    form = ClientForm(request.POST)
    if form.is_valid():
        form.save()
    return redirect("invoice-new")


def invoice_new(request):
    if request.method == "POST":
        form = InvoiceForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            invoice = Invoice.create_invoice(
                client=data["client"],
                due_date=data["due_date"],
                tax_rate=data["tax_rate"],
                issue_date=data["issue_date"],
                notes=data["notes"],
            )
            return redirect("invoice-detail", pk=invoice.pk)
    else:
        form = InvoiceForm()
    return render(
        request,
        "billing/invoice_new.html",
        {"form": form, "clients": Client.objects.all(), "client_form": ClientForm()},
    )


def _items_context(invoice, item_form=None):
    return {
        "invoice": invoice,
        "items": invoice.items.all(),
        "item_form": item_form or LineItemForm(),
        "subtotal": invoice.subtotal(),
        "tax": invoice.tax(),
        "total": invoice.total(),
        "today": timezone.localdate(),
    }


def invoice_detail(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    return render(request, "billing/invoice_detail.html", _items_context(invoice))


@require_POST
def item_add(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    if not invoice.is_editable():
        return render(
            request,
            "billing/_items.html",
            {**_items_context(invoice), "error": "Only a draft invoice can be edited."},
            status=422,
        )
    form = LineItemForm(request.POST)
    if form.is_valid():
        item = form.save(commit=False)
        item.invoice = invoice
        item.position = invoice.items.count()
        item.save()
        return render(request, "billing/_items.html", _items_context(invoice))
    return render(
        request, "billing/_items.html", {**_items_context(invoice, form)}, status=422
    )


@require_POST
def item_delete(request, pk):
    item = get_object_or_404(LineItem, pk=pk)
    invoice = item.invoice
    if invoice.is_editable():
        item.delete()
    return render(request, "billing/_items.html", _items_context(invoice))


@require_POST
def invoice_status(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    form = StatusForm(request.POST)
    error = None
    if form.is_valid():
        try:
            invoice.move_to(form.cleaned_data["status"])
        except ValueError as problem:
            error = str(problem)
    if not _is_htmx(request):
        return redirect("invoice-detail", pk=invoice.pk)
    return render(
        request,
        "billing/_invoice_row.html",
        {"invoice": invoice, "today": timezone.localdate(), "error": error},
    )
