from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import ProfileForm
from .models import Profile

@login_required
def create_profile(request):

    # Prevent users from creating duplicate profiles
    if Profile.objects.filter(user=request.user).exists():
        return redirect('dashboard:home')

    if request.method == 'POST':
        form = ProfileForm(
            request.POST,
            request.FILES
        )

        if form.is_valid():
            profile = form.save(commit=False)
            profile.user = request.user
            profile.save()

            messages.success(
                request,
                'Your matrimonial profile has been created successfully!'
            )

            return redirect('dashboard:home')

    else:
        form = ProfileForm()

    return render(
        request,
        'profiles/create_profile.html',
        {'form': form}
    )
@login_required
def my_profile(request):
    profile = Profile.objects.select_related('user').filter(user=request.user).first()
    if profile is None:
        return redirect('profiles:create')

    return render(
        request,
        'profiles/my_profile.html',
        {'profile': profile}
    )


@login_required
def edit_profile(request):
    profile = Profile.objects.select_related('user').filter(user=request.user).first()
    if profile is None:
        return redirect('profiles:create')

    if request.method == 'POST':
        form = ProfileForm(
            request.POST,
            request.FILES,
            instance=profile,
        )
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated successfully.')
            return redirect('profiles:my_profile')
    else:
        form = ProfileForm(instance=profile)

    return render(
        request,
        'profiles/edit_profile.html',
        {'form': form},
    )
