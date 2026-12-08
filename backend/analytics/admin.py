from django.contrib import admin

from .models import LLMUsage


@admin.register(LLMUsage)
class LLMUsageAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'provider', 'model', 'purpose', 'total_tokens',
                    'estimated_cost_usd', 'latency_ms', 'status')
    list_filter = ('provider', 'status', 'purpose')
    search_fields = ('model',)
    date_hierarchy = 'created_at'
    readonly_fields = [field.name for field in LLMUsage._meta.fields]

    def has_add_permission(self, request):
        return False