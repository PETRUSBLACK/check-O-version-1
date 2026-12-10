from django.urls import path

from . import views

urlpatterns = [
    path("salon/profile/", views.ProfileView.as_view(), name="salon-profile"),
    path("salon/staff/", views.StaffListView.as_view(), name="salon-staff"),
    path("salon/staff/<uuid:pk>/", views.StaffDetailView.as_view(), name="salon-staff-detail"),
    path("salon/staff/<uuid:pk>/commissions/", views.StaffCommissionView.as_view(), name="salon-staff-commissions"),
    path("salon/services/", views.ServiceListView.as_view(), name="salon-services"),
    path("salon/services/<uuid:pk>/", views.ServiceDetailView.as_view(), name="salon-service-detail"),
    path("salon/jobs/", views.JobListView.as_view(), name="salon-jobs"),
    path("salon/jobs/<uuid:pk>/void/", views.JobVoidView.as_view(), name="salon-job-void"),
    path("salon/summary/", views.SummaryView.as_view(), name="salon-summary"),
    path("salon/close/", views.CloseView.as_view(), name="salon-close"),
    path("salon/expenses/", views.ExpenseListView.as_view(), name="salon-expenses"),
    path("salon/expenses/<uuid:pk>/void/", views.ExpenseVoidView.as_view(), name="salon-expense-void"),
    path("salon/pay/", views.PayView.as_view(), name="salon-pay"),
    path("salon/report/", views.ReportView.as_view(), name="salon-report"),
    path("salon/activity/", views.ActivityView.as_view(), name="salon-activity"),
    path("salon/staff/<uuid:pk>/login/", views.StaffLoginView.as_view(), name="salon-staff-login"),
    path("salon/my/", views.MyDashboardView.as_view(), name="salon-my"),
    path("salon/my/catalog/", views.MyCatalogView.as_view(), name="salon-my-catalog"),
    path("salon/my/sell/", views.MySellView.as_view(), name="salon-my-sell"),
    path("salon/stock/", views.StockListView.as_view(), name="salon-stock"),
    path("salon/stock/<uuid:pk>/", views.StockDetailView.as_view(), name="salon-stock-detail"),
    path("salon/stock/<uuid:pk>/restock/", views.StockRestockView.as_view(), name="salon-stock-restock"),
    path("salon/stock/<uuid:pk>/count/", views.StockCountView.as_view(), name="salon-stock-count"),
]
