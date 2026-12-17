from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from profiles.models import Profile
from profiles.utils import profile_completion
from .models import InterestRequest
from .services import get_authorized_contact_phone


RESULTS_PER_PAGE = 12
MAX_PROFILE_AGE = 120
BROWSE_QUERY_PARAMETERS = {
    'q',
    'gender',
    'min_age',
    'max_age',
    'city',
    'marital_status',
    'education',
    'page',
}


def _calculate_age(date_of_birth, today):
    if not date_of_birth or date_of_birth > today:
        return None

    return today.year - date_of_birth.year - (
        (today.month, today.day) < (date_of_birth.month, date_of_birth.day)
    )


def _subtract_years(value, years):
    try:
        return date(value.year - years, value.month, value.day)
    except ValueError:
        return date(value.year - years, value.month, 28)


def _parse_age(value):
    if not value:
        return None, None
    if not value.isdecimal() or len(value) > 3:
        return None, 'Enter a whole number between 0 and 120.'

    age = int(value)
    if age > MAX_PROFILE_AGE:
        return None, 'Enter an age no greater than 120.'
    return age, None


def _completed_viewer_profile(request):
    own_profile = Profile.objects.filter(user=request.user).first()
    if own_profile is None:
        messages.info(request, 'Create your matrimonial profile before browsing matches.')
        return None, redirect('profiles:create')

    _, is_complete = profile_completion(own_profile)
    if not is_complete:
        messages.warning(request, 'Complete your matrimonial profile before browsing matches.')
        return None, redirect('profiles:edit')
    return own_profile, None


def _browse_query(request):
    parameters = request.GET.copy()
    for key in list(parameters.keys()):
        if key not in BROWSE_QUERY_PARAMETERS:
            parameters.pop(key, None)
    return parameters.urlencode()


def _interest_detail_redirect(request, profile_id):
    detail_url = reverse('matchmaking:profile_detail', args=(profile_id,))
    query = _browse_query(request)
    if query:
        detail_url = f'{detail_url}?{query}'
    return redirect(detail_url)


def _prepare_interest_requests(interest_requests, member_relation):
    interest_requests = list(interest_requests)
    member_ids = [getattr(item, f'{member_relation}_id') for item in interest_requests]
    member_profiles = {
        profile.user_id: profile
        for profile in Profile.objects.filter(
            user_id__in=member_ids,
            is_public=True,
        ).only(
            'id',
            'user_id',
            'profile_picture',
            'date_of_birth',
            'city',
        )
    }
    today = timezone.localdate()

    for item in interest_requests:
        item.member_username = getattr(item, member_relation).username
        item.member_profile = member_profiles.get(
            getattr(item, f'{member_relation}_id'),
        )
        if item.member_profile:
            item.member_profile.age = _calculate_age(
                item.member_profile.date_of_birth,
                today,
            )
        item.contact_access, item.contact_phone = get_authorized_contact_phone(
            item.receiver if member_relation == 'sender' else item.sender,
            getattr(item, member_relation),
        ) if item.status == InterestRequest.Status.ACCEPTED else (False, None)

    return interest_requests


@login_required
def browse_matches(request):
    _, redirect_response = _completed_viewer_profile(request)
    if redirect_response:
        return redirect_response

    today = timezone.localdate()
    search_query = request.GET.get('q', '').strip()
    selected_gender = request.GET.get('gender', '').strip()
    minimum_age_value = request.GET.get('min_age', '').strip()
    maximum_age_value = request.GET.get('max_age', '').strip()
    city_filter = request.GET.get('city', '').strip()
    selected_marital_status = request.GET.get('marital_status', '').strip()
    education_filter = request.GET.get('education', '').strip()
    filter_errors = {}

    minimum_age, minimum_age_error = _parse_age(minimum_age_value)
    maximum_age, maximum_age_error = _parse_age(maximum_age_value)
    if minimum_age_error:
        filter_errors['min_age'] = minimum_age_error
    if maximum_age_error:
        filter_errors['max_age'] = maximum_age_error

    age_range_is_valid = True
    if (
        minimum_age is not None
        and maximum_age is not None
        and minimum_age > maximum_age
    ):
        filter_errors['age_range'] = 'Minimum age cannot be greater than maximum age.'
        age_range_is_valid = False

    gender_values = dict(Profile.GENDER_CHOICES)
    if selected_gender and selected_gender not in gender_values:
        filter_errors['gender'] = 'Choose a valid gender.'

    marital_status_values = dict(Profile.MARITAL_STATUS_CHOICES)
    if selected_marital_status and selected_marital_status not in marital_status_values:
        filter_errors['marital_status'] = 'Choose a valid marital status.'

    profiles = (
        Profile.objects.select_related('user').only(
            'id',
            'user_id',
            'profile_picture',
            'gender',
            'date_of_birth',
            'marital_status',
            'country',
            'city',
            'education',
            'occupation',
            'created_at',
            'user__id',
            'user__username',
        )
        .filter(is_public=True)
        .exclude(user=request.user)
    )

    if search_query:
        profiles = profiles.filter(
            Q(city__icontains=search_query)
            | Q(education__icontains=search_query)
            | Q(occupation__icontains=search_query)
        )
    if selected_gender in gender_values:
        profiles = profiles.filter(gender=selected_gender)
    if city_filter:
        profiles = profiles.filter(city__icontains=city_filter)
    if selected_marital_status in marital_status_values:
        profiles = profiles.filter(marital_status=selected_marital_status)
    if education_filter:
        profiles = profiles.filter(education__icontains=education_filter)
    if age_range_is_valid and (minimum_age is not None or maximum_age is not None):
        age_conditions = {'date_of_birth__lte': today}
        if minimum_age is not None:
            age_conditions['date_of_birth__lte'] = _subtract_years(today, minimum_age)
        if maximum_age is not None:
            age_conditions['date_of_birth__gte'] = (
                _subtract_years(today, maximum_age + 1) + timedelta(days=1)
            )
        profiles = profiles.filter(**age_conditions)

    profiles = profiles.order_by('-created_at')
    page_obj = Paginator(profiles, RESULTS_PER_PAGE).get_page(request.GET.get('page'))
    page_profiles = page_obj.object_list
    for profile in page_profiles:
        profile.age = _calculate_age(profile.date_of_birth, today)

    pagination_parameters = request.GET.copy()
    pagination_parameters.pop('page', None)

    has_active_filters = any((
        search_query,
        selected_gender,
        minimum_age_value,
        maximum_age_value,
        city_filter,
        selected_marital_status,
        education_filter,
    ))

    return render(
        request,
        'matchmaking/browse_matches.html',
        {
            'profiles': page_profiles,
            'page_obj': page_obj,
            'pagination_query': pagination_parameters.urlencode(),
            'search_query': search_query,
            'selected_gender': selected_gender,
            'minimum_age_value': minimum_age_value,
            'maximum_age_value': maximum_age_value,
            'city_filter': city_filter,
            'selected_marital_status': selected_marital_status,
            'education_filter': education_filter,
            'gender_choices': Profile.GENDER_CHOICES,
            'marital_status_choices': Profile.MARITAL_STATUS_CHOICES,
            'filter_errors': filter_errors,
            'has_active_filters': has_active_filters,
            'browse_query': _browse_query(request),
        },
    )


@login_required
def profile_detail(request, pk):
    _, redirect_response = _completed_viewer_profile(request)
    if redirect_response:
        return redirect_response

    profile = get_object_or_404(
        Profile.objects.select_related('user').only(
            'id',
            'user_id',
            'profile_picture',
            'gender',
            'date_of_birth',
            'marital_status',
            'country',
            'city',
            'education',
            'occupation',
            'about',
            'created_at',
            'updated_at',
            'user__id',
            'user__username',
        )
        .filter(is_public=True)
        .exclude(user=request.user),
        pk=pk,
    )
    profile.age = _calculate_age(profile.date_of_birth, timezone.localdate())
    existing_requests = list(InterestRequest.objects.filter(
        Q(sender=request.user, receiver=profile.user)
        | Q(sender=profile.user, receiver=request.user)
    ))
    outgoing_interest = next(
        (
            interest for interest in existing_requests
            if interest.sender_id == request.user.pk
        ),
        None,
    )
    incoming_interest = next(
        (
            interest for interest in existing_requests
            if interest.sender_id == profile.user_id
        ),
        None,
    )
    contact_access, contact_phone = get_authorized_contact_phone(
        request.user,
        profile.user,
    )

    return render(
        request,
        'matchmaking/profile_detail.html',
        {
            'profile': profile,
            'browse_query': _browse_query(request),
            'outgoing_interest': outgoing_interest,
            'incoming_interest': incoming_interest,
            'contact_access': contact_access,
            'contact_phone': contact_phone,
        },
    )


@login_required
@require_POST
def send_interest(request, pk):
    _, redirect_response = _completed_viewer_profile(request)
    if redirect_response:
        return redirect_response

    receiver_profile = get_object_or_404(
        Profile.objects.filter(is_public=True).exclude(user=request.user),
        pk=pk,
    )
    interest, created = InterestRequest.objects.get_or_create(
        sender=request.user,
        receiver=receiver_profile.user,
    )
    if created:
        messages.success(request, 'Your interest request has been sent.')
    elif interest.status == InterestRequest.Status.PENDING:
        messages.info(request, 'Your interest request has already been sent.')
    elif interest.status == InterestRequest.Status.ACCEPTED:
        messages.info(request, 'Your interest request has already been accepted.')
    else:
        messages.error(
            request,
            'A previous request was declined. You cannot send another request to this member.',
        )

    return _interest_detail_redirect(request, receiver_profile.pk)


@login_required
@require_POST
def respond_to_interest(request, pk):
    interest = get_object_or_404(
        InterestRequest,
        pk=pk,
        receiver=request.user,
    )
    action_statuses = {
        'accept': InterestRequest.Status.ACCEPTED,
        'reject': InterestRequest.Status.REJECTED,
    }
    new_status = action_statuses.get(request.POST.get('action'))
    if new_status is None:
        messages.error(request, 'Choose a valid response for this interest request.')
        return redirect('matchmaking:received_interests')

    updated = InterestRequest.objects.filter(
        pk=interest.pk,
        receiver=request.user,
        status=InterestRequest.Status.PENDING,
    ).update(
        status=new_status,
        updated_at=timezone.now(),
    )
    if updated:
        messages.success(
            request,
            f'Interest request {new_status}.',
        )
    else:
        messages.warning(request, 'This interest request has already been handled.')

    return redirect('matchmaking:received_interests')


@login_required
def received_interests(request):
    interest_requests = InterestRequest.objects.filter(
        receiver=request.user,
    ).select_related('sender').only(
        'id',
        'sender_id',
        'receiver_id',
        'status',
        'created_at',
        'sender__id',
        'sender__username',
    ).order_by('-created_at')
    return render(
        request,
        'matchmaking/interest_list.html',
        {
            'interests': _prepare_interest_requests(interest_requests, 'sender'),
            'list_title': 'Received Interests',
            'list_description': 'Review members who have expressed interest in you.',
            'list_type': 'received',
            'empty_message': 'You have no interest requests yet.',
        },
    )


@login_required
def sent_interests(request):
    interest_requests = InterestRequest.objects.filter(
        sender=request.user,
    ).select_related('receiver').only(
        'id',
        'sender_id',
        'receiver_id',
        'status',
        'created_at',
        'receiver__id',
        'receiver__username',
    ).order_by('-created_at')
    return render(
        request,
        'matchmaking/interest_list.html',
        {
            'interests': _prepare_interest_requests(interest_requests, 'receiver'),
            'list_title': 'Sent Interests',
            'list_description': 'Keep track of the interest requests you have sent.',
            'list_type': 'sent',
            'empty_message': 'You have not sent any interest requests yet.',
        },
    )
