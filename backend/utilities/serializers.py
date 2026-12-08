from decimal import Decimal

from rest_framework import serializers

from . import zakat
from .models import UtilityCalculation

# AlAdhan method ids offered by the frontend (see docs/phase7-utilities.md).
PRAYER_METHOD_IDS = [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 13, 15, 17, 20]
CURRENCY = {'regex': r'^[A-Z]{3}$', 'error_messages': {'invalid': 'Use a three-letter currency code such as USD.'}}
MONEY = {'max_digits': 18, 'decimal_places': 2, 'min_value': Decimal('0'), 'default': Decimal('0')}
GRAMS = {'max_digits': 12, 'decimal_places': 3, 'min_value': Decimal('0'), 'default': Decimal('0')}
PRICE = {'max_digits': 14, 'decimal_places': 4, 'min_value': Decimal('0.0001'), 'required': False, 'allow_null': True}
NISAB_GRAMS = {'max_digits': 8, 'decimal_places': 3, 'min_value': Decimal('0.001')}


class PrayerQuerySerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    timezone = serializers.CharField(max_length=64, required=False, allow_blank=True)
    method = serializers.CharField(max_length=32, required=False, allow_blank=True)
    school = serializers.ChoiceField(['standard', 'hanafi'], required=False, default='standard')
    high_latitude = serializers.ChoiceField(['none', 'middle_of_night', 'one_seventh', 'angle_based'],
                                            required=False, allow_blank=True)
    fajr_angle = serializers.FloatField(min_value=0, max_value=30, required=False, allow_null=True)
    isha_angle = serializers.FloatField(min_value=0, max_value=30, required=False, allow_null=True)
    isha_minutes = serializers.IntegerField(min_value=0, max_value=180, required=False, allow_null=True)
    maghrib_angle = serializers.FloatField(min_value=0, max_value=30, required=False, allow_null=True)
    maghrib_minutes = serializers.IntegerField(min_value=0, max_value=60, required=False, allow_null=True)


class PrayerMonthQuerySerializer(PrayerQuerySerializer):
    year = serializers.IntegerField(min_value=1900, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12)


class QiblaQuerySerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)


class HijriQuerySerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    convention = serializers.ChoiceField(['islamic-umalqura', 'islamic-civil'], required=False,
                                         default='islamic-umalqura')
    adjustment = serializers.IntegerField(min_value=-2, max_value=2, required=False, default=0)


class HijriConversionSerializer(serializers.Serializer):
    direction = serializers.ChoiceField(['g2h', 'h2g'], default='g2h')
    date = serializers.DateField(required=False)
    year = serializers.IntegerField(min_value=1, max_value=1600, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    day = serializers.IntegerField(min_value=1, max_value=30, required=False)
    convention = serializers.ChoiceField(['islamic-umalqura', 'islamic-civil'], required=False,
                                         default='islamic-umalqura')
    adjustment = serializers.IntegerField(min_value=-2, max_value=2, required=False, default=0)

    def validate(self, attrs):
        if attrs.get('direction') == 'h2g':
            missing = [key for key in ('year', 'month', 'day') if attrs.get(key) is None]
            if missing:
                raise serializers.ValidationError({key: 'This field is required for h2g.' for key in missing})
        return attrs


class HijriMonthSerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1, max_value=1600)
    month = serializers.IntegerField(min_value=1, max_value=12)
    convention = serializers.ChoiceField(['islamic-umalqura', 'islamic-civil'], required=False,
                                         default='islamic-umalqura')
    adjustment = serializers.IntegerField(min_value=-2, max_value=2, required=False, default=0)


class PreferenceSerializer(serializers.Serializer):
    prayer_method = serializers.ChoiceField(PRAYER_METHOD_IDS, required=False)
    asr_school = serializers.ChoiceField(['standard', 'hanafi'], required=False)
    high_latitude_rule = serializers.ChoiceField(['middle_of_night', 'one_seventh', 'angle_based'], required=False)
    location_mode = serializers.ChoiceField(['coords', 'city'], required=False)
    latitude = serializers.FloatField(min_value=-90, max_value=90, required=False, allow_null=True)
    longitude = serializers.FloatField(min_value=-180, max_value=180, required=False, allow_null=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    country = serializers.CharField(max_length=100, required=False, allow_blank=True)
    hijri_convention = serializers.ChoiceField(['islamic-umalqura', 'islamic-civil'], required=False)
    hijri_adjustment = serializers.IntegerField(min_value=-2, max_value=2, required=False)
    zakat_currency = serializers.RegexField(**CURRENCY, required=False)
    zakat_nisab_basis = serializers.ChoiceField(['gold', 'silver'], required=False)


class ZakatInputSerializer(serializers.Serializer):
    currency = serializers.RegexField(**CURRENCY)
    cash = serializers.DecimalField(**MONEY)
    savings = serializers.DecimalField(**MONEY)
    gold_grams = serializers.DecimalField(**GRAMS)
    gold_price_per_gram = serializers.DecimalField(**PRICE)
    silver_grams = serializers.DecimalField(**GRAMS)
    silver_price_per_gram = serializers.DecimalField(**PRICE)
    prices_as_of = serializers.DateTimeField(required=False, allow_null=True)
    business_assets = serializers.DecimalField(**MONEY)
    receivables = serializers.DecimalField(**MONEY)
    liabilities = serializers.DecimalField(**MONEY)
    nisab_basis = serializers.ChoiceField(['gold', 'silver'])
    nisab_gold_grams = serializers.DecimalField(**NISAB_GRAMS, default=zakat.DEFAULT_NISAB_GOLD_GRAMS)
    nisab_silver_grams = serializers.DecimalField(**NISAB_GRAMS, default=zakat.DEFAULT_NISAB_SILVER_GRAMS)
    rate = serializers.DecimalField(max_digits=6, decimal_places=5, min_value=Decimal('0.00001'),
                                    max_value=Decimal('0.1'), default=zakat.DEFAULT_RATE)

    def validate(self, attrs):
        errors = {}
        for metal in ('gold', 'silver'):
            needed = attrs[f'{metal}_grams'] > 0 or attrs['nisab_basis'] == metal
            if needed and attrs.get(f'{metal}_price_per_gram') is None:
                errors[f'{metal}_price_per_gram'] = (
                    f'Enter the current {metal} price per gram; it is needed for '
                    + ('your holdings.' if attrs[f'{metal}_grams'] > 0 else 'the nisab threshold.'))
        has_price = attrs.get('gold_price_per_gram') is not None or attrs.get('silver_price_per_gram') is not None
        if has_price and not attrs.get('prices_as_of'):
            errors['prices_as_of'] = 'Enter when the metal prices were recorded.'
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class HeirCountsSerializer(serializers.Serializer):
    """Counts of the supported heirs; limits per heir are enforced by the calculator."""

    husband = serializers.IntegerField(min_value=0, max_value=100, default=0)
    wife = serializers.IntegerField(min_value=0, max_value=100, default=0)
    son = serializers.IntegerField(min_value=0, max_value=100, default=0)
    daughter = serializers.IntegerField(min_value=0, max_value=100, default=0)
    father = serializers.IntegerField(min_value=0, max_value=100, default=0)
    mother = serializers.IntegerField(min_value=0, max_value=100, default=0)
    full_brother = serializers.IntegerField(min_value=0, max_value=100, default=0)
    full_sister = serializers.IntegerField(min_value=0, max_value=100, default=0)


class CircumstancesSerializer(serializers.Serializer):
    """Every circumstance must be answered explicitly; none has a default."""

    other_relatives = serializers.BooleanField()
    disqualified_heir = serializers.BooleanField()
    missing_person = serializers.BooleanField()
    unborn_child = serializers.BooleanField()
    multiple_deaths = serializers.BooleanField()
    intersex_heir = serializers.BooleanField()
    bequest_to_heir = serializers.BooleanField()


class InheritanceInputSerializer(serializers.Serializer):
    currency = serializers.RegexField(**CURRENCY)
    deceased_sex = serializers.ChoiceField(['male', 'female'])
    heirs = HeirCountsSerializer()
    circumstances = CircumstancesSerializer()
    estate = serializers.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal('0.01'))
    funeral_expenses = serializers.DecimalField(**MONEY)
    debts = serializers.DecimalField(**MONEY)
    bequest = serializers.DecimalField(**MONEY)


class CalculationSerializer(serializers.ModelSerializer):
    class Meta:
        model = UtilityCalculation
        fields = ['id', 'kind', 'label', 'input', 'result', 'created_at']
        read_only_fields = fields
