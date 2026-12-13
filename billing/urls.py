from django.urls import path

from . import views

urlpatterns = [
    path("", views.invoice_list, name="invoice-list"),
    path("invoices/new/", views.invoice_new, name="invoice-new"),
    path("invoices/<int:pk>/", views.invoice_detail, name="invoice-detail"),
    path("invoices/<int:pk>/items/", views.item_add, name="item-add"),
    path("invoices/<int:pk>/status/", views.invoice_status, name="invoice-status"),
    path("items/<int:pk>/delete/", views.item_delete, name="item-delete"),
    path("clients/add/", views.client_add, name="client-add"),
]
