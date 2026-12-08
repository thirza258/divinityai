import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import hijri, inheritance, prayer, qibla, zakat
from .models import UtilityCalculation, UtilityPreference
from .serializers import (
    CalculationSerializer, HijriConversionSerializer, HijriMonthSerializer, HijriQuerySerializer,
    InheritanceInputSerializer, PrayerMonthQuerySerializer, PrayerQuerySerializer, PreferenceSerializer,
    QiblaQuerySerializer, ZakatInputSerializer,
)

MAX_SAVED_CALCULATIONS = 100
INHERITANCE_DISABLED = {
    'detail': 'The inheritance calculator is not yet available — it requires review by qualified specialists.',
    'enabled': False,
}


def inheritance_enabled():
    """Read per request so the flag can change without a code change (off by default)."""
    value = getattr(settings, 'INHERITANCE_CALCULATOR_ENABLED', None)
    if value is None:
        value = os.getenv('INHERITANCE_CALCULATOR_ENABLED', 'false').lower() in ('true', '1', 'yes')
    return bool(value)


def run_calculation(kind, data):
    """Validate ``data`` and calculate on the server. Returns (stored input, result)."""
    if kind == 'zakat':
        serializer = ZakatInputSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        result = zakat.calculate(serializer.validated_data)
    else:
        serializer = InheritanceInputSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        currency = values.pop('currency')
        try:
            result = inheritance.calculate(**values)
        except inheritance.UnsupportedScenario as exc:
            raise ValidationError({
                'detail': 'This situation is outside the supported scenarios, so no shares were calculated. '
                          'Please consult a qualified specialist.',
                'code': 'unsupported_scenario',
                'reasons': exc.reasons,
                'supported_scope': inheritance.SUPPORTED_SCOPE,
            })
        result['currency'] = currency
    result['calculated_at'] = timezone.now().isoformat()
    return serializer.data, result


@method_decorator(never_cache, name='dispatch')
class UtilityAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


class ConfigView(UtilityAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        enabled = inheritance_enabled()
        return Response({
            'inheritance': {
                'enabled': enabled,
                'status': 'available (educational aid, unreviewed)' if enabled else INHERITANCE_DISABLED['detail'],
                'review_status': inheritance.REVIEW_STATUS,
                'supported_scope': inheritance.SUPPORTED_SCOPE,
                'circumstances': inheritance.CIRCUMSTANCES,
                'methodology': inheritance.METHODOLOGY,
            },
            'zakat': {
                'defaults': {
                    'nisab_gold_grams': str(zakat.DEFAULT_NISAB_GOLD_GRAMS),
                    'nisab_silver_grams': str(zakat.DEFAULT_NISAB_SILVER_GRAMS),
                    'rate': str(zakat.DEFAULT_RATE),
                },
                'methodology': zakat.METHODOLOGY,
                'assumptions': zakat.ASSUMPTIONS,
                'limitations': zakat.LIMITATIONS,
                'sources': zakat.SOURCES,
            },
            'prayer': {
                'methods': prayer.methods_catalogue(),
                'asr_schools': list(prayer.ASR_SCHOOLS),
                'high_latitude_rules': list(prayer.HIGH_LATITUDE_RULES),
                'note': prayer.METHOD_NOTE,
            },
            'qibla': {
                'kaaba': {'latitude': qibla.KAABA_LATITUDE, 'longitude': qibla.KAABA_LONGITUDE},
                'note': qibla.NOTE,
            },
            'hijri': hijri.conventions_catalogue(),
        })


class ZakatCalculateView(UtilityAPIView):
    permission_classes = [AllowAny]

    def post(self, request):
        return Response(run_calculation('zakat', request.data)[1])


class PrayerTimesView(UtilityAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        serializer = PrayerQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            return Response(prayer.calculate(
                data.get('date'), latitude=data['latitude'], longitude=data['longitude'],
                timezone_name=data.get('timezone') or None, method=data.get('method') or 'mwl',
                school=data.get('school') or 'standard', high_latitude=data.get('high_latitude') or None,
                fajr_angle=data.get('fajr_angle'), isha_angle=data.get('isha_angle'),
                isha_minutes=data.get('isha_minutes'), maghrib_angle=data.get('maghrib_angle'),
                maghrib_minutes=data.get('maghrib_minutes'),
            ))
        except prayer.CalculationError as exc:
            raise ValidationError({'detail': str(exc)})


class PrayerMonthView(UtilityAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        serializer = PrayerMonthQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            return Response(prayer.calculate_month(
                data['year'], data['month'], latitude=data['latitude'], longitude=data['longitude'],
                timezone_name=data.get('timezone') or None, method=data.get('method') or 'mwl',
                school=data.get('school') or 'standard', high_latitude=data.get('high_latitude') or None,
                fajr_angle=data.get('fajr_angle'), isha_angle=data.get('isha_angle'),
                isha_minutes=data.get('isha_minutes'), maghrib_angle=data.get('maghrib_angle'),
                maghrib_minutes=data.get('maghrib_minutes'),
            ))
        except prayer.CalculationError as exc:
            raise ValidationError({'detail': str(exc)})


class QiblaView(UtilityAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        serializer = QiblaQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            return Response(qibla.calculate(
                serializer.validated_data['latitude'], serializer.validated_data['longitude'],
            ))
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})


class HijriTodayView(UtilityAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        serializer = HijriQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            return Response(hijri.today_view(
                data.get('date'), convention=data.get('convention') or 'islamic-umalqura',
                adjustment=data.get('adjustment') or 0,
            ))
        except hijri.ConversionError as exc:
            raise ValidationError({'detail': str(exc)})


class HijriConvertView(UtilityAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        serializer = HijriConversionSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            if data.get('direction') == 'h2g':
                converted, method = hijri.hijri_to_gregorian(
                    data['year'], data['month'], data['day'],
                    data.get('convention') or 'islamic-umalqura', data.get('adjustment') or 0,
                )
                return Response({
                    'hijri': {'year': data['year'], 'month': data['month'], 'day': data['day'],
                              'month_name': hijri.MONTH_NAMES[data['month'] - 1],
                              'month_name_ar': hijri.MONTH_NAMES_AR[data['month'] - 1]},
                    'gregorian': converted.isoformat(),
                    'convention': data.get('convention'),
                    'adjustment_days': data.get('adjustment') or 0,
                    'calculated': True,
                    'method': method,
                    'note': hijri.NOTE,
                })
            target = data.get('date') or timezone.localdate()
            return Response(hijri.today_view(
                target, convention=data.get('convention') or 'islamic-umalqura',
                adjustment=data.get('adjustment') or 0,
            ))
        except hijri.ConversionError as exc:
            raise ValidationError({'detail': str(exc)})


class HijriMonthView(UtilityAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        serializer = HijriMonthSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            return Response(hijri.month_view(
                data['year'], data['month'], convention=data.get('convention') or 'islamic-umalqura',
                adjustment=data.get('adjustment') or 0,
            ))
        except hijri.ConversionError as exc:
            raise ValidationError({'detail': str(exc)})


class InheritanceCalculateView(UtilityAPIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if not inheritance_enabled():
            return Response(INHERITANCE_DISABLED, status=403)
        return Response(run_calculation('inheritance', request.data)[1])


class PreferenceView(UtilityAPIView):
    def get(self, request):
        preference = UtilityPreference.objects.filter(user=request.user).first()
        return Response({
            'preferences': preference.settings if preference else {},
            'updated_at': preference.updated_at if preference else None,
        })

    def put(self, request):
        serializer = PreferenceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        preference, _ = UtilityPreference.objects.update_or_create(
            user=request.user, defaults={'settings': dict(serializer.validated_data)},
        )
        return Response({'preferences': preference.settings, 'updated_at': preference.updated_at})


class CalculationPagination(PageNumberPagination):
    page_size = 30


class CalculationListView(UtilityAPIView):
    def get(self, request):
        calculations = UtilityCalculation.objects.filter(user=request.user)
        if request.query_params.get('kind'):
            calculations = calculations.filter(kind=request.query_params['kind'])
        paginator = CalculationPagination()
        page = paginator.paginate_queryset(calculations, request)
        return paginator.get_paginated_response(CalculationSerializer(page, many=True).data)

    def post(self, request):
        kind = request.data.get('kind')
        if kind not in ('zakat', 'inheritance'):
            raise ValidationError({'kind': ['Choose zakat or inheritance.']})
        if kind == 'inheritance' and not inheritance_enabled():
            return Response(INHERITANCE_DISABLED, status=403)
        label = str(request.data.get('label') or '')[:120]
        stored_input, result = run_calculation(kind, request.data.get('input') or {})
        with transaction.atomic():
            # Serialize saves per account on databases supporting row locks.
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if UtilityCalculation.objects.filter(user=request.user).count() >= MAX_SAVED_CALCULATIONS:
                raise ValidationError({'detail': f'You can save up to {MAX_SAVED_CALCULATIONS} calculations. '
                                                 'Delete one before saving another.'})
            calculation = UtilityCalculation.objects.create(
                user=request.user, kind=kind, label=label, input=stored_input, result=result,
            )
        return Response(CalculationSerializer(calculation).data, status=201)


class CalculationDetailView(UtilityAPIView):
    def get(self, request, pk):
        return Response(CalculationSerializer(get_object_or_404(UtilityCalculation, pk=pk, user=request.user)).data)

    def delete(self, request, pk):
        get_object_or_404(UtilityCalculation, pk=pk, user=request.user).delete()
        return Response(status=204)
