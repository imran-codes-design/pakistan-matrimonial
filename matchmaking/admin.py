from django.contrib import admin
from .models import InterestRequest


@admin.register(InterestRequest)
class InterestRequestAdmin(admin.ModelAdmin):
    list_display = ('sender', 'receiver', 'status', 'created_at', 'updated_at')
    list_filter = ('status', 'created_at')
    search_fields = ('sender__username', 'receiver__username')
    list_select_related = ('sender', 'receiver')
    readonly_fields = ('created_at', 'updated_at')
