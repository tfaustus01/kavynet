from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import MemberLoginForm, StaffLoginForm

urlpatterns = [
    path('', views.home, name='home'),
    path(
        'login/',
        auth_views.LoginView.as_view(
            template_name='website/login.html',
            authentication_form=MemberLoginForm,
        ),
        name='login',
    ),
    path(
        'logout/',
        auth_views.LogoutView.as_view(next_page='home'),
        name='logout',
    ),
    path(
        'staff/login/',
        auth_views.LoginView.as_view(
            template_name='website/staff_login.html',
            authentication_form=StaffLoginForm,
            redirect_authenticated_user=True,
            next_page='staff_dashboard',
        ),
        name='staff_login',
    ),
    path('staff/dashboard/', views.staff_dashboard, name='staff_dashboard'),
    path(
        'staff/financial-reports/',
        views.staff_financial_reports,
        name='staff_financial_reports',
    ),
    path(
        'staff/members/',
        views.staff_member_directory,
        name='staff_member_directory',
    ),
    path(
        'staff/pending-registrations/',
        views.staff_pending_registrations,
        name='staff_pending_registrations',
    ),
    path(
        'staff/pending-registrations/<int:user_id>/<str:decision>/',
        views.staff_registration_decision,
        name='staff_registration_decision',
    ),
    path('staff/system-health/', views.staff_system_health, name='staff_system_health'),
    path('about/', views.about, name='about'),
    path('about/<slug:section_slug>/', views.about_section, name='about_section'),
    path('register/', views.register, name='register'),
    path('registration/pending/', views.registration_pending, name='registration_pending'),
    path('registration/status/', views.registration_status, name='registration_status'),
    path('member-card/download/', views.member_card_image, name='member_card_image'),
    path('messages/', views.member_chat, name='member_chat'),
    path('messages/<int:user_id>/', views.member_chat_thread, name='member_chat_thread'),
    path('messages/<int:user_id>/updates/', views.member_chat_updates, name='member_chat_updates'),
    path('messages/<int:user_id>/typing/', views.member_chat_typing, name='member_chat_typing'),
    path('messages/reactions/<int:message_id>/', views.member_chat_reaction, name='member_chat_reaction'),
    path('messages/edit/<int:message_id>/', views.member_chat_edit, name='member_chat_edit'),
    path('messages/delete/<int:message_id>/', views.member_chat_delete, name='member_chat_delete'),
    path('messages/search/', views.member_chat_search, name='member_chat_search'),
    path('messages/calls/start/<int:user_id>/', views.member_chat_call_start, name='member_chat_call_start'),
    path('messages/calls/<int:call_id>/status/', views.member_chat_call_status, name='member_chat_call_status'),
    path('messages/calls/<int:call_id>/answer/', views.member_chat_call_answer, name='member_chat_call_answer'),
    path('messages/calls/<int:call_id>/end/', views.member_chat_call_end, name='member_chat_call_end'),
    path('messages/calls/<int:call_id>/signal/', views.member_chat_call_signal, name='member_chat_call_signal'),
    path('messages/calls/<int:call_id>/signals/', views.member_chat_call_signals, name='member_chat_call_signals'),
    path('announcements/', views.announcements, name='announcements'),
    path('staff/', views.staff, name='staff'),
    path('activities/', views.activities, name='activities'),
    path('technology/', views.technology, name='technology'),
    path('impact/', views.impact, name='impact'),
    path('contact/', views.contact, name='contact'),
]