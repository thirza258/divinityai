"""
DRF serializers for the Islamic RAG query API.

Matches the data models defined in PRD §8.
"""

from rest_framework import serializers

from .claim_verifier import CLAIM_STATUSES
from .contradiction_detector import KINDS


class QueryRequestSerializer(serializers.Serializer):
    query = serializers.CharField(required=True, min_length=1, max_length=2000)
    language = serializers.ChoiceField(
        choices=['ar', 'en', 'id'],
        default='en',
    )
    max_sources = serializers.IntegerField(default=5, min_value=1, max_value=20)
    include_arabic = serializers.BooleanField(default=True)
    conversation_id = serializers.UUIDField(required=False, allow_null=True)
    save_history = serializers.BooleanField(default=False)


class SourceSerializer(serializers.Serializer):
    source_tag = serializers.CharField()
    corpus = serializers.ChoiceField(choices=['quran', 'hadith'])
    text_ar = serializers.CharField(allow_blank=True)
    text_en = serializers.CharField(allow_blank=True)
    verification_status = serializers.ChoiceField(
        choices=['exact', 'normalized', 'fuzzy', 'semantic', 'hallucinated', 'unknown']
    )
    # Null for passages found only by BM25, which have no vector distance.
    retrieval_score = serializers.FloatField(allow_null=True)


class SafetyResultSerializer(serializers.Serializer):
    hallucination_detected = serializers.BooleanField(default=False)
    flagged_spans = serializers.ListField(child=serializers.CharField(), default=list)
    fatwa_boundary_triggered = serializers.BooleanField(default=False)
    disclaimer = serializers.CharField(allow_null=True, default=None)


class ClaimSerializer(serializers.Serializer):
    text = serializers.CharField(trim_whitespace=False)
    status = serializers.ChoiceField(choices=CLAIM_STATUSES)
    citations = serializers.ListField(child=serializers.CharField())
    supporting_sources = serializers.ListField(child=serializers.CharField())
    reason = serializers.CharField(allow_blank=True)


class ContradictionSerializer(serializers.Serializer):
    group_id = serializers.CharField()
    sources = serializers.ListField(child=serializers.CharField())
    summary = serializers.CharField()
    kind = serializers.ChoiceField(choices=KINDS)
    notes = serializers.CharField(allow_blank=True)


class VerificationSerializer(serializers.Serializer):
    checked = serializers.BooleanField()
    claims = ClaimSerializer(many=True)
    summary = serializers.DictField(child=serializers.IntegerField())
    contradictions = ContradictionSerializer(many=True)
    contradictions_checked = serializers.BooleanField()


class QueryResponseSerializer(serializers.Serializer):
    query = serializers.CharField()
    intent = serializers.CharField(default='general')
    answer = serializers.CharField()
    sources = SourceSerializer(many=True)
    citations = serializers.ListField(child=serializers.CharField())
    safety = SafetyResultSerializer()
    # Absent on out-of-scope and error responses, and on older saved messages.
    verification = VerificationSerializer(required=False)
    pipeline_meta = serializers.DictField()
