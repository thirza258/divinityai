from django.urls import path

from .views import (
    AccountDeleteView, ConversationDetailView, ConversationListView,
    EmailResendView, EmailVerificationView, LoginView, LogoutView,
    MemoryDetailView, MemoryListView, PasswordResetConfirmView,
    PasswordResetRequestView, ProfileView, RegisterView,
    RevokeOtherSessionsView, SessionDetailView, SessionListView, SessionView,
)

urlpatterns = [
    path('auth/session', SessionView.as_view()),
    path('auth/register', RegisterView.as_view()),
    path('auth/login', LoginView.as_view()),
    path('auth/logout', LogoutView.as_view()),
    path('auth/profile', ProfileView.as_view()),
    path('auth/email/verify', EmailVerificationView.as_view()),
    path('auth/email/resend', EmailResendView.as_view()),
    path('auth/password/reset', PasswordResetRequestView.as_view()),
    path('auth/password/reset/confirm', PasswordResetConfirmView.as_view()),
    path('auth/sessions', SessionListView.as_view()),
    path('auth/sessions/revoke-others', RevokeOtherSessionsView.as_view()),
    path('auth/sessions/<str:session_id>', SessionDetailView.as_view()),
    path('auth/account', AccountDeleteView.as_view()),
    path('conversations', ConversationListView.as_view()),
    path('conversations/<uuid:pk>', ConversationDetailView.as_view()),
    path('memories', MemoryListView.as_view()),
    path('memories/<uuid:pk>', MemoryDetailView.as_view()),
]
