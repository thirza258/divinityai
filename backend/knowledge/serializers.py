from rest_framework import serializers

from .models import DatasetVersion


class DatasetVersionSerializer(serializers.ModelSerializer):
    approved_by = serializers.SlugRelatedField(slug_field='username', read_only=True)

    class Meta:
        model = DatasetVersion
        fields = [
            'id', 'identifier', 'version', 'name', 'provider', 'source_url', 'license',
            'attribution_requirements', 'downloaded_at', 'ingested_at', 'content_hash', 'record_count',
            'status', 'publication_approved', 'approved_by', 'approved_at', 'created_at',
        ]
        read_only_fields = fields


class DatasetVersionDetailSerializer(DatasetVersionSerializer):
    class Meta(DatasetVersionSerializer.Meta):
        fields = DatasetVersionSerializer.Meta.fields + ['validation_report']
        read_only_fields = fields
