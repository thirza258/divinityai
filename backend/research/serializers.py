from rest_framework import serializers

from .models import (
    ResearchNote, ResearchReport, ResearchSource, ResearchStep, ResearchTask,
    ResearchWorkspace,
)


class WorkspaceSerializer(serializers.ModelSerializer):
    owner = serializers.SerializerMethodField()
    shared_with = serializers.SerializerMethodField()
    counts = serializers.SerializerMethodField()

    class Meta:
        model = ResearchWorkspace
        fields = [
            'id', 'title', 'description', 'question', 'status', 'visibility',
            'owner', 'shared_with', 'counts', 'published_at', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'owner', 'shared_with', 'counts', 'published_at', 'created_at', 'updated_at']

    def get_owner(self, obj):
        return {'id': obj.user_id, 'name': obj.user.first_name or obj.user.email}

    def get_shared_with(self, obj):
        return [{'id': user.pk, 'name': user.first_name or user.email}
                for user in obj.shared_with.all().order_by('pk')]

    def get_counts(self, obj):
        return {
            'sources': obj.sources.count(),
            'notes': obj.notes.count(),
            'tasks': obj.tasks.count(),
            'reports': obj.reports.count(),
        }


class WorkspaceCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    question = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    status = serializers.ChoiceField(ResearchWorkspace.Status.choices, required=False,
                                     default=ResearchWorkspace.Status.ACTIVE)


class ShareSerializer(serializers.Serializer):
    email = serializers.EmailField()
    action = serializers.ChoiceField(['add', 'remove'], default='add')


class PublishSerializer(serializers.Serializer):
    published = serializers.BooleanField(default=True)


class SourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchSource
        fields = [
            'id', 'kind', 'source_key', 'label', 'reference', 'snippet', 'metadata',
            'provenance', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class NoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchNote
        fields = [
            'id', 'source', 'source_key', 'quote', 'note', 'tags', 'resolved',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_tags(self, value):
        if not isinstance(value, list) or len(value) > 20:
            raise serializers.ValidationError('tags must be a list of at most 20 strings.')
        if any(not isinstance(tag, str) or len(tag) > 40 for tag in value):
            raise serializers.ValidationError('Each tag must be a string of at most 40 characters.')
        return value


class StepSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchStep
        fields = ['index', 'key', 'label', 'status', 'detail', 'started_at', 'finished_at']
        read_only_fields = fields


class TaskListSerializer(serializers.ModelSerializer):
    step_summary = serializers.SerializerMethodField()

    class Meta:
        model = ResearchTask
        fields = [
            'id', 'question', 'status', 'plan', 'budget', 'usage', 'error',
            'created_at', 'started_at', 'finished_at', 'step_summary',
        ]
        read_only_fields = fields

    def get_step_summary(self, obj):
        steps = list(obj.steps.all())
        return {
            'total': len(steps),
            'completed': sum(1 for step in steps if step.status == ResearchStep.Status.COMPLETED),
            'failed': sum(1 for step in steps if step.status == ResearchStep.Status.FAILED),
        }


class TaskDetailSerializer(TaskListSerializer):
    steps = StepSerializer(many=True, read_only=True)

    class Meta(TaskListSerializer.Meta):
        fields = TaskListSerializer.Meta.fields + ['steps', 'result']


class TaskCreateSerializer(serializers.Serializer):
    question = serializers.CharField(min_length=5, max_length=5000)
    budget = serializers.JSONField(required=False)

    def validate_budget(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('budget must be an object.')
        return value


class TaskPlanSerializer(serializers.Serializer):
    plan = serializers.JSONField(required=False)
    budget = serializers.JSONField(required=False)


class ReportSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ResearchReport
        fields = [
            'id', 'task', 'title', 'status', 'edited', 'citations',
            'generated_at', 'updated_at',
        ]
        read_only_fields = fields


class ReportDetailSerializer(ReportSummarySerializer):
    class Meta(ReportSummarySerializer.Meta):
        fields = ReportSummarySerializer.Meta.fields + ['content_md', 'audit']


class ReportEditSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=300, required=False)
    content_md = serializers.CharField(max_length=200000, required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError('Provide title or content_md.')
        return attrs


class ComparisonRequestSerializer(serializers.Serializer):
    question = serializers.CharField(min_length=5, max_length=5000)
    max_sources = serializers.IntegerField(min_value=1, max_value=24, required=False, default=12)