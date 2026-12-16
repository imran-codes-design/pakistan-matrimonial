from .models import Profile


def profile_completion(profile):
    required_fields = [
        field for field in Profile._meta.fields
        if field.name not in {'user', 'is_public', 'created_at', 'updated_at'}
        and not field.blank
        and not field.null
        and not field.auto_created
    ]

    completed_fields = 0
    for field in required_fields:
        value = getattr(profile, field.name)
        if isinstance(value, str):
            value = value.strip()
        if value:
            completed_fields += 1

    percentage = round(completed_fields * 100 / len(required_fields))
    return percentage, completed_fields == len(required_fields)
