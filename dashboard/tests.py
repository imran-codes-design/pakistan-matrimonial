import tempfile
from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from profiles.models import Profile


class DashboardTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_dir.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='sampleuser',
            email='private@example.com',
            phone_number='+923001234567',
            password='test-password-123',
        )
        self.dashboard_url = reverse('dashboard:home')

    def test_dashboard_requires_authentication(self):
        response = self.client.get(self.dashboard_url)

        self.assertRedirects(
            response,
            f'{reverse("accounts:login")}?next={self.dashboard_url}',
        )

    def test_user_without_profile_sees_create_prompt_and_private_account_details(self):
        self.client.force_login(self.user)
        response = self.client.get(self.dashboard_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Profile Incomplete')
        self.assertContains(response, 'Create Your Profile')
        self.assertContains(response, reverse('profiles:create'))
        self.assertContains(response, '0%')
        self.assertNotContains(response, self.user.email)
        self.assertNotContains(response, self.user.phone_number)
        self.assertIsNone(response.context['profile'])

    def test_edit_profile_updates_the_logged_in_users_profile(self):
        profile = Profile.objects.create(
            user=self.user,
            profile_picture=SimpleUploadedFile(
                'avatar.png',
                b'profile image contents',
                content_type='image/png',
            ),
            gender='female',
            date_of_birth=date(1995, 5, 12),
            marital_status='single',
            country='Pakistan',
            city='Lahore',
            education='BS Computer Science',
            occupation='Software Developer',
            about='A short introduction.',
        )
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('profiles:edit'),
            {
                'gender': 'female',
                'date_of_birth': '1995-05-12',
                'marital_status': 'single',
                'country': 'Pakistan',
                'city': 'Karachi',
                'education': 'BS Computer Science',
                'occupation': 'Software Developer',
                'about': 'Updated introduction.',
            },
        )

        profile.refresh_from_db()
        self.assertRedirects(response, reverse('profiles:my_profile'))
        self.assertEqual(profile.city, 'Karachi')
        self.assertEqual(profile.about, 'Updated introduction.')

    def test_edit_profile_redirects_to_creation_when_profile_is_missing(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('profiles:edit'))

        self.assertRedirects(response, reverse('profiles:create'))

    def test_user_with_complete_profile_sees_own_information_and_image(self):
        picture = SimpleUploadedFile(
            'avatar.png',
            b'profile image contents',
            content_type='image/png',
        )
        profile = Profile.objects.create(
            user=self.user,
            profile_picture=picture,
            gender='female',
            date_of_birth=date(1995, 5, 12),
            marital_status='single',
            country='Pakistan',
            city='Lahore',
            education='BS Computer Science',
            occupation='Software Developer',
            about='A short introduction.',
        )
        self.client.force_login(self.user)

        response = self.client.get(self.dashboard_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Profile Completed')
        self.assertContains(response, '100%')
        self.assertContains(response, 'sampleuser')
        self.assertContains(response, 'Lahore')
        self.assertContains(response, 'Pakistan')
        self.assertContains(response, 'BS Computer Science')
        self.assertContains(response, 'Software Developer')
        self.assertContains(response, profile.profile_picture.url)
        self.assertContains(response, reverse('profiles:my_profile'))
        self.assertContains(response, reverse('profiles:edit'))
        self.assertContains(response, reverse('matchmaking:browse'))
        self.assertNotContains(response, self.user.email)
        self.assertNotContains(response, self.user.phone_number)

    def test_missing_required_profile_value_reduces_completion(self):
        profile = Profile.objects.create(
            user=self.user,
            profile_picture=SimpleUploadedFile(
                'avatar.png',
                b'profile image contents',
                content_type='image/png',
            ),
            gender='female',
            date_of_birth=date(1995, 5, 12),
            marital_status='single',
            country='Pakistan',
            city='Lahore',
            education='BS Computer Science',
            occupation='Software Developer',
            about='',
        )
        self.client.force_login(self.user)

        response = self.client.get(self.dashboard_url)

        self.assertEqual(response.context['profile_completion'], 89)
        self.assertFalse(response.context['profile_is_complete'])
        self.assertContains(response, 'Profile Incomplete')
        self.assertContains(response, '89%')
