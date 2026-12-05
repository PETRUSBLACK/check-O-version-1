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
]
