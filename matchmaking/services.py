from django.contrib.auth import get_user_model
from django.db.models import Q

from profiles.models import Profile

from .models import InterestRequest


def has_accepted_interest(first_user, second_user):
    if first_user.pk == second_user.pk:
        return False

    return InterestRequest.objects.filter(
        status=InterestRequest.Status.ACCEPTED,
    ).filter(
        Q(sender=first_user, receiver=second_user)
        | Q(sender=second_user, receiver=first_user)
    ).exists()


def get_authorized_contact_phone(viewer, member):
    if viewer.pk == member.pk or not has_accepted_interest(viewer, member):
        return False, None

    if not Profile.objects.filter(user=member, is_public=True).exists():
        return False, None

    phone_number = (
        get_user_model().objects.filter(pk=member.pk)
        .values_list('phone_number', flat=True)
        .first()
    )
    return True, phone_number
