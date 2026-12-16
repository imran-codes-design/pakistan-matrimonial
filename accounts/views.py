from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.contrib.auth.decorators import login_required

from .forms import RegisterForm


def register_view(request):

    if request.user.is_authenticated:
        return redirect('dashboard:home')

    if request.method == 'POST':
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save()

            # Automatically log in after registration
            login(request, user)

            messages.success(
                request,
                'Your account has been created successfully!'
            )

            return redirect('dashboard:home')

    else:
        form = RegisterForm()

    return render(
        request,
        'accounts/register.html',
        {'form': form}
    )


class CustomLoginView(LoginView):

    template_name = 'accounts/login.html'

    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(
            self.request,
            'Welcome back!'
        )

        return super().form_valid(form)