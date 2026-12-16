from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from profiles.models import Profile
from profiles.utils import profile_completion


@login_required
def home(request):
    profile = Profile.objects.select_related('user').filter(user=request.user).first()
    completion = profile_completion(profile) if profile else (0, False)

    return render(
        request,
        'dashboard/home.html',
        {
            'profile': profile,
            'profile_completion': completion[0],
            'profile_is_complete': completion[1],
        },
    )