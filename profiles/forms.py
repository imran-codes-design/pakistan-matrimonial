from django import forms
from .models import Profile


class ProfileForm(forms.ModelForm):

    class Meta:
        model = Profile

        fields = [
            'profile_picture',
            'gender',
            'date_of_birth',
            'marital_status',
            'country',
            'city',
            'education',
            'occupation',
            'about',
        ]

        widgets = {
            'profile_picture': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*',
            }),

            'gender': forms.Select(attrs={
                'class': 'form-select',
            }),

            'date_of_birth': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),

            'marital_status': forms.Select(attrs={
                'class': 'form-select',
            }),

            'country': forms.TextInput(attrs={
                'class': 'form-control',
            }),

            'city': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your city',
            }),

            'education': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. BS Computer Science',
            }),

            'occupation': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Software Developer',
            }),

            'about': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Introduce yourself...',
            }),
        }

    def clean_profile_picture(self):
        image = self.cleaned_data.get('profile_picture')

        if image:
            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError(
                    'Image size must not exceed 5 MB.'
                )

        return image
