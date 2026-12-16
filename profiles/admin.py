from django.contrib import admin
from .models import Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):

    list_display = (
        'user',
        'profile_picture',
        'gender',
        'city',
        'marital_status',
        'is_public',
        'created_at',
    )

    list_filter = (
        'gender',
        'marital_status',
        'is_public',
        'city',
    )

    search_fields = (
        'user__username',
        'user__email',
        'city',
        'occupation',
        'education',
    )

    readonly_fields = (
        'created_at',
        'updated_at',
    )
