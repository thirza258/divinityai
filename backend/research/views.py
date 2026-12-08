import logging

from django.contrib.auth import get_user_model
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.pagination import StandardPagination

from . import service
from .exporter import ExportError, export_report
from .models import (
    ResearchNote, ResearchReport, ResearchSource, ResearchStep, ResearchTask,
    ResearchWorkspace,
)
from .planner import PlanError, build_plan, normalise_budget, normalise_plan, steps_for_plan
from .serializers import (
    ComparisonRequestSerializer, NoteSerializer, PublishSerializer,
    ReportDetailSerializer, ReportEditSerializer, ReportSummarySerializer,
    ShareSerializer, SourceSerializer, TaskCreateSerializer,
    TaskDetailSerializer, TaskListSerializer, TaskPlanSerializer,
    WorkspaceCreateSerializer, WorkspaceSerializer,
)

logger = logging.getLogger(__name__)


@method_decorator(never_cache, name='dispatch')
class ResearchBaseView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


def _workspace_for(request, pk, *, write=False):
    workspace = get_object_or_404(ResearchWorkspace, pk=pk)
    is_owner = workspace.user_id == request.user.pk
    is_shared = workspace.shared_with.filter(pk=request.user.pk).exists()
    visible = is_owner or is_shared or workspace.visibility == ResearchWorkspace.Visibility.PUBLIC
    if not visible:
        # Hide private workspaces even from write attempts, so a 403 cannot
        # confirm that an object id exists.
        raise Http404
    if write and not is_owner:
        raise PermissionDenied('Only the workspace owner can change this.')
    return workspace


def _task_for(workspace, task_id):
    return get_object_or_404(ResearchTask, pk=task_id, workspace=workspace)


def _note_for(workspace, note_id):
    return get_object_or_404(ResearchNote, pk=note_id, workspace=workspace)


def _report_for(workspace, report_id):
    return get_object_or_404(ResearchReport, pk=report_id, workspace=workspace)


def _paginated(request, view, queryset, serializer_class):
    paginator = StandardPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer_class(page, many=True).data)


class WorkspaceListView(ResearchBaseView):
    def get(self, request):
        from django.db.models import Q

        workspaces = ResearchWorkspace.objects.filter(
            Q(user=request.user) | Q(shared_with=request.user)
        ).distinct().select_related('user').prefetch_related('shared_with')
        search = request.query_params.get('search', '').strip()[:200]
        if search:
            workspaces = workspaces.filter(
                Q(title__icontains=search) | Q(description__icontains=search) |
                Q(question__icontains=search)
            )
        if request.query_params.get('status'):
            workspaces = workspaces.filter(status=request.query_params['status'])
        return _paginated(request, self, workspaces, WorkspaceSerializer)

    def post(self, request):
        serializer = WorkspaceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workspace = ResearchWorkspace.objects.create(user=request.user, **serializer.validated_data)
        return Response(WorkspaceSerializer(workspace).data, status=status.HTTP_201_CREATED)


class WorkspaceDetailView(ResearchBaseView):
    def get(self, request, pk):
        workspace = _workspace_for(request, pk)
        return Response(WorkspaceSerializer(workspace).data)

    def patch(self, request, pk):
        workspace = _workspace_for(request, pk, write=True)
        serializer = WorkspaceSerializer(workspace, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        # Visibility changes go through share/publish so "public" is deliberate.
        if 'visibility' in serializer.validated_data:
            serializer.validated_data.pop('visibility')
        serializer.save()
        return Response(WorkspaceSerializer(workspace).data)

    def delete(self, request, pk):
        workspace = _workspace_for(request, pk, write=True)
        workspace.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceShareView(ResearchBaseView):
    def post(self, request, pk):
        workspace = _workspace_for(request, pk, write=True)
        serializer = ShareSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].lower()
        if email == (request.user.email or '').lower():
            raise ValidationError({'email': 'You already own this workspace.'})
        user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
        if user is None:
            return Response({'detail': 'No active account uses that email address.'},
                            status=status.HTTP_404_NOT_FOUND)
        if serializer.validated_data['action'] == 'add':
            workspace.shared_with.add(user)
            if workspace.visibility == ResearchWorkspace.Visibility.PRIVATE:
                workspace.visibility = ResearchWorkspace.Visibility.SHARED
                workspace.save(update_fields=['visibility', 'updated_at'])
        else:
            workspace.shared_with.remove(user)
            if not workspace.shared_with.exists() and \
                    workspace.visibility == ResearchWorkspace.Visibility.SHARED:
                workspace.visibility = ResearchWorkspace.Visibility.PRIVATE
                workspace.save(update_fields=['visibility', 'updated_at'])
        return Response(WorkspaceSerializer(workspace).data)


class WorkspacePublishView(ResearchBaseView):
    """Explicit publish/unpublish action.

    Publishing is never a side effect of editing: the owner must ask for it.
    """

    def post(self, request, pk):
        workspace = _workspace_for(request, pk, write=True)
        serializer = PublishSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data['published']:
            workspace.visibility = ResearchWorkspace.Visibility.PUBLIC
            workspace.published_at = timezone.now()
        else:
            workspace.visibility = (
                ResearchWorkspace.Visibility.SHARED if workspace.shared_with.exists()
                else ResearchWorkspace.Visibility.PRIVATE
            )
            workspace.published_at = None
        workspace.save(update_fields=['visibility', 'published_at', 'updated_at'])
        return Response(WorkspaceSerializer(workspace).data)


class WorkspaceSourcesView(ResearchBaseView):
    def get(self, request, pk):
        workspace = _workspace_for(request, pk)
        return _paginated(request, self, workspace.sources.all(), SourceSerializer)

    def post(self, request, pk):
        workspace = _workspace_for(request, pk)
        serializer = SourceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        existing = ResearchSource.objects.filter(
            workspace=workspace, kind=data['kind'], source_key=data.get('source_key', ''),
            reference=data.get('reference', ''),
        ).first()
        if existing:
            return Response(SourceSerializer(existing).data)
        source = serializer.save(workspace=workspace, added_by=request.user)
        return Response(SourceSerializer(source).data, status=status.HTTP_201_CREATED)


class SourceDetailView(ResearchBaseView):
    def delete(self, request, pk, source_id):
        workspace = _workspace_for(request, pk)
        source = get_object_or_404(ResearchSource, pk=source_id, workspace=workspace)
        if workspace.user_id != request.user.pk and source.added_by_id != request.user.pk:
            raise PermissionDenied('Only the workspace owner or the person who added this source can remove it.')
        source.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceNotesView(ResearchBaseView):
    def get(self, request, pk):
        workspace = _workspace_for(request, pk)
        notes = workspace.notes.select_related('source').all()
        if request.query_params.get('resolved') in ('true', 'false'):
            notes = notes.filter(resolved=request.query_params['resolved'] == 'true')
        return _paginated(request, self, notes, NoteSerializer)

    def post(self, request, pk):
        workspace = _workspace_for(request, pk)
        serializer = NoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        source = serializer.validated_data.get('source')
        if source and source.workspace_id != workspace.pk:
            raise ValidationError({'source': 'That source belongs to another workspace.'})
        note = serializer.save(workspace=workspace, user=request.user)
        return Response(NoteSerializer(note).data, status=status.HTTP_201_CREATED)


class NoteDetailView(ResearchBaseView):
    def _editable(self, request, workspace, note):
        if workspace.user_id != request.user.pk and note.user_id != request.user.pk:
            raise PermissionDenied('Only the workspace owner or the note author can change this note.')

    def patch(self, request, pk, note_id):
        workspace = _workspace_for(request, pk)
        note = _note_for(workspace, note_id)
        self._editable(request, workspace, note)
        serializer = NoteSerializer(note, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(NoteSerializer(note).data)

    def delete(self, request, pk, note_id):
        workspace = _workspace_for(request, pk)
        note = _note_for(workspace, note_id)
        self._editable(request, workspace, note)
        note.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceTasksView(ResearchBaseView):
    def get(self, request, pk):
        workspace = _workspace_for(request, pk)
        return _paginated(request, self, workspace.tasks.all(), TaskListSerializer)

    def post(self, request, pk):
        workspace = _workspace_for(request, pk, write=True)
        serializer = TaskCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            budget = normalise_budget(serializer.validated_data.get('budget'))
        except PlanError as exc:
            raise ValidationError({'budget': str(exc)})
        question = serializer.validated_data['question']
        task = ResearchTask.objects.create(
            workspace=workspace,
            created_by=request.user,
            question=question,
            budget=budget,
            plan=build_plan(question, budget),
            status=ResearchTask.Status.AWAITING_PLAN,
        )
        ResearchStep.objects.bulk_create([
            ResearchStep(task=task, index=index, key=key, label=label)
            for index, (key, label) in enumerate(steps_for_plan())
        ])
        task.refresh_from_db()
        return Response(TaskDetailSerializer(task).data, status=status.HTTP_201_CREATED)


class TaskDetailView(ResearchBaseView):
    def get(self, request, pk, task_id):
        workspace = _workspace_for(request, pk)
        return Response(TaskDetailSerializer(_task_for(workspace, task_id)).data)

    def patch(self, request, pk, task_id):
        workspace = _workspace_for(request, pk, write=True)
        task = _task_for(workspace, task_id)
        if task.status not in (ResearchTask.Status.AWAITING_PLAN, ResearchTask.Status.READY):
            return Response({'detail': 'The plan can only be edited before the task starts.'},
                            status=status.HTTP_409_CONFLICT)
        serializer = TaskPlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            budget = normalise_budget(serializer.validated_data.get('budget') or task.budget)
            plan = normalise_plan(
                serializer.validated_data.get('plan') or task.plan,
                question=task.question, budget=budget,
            )
        except PlanError as exc:
            raise ValidationError({'plan': str(exc)})
        task.plan = plan
        task.budget = budget
        task.status = ResearchTask.Status.READY
        task.save(update_fields=['plan', 'budget', 'status'])
        return Response(TaskDetailSerializer(task).data)

    def delete(self, request, pk, task_id):
        workspace = _workspace_for(request, pk, write=True)
        task = _task_for(workspace, task_id)
        if task.status == ResearchTask.Status.RUNNING:
            return Response({'detail': 'Cancel the task before deleting it.'},
                            status=status.HTTP_409_CONFLICT)
        task.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaskStartView(ResearchBaseView):
    def post(self, request, pk, task_id):
        workspace = _workspace_for(request, pk, write=True)
        task = _task_for(workspace, task_id)
        updated = ResearchTask.objects.filter(
            pk=task.pk,
            status__in=[ResearchTask.Status.AWAITING_PLAN, ResearchTask.Status.READY,
                        ResearchTask.Status.FAILED],
        ).update(
            status=ResearchTask.Status.RUNNING, started_at=timezone.now(),
            finished_at=None, error='',
        )
        if not updated:
            return Response({'detail': 'This task cannot be started in its current state.'},
                            status=status.HTTP_409_CONFLICT)
        task.refresh_from_db()
        service.start_task(task.pk)
        task.refresh_from_db()
        return Response(TaskDetailSerializer(task).data, status=status.HTTP_202_ACCEPTED)


class TaskCancelView(ResearchBaseView):
    def post(self, request, pk, task_id):
        workspace = _workspace_for(request, pk, write=True)
        task = _task_for(workspace, task_id)
        if task.status not in (ResearchTask.Status.RUNNING, ResearchTask.Status.AWAITING_PLAN,
                               ResearchTask.Status.READY):
            return Response({'detail': 'This task is not running.'}, status=status.HTTP_409_CONFLICT)
        now = timezone.now()
        ResearchTask.objects.filter(pk=task.pk).update(status=ResearchTask.Status.CANCELLED, finished_at=now)
        task.steps.filter(status__in=[ResearchStep.Status.PENDING, ResearchStep.Status.RUNNING]).update(
            status=ResearchStep.Status.CANCELLED, finished_at=now,
        )
        task.refresh_from_db()
        return Response(TaskDetailSerializer(task).data)


class TaskReportView(ResearchBaseView):
    def post(self, request, pk, task_id):
        workspace = _workspace_for(request, pk, write=True)
        task = _task_for(workspace, task_id)
        if task.status != ResearchTask.Status.COMPLETED:
            return Response({'detail': 'The task must complete before a report can be generated.'},
                            status=status.HTTP_409_CONFLICT)
        report = service.build_report(task, force=bool(request.data.get('regenerate')))
        return Response(ReportDetailSerializer(report).data)


class WorkspaceReportsView(ResearchBaseView):
    def get(self, request, pk):
        workspace = _workspace_for(request, pk)
        return _paginated(request, self, workspace.reports.all(), ReportSummarySerializer)


class ReportDetailView(ResearchBaseView):
    def get(self, request, pk, report_id):
        workspace = _workspace_for(request, pk)
        return Response(ReportDetailSerializer(_report_for(workspace, report_id)).data)

    def patch(self, request, pk, report_id):
        workspace = _workspace_for(request, pk, write=True)
        report = _report_for(workspace, report_id)
        serializer = ReportEditSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(report, field, value)
        report.edited = True
        report.save(update_fields=[*serializer.validated_data.keys(), 'edited', 'updated_at'])
        return Response(ReportDetailSerializer(report).data)

    def delete(self, request, pk, report_id):
        workspace = _workspace_for(request, pk, write=True)
        _report_for(workspace, report_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReportExportView(ResearchBaseView):
    def get(self, request, pk, report_id):
        workspace = _workspace_for(request, pk)
        report = _report_for(workspace, report_id)
        fmt = (request.query_params.get('format') or 'md').lower()
        try:
            content, content_type, filename = export_report(report, fmt)
        except ExportError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        response = FileResponse(
            iter([content]), content_type=content_type, as_attachment=True, filename=filename,
        )
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class WorkspaceComparisonView(ResearchBaseView):
    def post(self, request, pk):
        workspace = _workspace_for(request, pk)
        serializer = ComparisonRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = service.compare_question(
                serializer.validated_data['question'],
                serializer.validated_data.get('max_sources', 12),
            )
        except Exception as exc:
            logger.warning('Research comparison retrieval failed: %s', exc)
            return Response(
                {'detail': 'Retrieval is unavailable right now, so no comparison was produced.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        result['workspace'] = str(workspace.pk)
        return Response(result)