import hashlib
import logging
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import (
    authenticate, get_user_model, login, logout, password_validation,
)
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from .models import Conversation, Memory, Profile
from .serializers import (
    AccountDeleteSerializer, AccountSerializer, ConversationSerializer,
    CredentialsSerializer, EmailVerifySerializer, MemorySerializer,
    MessageSerializer, PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer, RegistrationSerializer, account_data,
)

logger = logging.getLogger(__name__)

EMAIL_VERIFICATION_SALT = 'divinityai.email-verification'
EMAIL_VERIFICATION_MAX_AGE = 60 * 60 * 24 * 7


class AuthThrottle(SimpleRateThrottle):
    scope = 'account_auth'
    rate = '10/min'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': request.META.get('REMOTE_ADDR', '')}


class EmailThrottle(SimpleRateThrottle):
    scope = 'account_email'
    rate = '5/hour'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': request.META.get('REMOTE_ADDR', '')}


def _frontend_url(path: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}"


def _send_account_email(subject: str, body: str, recipient: str) -> bool:
    """Send an account email; a misconfigured relay must not break the request."""
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False)
        return True
    except Exception as exc:  # pragma: no cover - depends on deployment mail config
        logger.warning('Could not send account email: %s', exc)
        return False


def send_verification_email(user) -> bool:
    token = signing.dumps({'uid': user.pk, 'email': user.email}, salt=EMAIL_VERIFICATION_SALT)
    link = _frontend_url(f"/account.html?verify={quote(token)}")
    return _send_account_email(
        'Verify your DivinityAI email address',
        'Assalamu alaikum.\n\n'
        'Confirm your email address to finish setting up your DivinityAI account:\n\n'
        f'{link}\n\n'
        f'This link expires in {EMAIL_VERIFICATION_MAX_AGE // 86400} days. '
        'If you did not create this account, you can ignore this message.',
        user.email,
    )


def send_password_reset_email(user) -> bool:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = _frontend_url(f"/account.html?uid={quote(uid)}&token={quote(token)}")
    return _send_account_email(
        'Reset your DivinityAI password',
        'Assalamu alaikum.\n\n'
        'Someone requested a password reset for your DivinityAI account. '
        'If it was you, open this link and choose a new password:\n\n'
        f'{link}\n\n'
        'If you did not request a reset, no action is needed; your password has not changed.',
        user.email,
    )


def user_sessions(user):
    """Active database sessions belonging to *user*."""
    now = timezone.now()
    found = []
    for session_key, expire_date in Session.objects.filter(expire_date__gt=now).values_list(
        'session_key', 'expire_date',
    ):
        store = SessionStore(session_key=session_key)
        try:
            authenticated_id = store.get('_auth_user_id')
        except Exception:
            continue
        if str(authenticated_id) == str(user.pk):
            found.append((session_key, expire_date))
    return found


def session_public_id(session_key: str) -> str:
    return hashlib.sha256(session_key.encode('utf-8')).hexdigest()[:16]


def revoke_user_sessions(user, *, keep=None):
    removed = 0
    for session_key, _expire in user_sessions(user):
        if keep and session_key == keep:
            continue
        Session.objects.filter(session_key=session_key).delete()
        removed += 1
    return removed


@method_decorator(never_cache, name='dispatch')
class AccountAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


class SessionView(AccountAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'user': account_data(request.user) if request.user.is_authenticated else None,
            'csrf_token': get_token(request),
        })


# DRF only enforces CSRF for authenticated sessions. Login and registration
# must also enforce it before an anonymous visitor becomes authenticated.
@method_decorator(csrf_protect, name='dispatch')
class RegisterView(AccountAPIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            with transaction.atomic():
                user = get_user_model().objects.create_user(
                    username=data['email'], email=data['email'],
                    first_name=data['name'], password=data['password'],
                )
                Profile.objects.create(user=user)
        except IntegrityError:
            return Response({'detail': 'Unable to create an account with this email. Try signing in.'}, status=400)
        login(request, user)
        request.session['_session_created'] = timezone.now().isoformat()
        verification_sent = send_verification_email(user)
        return Response({
            'user': account_data(user), 'csrf_token': get_token(request),
            'verification_email_sent': verification_sent,
        }, status=201)


@method_decorator(csrf_protect, name='dispatch')
class LoginView(AccountAPIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        serializer = CredentialsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = authenticate(request, username=data['email'], password=data['password'])
        if user is None:
            return Response({'detail': 'Email or password is incorrect.'}, status=400)
        login(request, user)
        request.session['_session_created'] = timezone.now().isoformat()
        return Response({'user': account_data(user), 'csrf_token': get_token(request)})


class LogoutView(AccountAPIView):
    def post(self, request):
        logout(request)
        return Response({'user': None, 'csrf_token': get_token(request)})


class ProfileView(AccountAPIView):
    def patch(self, request):
        serializer = AccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            if 'name' in data:
                request.user.first_name = data['name']
                request.user.save(update_fields=['first_name'])
            if 'memory_enabled' in data:
                Profile.objects.update_or_create(user=request.user, defaults={'memory_enabled': data['memory_enabled']})
        return Response({'user': account_data(request.user)})


class HistoryPagination(PageNumberPagination):
    page_size = 30


class ConversationListView(AccountAPIView):
    def get(self, request):
        conversations = Conversation.objects.filter(user=request.user)
        search = request.query_params.get('search', '').strip()[:200]
        if search:
            conversations = conversations.filter(
                Q(title__icontains=search) | Q(messages__content__icontains=search)
            ).distinct()
        paginator = HistoryPagination()
        page = paginator.paginate_queryset(conversations, request)
        return paginator.get_paginated_response(ConversationSerializer(page, many=True).data)

    def delete(self, request):
        Conversation.objects.filter(user=request.user).delete()
        return Response(status=204)


class ConversationDetailView(AccountAPIView):
    def get_conversation(self, request, pk):
        return get_object_or_404(Conversation, pk=pk, user=request.user)

    def get(self, request, pk):
        conversation = self.get_conversation(request, pk)
        return Response({
            **ConversationSerializer(conversation).data,
            'messages': MessageSerializer(conversation.messages.all(), many=True).data,
        })

    def patch(self, request, pk):
        serializer = ConversationSerializer(self.get_conversation(request, pk), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        self.get_conversation(request, pk).delete()
        return Response(status=204)


class MemoryListView(AccountAPIView):
    def get(self, request):
        return Response(MemorySerializer(Memory.objects.filter(user=request.user), many=True).data)

    def post(self, request):
        serializer = MemorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            # Serialize changes per account on databases supporting row locks.
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if Memory.objects.filter(user=request.user).count() >= 20:
                raise ValidationError({'detail': 'You can save up to 20 memories. Remove one before adding another.'})
            serializer.save(user=request.user)
        return Response(serializer.data, status=201)

    def delete(self, request):
        Memory.objects.filter(user=request.user).delete()
        return Response(status=204)


class MemoryDetailView(AccountAPIView):
    def patch(self, request, pk):
        memory = get_object_or_404(Memory, pk=pk, user=request.user)
        serializer = MemorySerializer(memory, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        get_object_or_404(Memory, pk=pk, user=request.user).delete()
        return Response(status=204)


@method_decorator(csrf_protect, name='dispatch')
class EmailVerificationView(AccountAPIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = EmailVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            payload = signing.loads(
                serializer.validated_data['token'],
                salt=EMAIL_VERIFICATION_SALT,
                max_age=EMAIL_VERIFICATION_MAX_AGE,
            )
            user = get_user_model().objects.get(pk=payload['uid'], is_active=True)
        except (signing.BadSignature, signing.SignatureExpired, KeyError, ValueError,
                get_user_model().DoesNotExist):
            return Response({'detail': 'This verification link is invalid or has expired.'}, status=400)
        if payload.get('email') and user.email.lower() != str(payload['email']).lower():
            return Response({'detail': 'This verification link no longer matches the account email.'}, status=400)
        profile, _ = Profile.objects.get_or_create(user=user)
        if not profile.email_verified:
            profile.email_verified = True
            profile.email_verified_at = timezone.now()
            profile.save(update_fields=['email_verified', 'email_verified_at'])
        return Response({'detail': 'Email verified.', 'email': user.email})


class EmailResendView(AccountAPIView):
    throttle_classes = [EmailThrottle]

    def post(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        if profile.email_verified:
            return Response({'detail': 'This email is already verified.'}, status=400)
        sent = send_verification_email(request.user)
        return Response({'detail': 'Verification email sent.' if sent else
                         'The verification email could not be sent right now. Please try again later.',
                         'sent': sent})


@method_decorator(csrf_protect, name='dispatch')
class PasswordResetRequestView(AccountAPIView):
    permission_classes = [AllowAny]
    throttle_classes = [EmailThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = get_user_model().objects.filter(
            email__iexact=serializer.validated_data['email'], is_active=True,
        ).first()
        if user and user.has_usable_password():
            send_password_reset_email(user)
        # The same response whether or not the address belongs to an account.
        return Response({'detail': 'If an account exists for that address, a reset link has been sent.'})


@method_decorator(csrf_protect, name='dispatch')
class PasswordResetConfirmView(AccountAPIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            uid = force_str(urlsafe_base64_decode(data['uid']))
            user = get_user_model().objects.get(pk=uid, is_active=True)
        except (ValueError, TypeError, OverflowError, get_user_model().DoesNotExist):
            user = None
        if user is None or not default_token_generator.check_token(user, data['token']):
            return Response({'detail': 'This password reset link is invalid or has expired.'}, status=400)
        try:
            password_validation.validate_password(data['password'], user)
        except DjangoValidationError as exc:
            raise ValidationError({'password': exc.messages})
        user.set_password(data['password'])
        user.save(update_fields=['password'])
        # A password reset revokes every existing session for the account.
        revoke_user_sessions(user)
        return Response({'detail': 'Password updated. Sign in with your new password.'})


class SessionListView(AccountAPIView):
    def get(self, request):
        current_key = request.session.session_key
        sessions = []
        for session_key, expire_date in user_sessions(request.user):
            store = SessionStore(session_key=session_key)
            created = store.get('_session_created')
            sessions.append({
                'id': session_public_id(session_key),
                'current': session_key == current_key,
                'expires_at': expire_date,
                'created_at': created,
            })
        sessions.sort(key=lambda item: item['current'], reverse=True)
        return Response({'sessions': sessions, 'count': len(sessions)})


class SessionDetailView(AccountAPIView):
    def delete(self, request, session_id):
        current_key = request.session.session_key
        for session_key, _expire in user_sessions(request.user):
            if session_public_id(session_key) != session_id:
                continue
            Session.objects.filter(session_key=session_key).delete()
            if session_key == current_key:
                logout(request)
            return Response(status=204)
        return Response({'detail': 'Session not found.'}, status=404)


class RevokeOtherSessionsView(AccountAPIView):
    def post(self, request):
        removed = revoke_user_sessions(request.user, keep=request.session.session_key)
        return Response({'revoked': removed})


class AccountDeleteView(AccountAPIView):
    def delete(self, request):
        serializer = AccountDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data['password']):
            return Response({'detail': 'Password is incorrect.'}, status=400)
        user = request.user
        revoke_user_sessions(user)
        logout(request)
        user.delete()
        return Response(status=204)
