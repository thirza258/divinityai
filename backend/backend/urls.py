"""
URL configuration for the DivinityAI backend.
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from router.views import (
    chroma_collection_detail,
    chroma_collections,
    chroma_documents,
    chroma_query,
    llm_generate,
)
from qa.views import CorpusStatsView, HealthView, QueryView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/v1/", include('core.urls')),
    path("api/v1/", include('accounts.urls')),
    path("api/v1/analytics/", include('analytics.urls')),
    path("api/v1/knowledge/", include('knowledge.urls')),
    path("api/v1/", include('knowledge.public_urls')),
    path("api/v1/library/", include('library.urls')),
    path("api/v1/research/", include('research.urls')),
    path("api/v1/learning/", include('learning.urls')),
    path("api/v1/utilities/", include('utilities.urls')),

    # ------------------------------------------------------------------
    # RAG — Islamic QA Pipeline
    # ------------------------------------------------------------------
    path(
        "api/v1/query",
        QueryView.as_view(),
        name="qa-query",
    ),
    path(
        "api/v1/health",
        HealthView.as_view(),
        name="qa-health",
    ),
    path(
        "api/v1/corpus/stats",
        CorpusStatsView.as_view(),
        name="qa-corpus-stats",
    ),
]

# Unauthenticated infrastructure debugging routes are development-only by
# default. A production deployment must set ENABLE_DEBUG_API=true explicitly
# if it truly needs them.
if getattr(settings, 'ENABLE_DEBUG_API', settings.DEBUG):
    urlpatterns += [
        path("api/chroma/collections/", chroma_collections, name="chroma-collections"),
        path("api/chroma/collections/<str:name>/", chroma_collection_detail,
             name="chroma-collection-detail"),
        path("api/chroma/collections/<str:collection_name>/documents/", chroma_documents,
             name="chroma-documents"),
        path("api/chroma/collections/<str:collection_name>/query/", chroma_query,
             name="chroma-query"),
        path("api/generate/", llm_generate, name="llm-generate"),
    ]
