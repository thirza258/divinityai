from rest_framework import serializers

from .models import LLMUsage


class LLMUsageSerializer(serializers.ModelSerializer):
    class Meta:
        model = LLMUsage
        fields = [
            'id', 'provider', 'model', 'purpose', 'prompt_tokens', 'completion_tokens',
            'total_tokens', 'estimated_cost_usd', 'latency_ms', 'status', 'error_type', 'created_at',
        ]
        read_only_fields = fields