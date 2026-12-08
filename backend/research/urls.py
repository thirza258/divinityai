from django.urls import path

from .views import (
    NoteDetailView, ReportDetailView, ReportExportView, SourceDetailView,
    TaskCancelView, TaskDetailView, TaskReportView, TaskStartView,
    WorkspaceComparisonView, WorkspaceDetailView, WorkspaceListView,
    WorkspaceNotesView, WorkspacePublishView, WorkspaceReportsView,
    WorkspaceShareView, WorkspaceSourcesView, WorkspaceTasksView,
)

urlpatterns = [
    path('workspaces/', WorkspaceListView.as_view(), name='research-workspaces'),
    path('workspaces/<uuid:pk>/', WorkspaceDetailView.as_view(), name='research-workspace'),
    path('workspaces/<uuid:pk>/share/', WorkspaceShareView.as_view()),
    path('workspaces/<uuid:pk>/publish/', WorkspacePublishView.as_view()),
    path('workspaces/<uuid:pk>/sources/', WorkspaceSourcesView.as_view()),
    path('workspaces/<uuid:pk>/sources/<uuid:source_id>/', SourceDetailView.as_view()),
    path('workspaces/<uuid:pk>/notes/', WorkspaceNotesView.as_view()),
    path('workspaces/<uuid:pk>/notes/<uuid:note_id>/', NoteDetailView.as_view()),
    path('workspaces/<uuid:pk>/tasks/', WorkspaceTasksView.as_view()),
    path('workspaces/<uuid:pk>/tasks/<uuid:task_id>/', TaskDetailView.as_view()),
    path('workspaces/<uuid:pk>/tasks/<uuid:task_id>/start/', TaskStartView.as_view()),
    path('workspaces/<uuid:pk>/tasks/<uuid:task_id>/cancel/', TaskCancelView.as_view()),
    path('workspaces/<uuid:pk>/tasks/<uuid:task_id>/report/', TaskReportView.as_view()),
    path('workspaces/<uuid:pk>/reports/', WorkspaceReportsView.as_view()),
    path('workspaces/<uuid:pk>/comparison/', WorkspaceComparisonView.as_view()),
    path('reports/<uuid:pk>/<uuid:report_id>/', ReportDetailView.as_view()),
    path('reports/<uuid:pk>/<uuid:report_id>/export/', ReportExportView.as_view()),
]