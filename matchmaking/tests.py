import tempfile
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from profiles.models import Profile
from .models import InterestRequest


class BrowseMatchesTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_dir.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='viewer',
            email='viewer-private@example.com',
            phone_number='+923001112233',
            password='test-password-123',
        )
        self.browse_url = reverse('matchmaking:browse')

    def create_profile(self, username, **overrides):
        user_model = get_user_model()
        if username == self.user.username:
            user = self.user
        else:
            user = user_model.objects.create_user(
                username=username,
                email=f'{username}-private@example.com',
                phone_number='+923009991122',
                password='test-password-123',
            )
        profile_data = {
            'user': user,
            'profile_picture': SimpleUploadedFile(
                f'{username}.png',
                b'profile image contents',
                content_type='image/png',
            ),
            'gender': 'female',
            'date_of_birth': date(1995, 5, 12),
            'marital_status': 'single',
            'country': 'Pakistan',
            'city': 'Lahore',
            'education': 'BS Computer Science',
            'occupation': 'Software Developer',
            'about': 'A short introduction.',
            'is_public': True,
        }
        profile_data.update(overrides)
        return Profile.objects.create(**profile_data)

    def login_with_complete_profile(self):
        own_profile = self.create_profile('viewer')
        self.client.force_login(self.user)
        return own_profile

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.browse_url)

        self.assertRedirects(
            response,
            f'{reverse("accounts:login")}?next={self.browse_url}',
        )

    def test_user_without_profile_is_redirected_to_profile_creation_with_message(self):
        self.client.force_login(self.user)

        response = self.client.get(self.browse_url, follow=True)

        self.assertRedirects(response, reverse('profiles:create'))
        self.assertContains(response, 'Create your matrimonial profile')

    def test_user_with_incomplete_profile_is_redirected_to_edit(self):
        self.create_profile('viewer', about='')
        self.client.force_login(self.user)

        response = self.client.get(self.browse_url, follow=True)

        self.assertRedirects(response, reverse('profiles:edit'))
        self.assertContains(response, 'Complete your matrimonial profile')

    def test_public_profiles_are_shown_but_own_and_private_profiles_are_excluded(self):
        own_profile = self.login_with_complete_profile()
        public_profile = self.create_profile('publicperson')
        self.create_profile('privateperson', is_public=False)

        response = self.client.get(self.browse_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'publicperson')
        self.assertContains(response, 'Lahore')
        self.assertContains(response, 'BS Computer Science')
        self.assertContains(response, 'Software Developer')
        self.assertContains(response, public_profile.profile_picture.url)
        self.assertNotContains(response, own_profile.user.username)
        self.assertNotContains(response, 'privateperson')

    def test_age_is_calculated_accurately_and_contact_details_are_not_shown(self):
        self.login_with_complete_profile()
        today = timezone.localdate()
        birthday_passed = (today.month, today.day) >= (5, 12)
        expected_age = today.year - 1995 - (0 if birthday_passed else 1)
        self.create_profile(
            'candidate',
            date_of_birth=date(1995, 5, 12),
        )

        response = self.client.get(self.browse_url)

        self.assertContains(response, f'{expected_age} yrs')
        self.assertNotContains(response, 'candidate-private@example.com')
        self.assertNotContains(response, '+923009991122')
        self.assertNotContains(response, self.user.email)
        self.assertNotContains(response, self.user.phone_number)

    def test_missing_profile_picture_uses_a_fallback(self):
        self.login_with_complete_profile()
        self.create_profile('noimage', profile_picture='')

        response = self.client.get(self.browse_url)

        self.assertContains(response, 'noimage')
        self.assertContains(response, 'profile-placeholder')
        self.assertNotContains(response, 'src=""')

    def test_empty_state_is_shown_when_no_other_public_profiles_exist(self):
        self.login_with_complete_profile()

        response = self.client.get(self.browse_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No matches available right now')
        self.assertContains(response, 'Please check again later.')

    def test_search_matches_city_education_and_occupation_case_insensitively(self):
        self.login_with_complete_profile()
        self.create_profile('searchcandidate')

        for search_term in ('LAH', 'computer', 'DEVELOPER'):
            with self.subTest(search_term=search_term):
                response = self.client.get(self.browse_url, {'q': search_term})
                self.assertContains(response, 'searchcandidate')

    def test_gender_city_marital_status_and_education_filters(self):
        self.login_with_complete_profile()
        self.create_profile(
            'targetprofile',
            gender='male',
            city='Karachi',
            marital_status='divorced',
            education='MBA Finance',
        )
        self.create_profile('otherprofile')

        response = self.client.get(
            self.browse_url,
            {
                'gender': 'male',
                'city': 'KAR',
                'marital_status': 'divorced',
                'education': 'finance',
            },
        )

        self.assertContains(response, 'targetprofile')
        self.assertNotContains(response, 'otherprofile')

    def test_minimum_and_maximum_age_filters_use_accurate_birthdays(self):
        self.login_with_complete_profile()
        self.create_profile('age30', date_of_birth=date(1996, 6, 15))
        self.create_profile('age29', date_of_birth=date(1996, 6, 16))
        self.create_profile('age31', date_of_birth=date(1995, 6, 15))

        with patch('matchmaking.views.timezone.localdate', return_value=date(2026, 6, 15)):
            exact_age_response = self.client.get(
                self.browse_url,
                {'min_age': '30', 'max_age': '30'},
            )
            minimum_age_response = self.client.get(self.browse_url, {'min_age': '30'})
            maximum_age_response = self.client.get(self.browse_url, {'max_age': '30'})

        self.assertContains(exact_age_response, 'age30')
        self.assertNotContains(exact_age_response, 'age29')
        self.assertNotContains(exact_age_response, 'age31')
        self.assertContains(minimum_age_response, 'age30')
        self.assertContains(minimum_age_response, 'age31')
        self.assertNotContains(minimum_age_response, 'age29')
        self.assertContains(maximum_age_response, 'age30')
        self.assertContains(maximum_age_response, 'age29')
        self.assertNotContains(maximum_age_response, 'age31')

    def test_invalid_age_values_are_reported_without_breaking_results(self):
        self.login_with_complete_profile()
        self.create_profile('agecandidate')

        invalid_value_response = self.client.get(
            self.browse_url,
            {'min_age': 'not-a-number'},
        )
        conflicting_range_response = self.client.get(
            self.browse_url,
            {'min_age': '40', 'max_age': '20'},
        )

        self.assertEqual(invalid_value_response.status_code, 200)
        self.assertContains(invalid_value_response, 'Enter a whole number between 0 and 120.')
        self.assertContains(invalid_value_response, 'agecandidate')
        self.assertEqual(conflicting_range_response.status_code, 200)
        self.assertContains(
            conflicting_range_response,
            'Minimum age cannot be greater than maximum age.',
        )
        self.assertContains(conflicting_range_response, 'agecandidate')

    def test_search_with_no_results_shows_search_empty_state(self):
        self.login_with_complete_profile()

        response = self.client.get(self.browse_url, {'q': 'no-such-profile'})

        self.assertContains(response, 'No profiles match your search.')
        self.assertContains(response, 'Try changing your filters.')

    def test_multiple_filters_work_together_and_selected_values_are_preserved(self):
        self.login_with_complete_profile()
        self.create_profile(
            'combinedmatch',
            gender='male',
            city='Karachi',
            marital_status='single',
            education='MBA Finance',
            occupation='Financial Analyst',
        )
        self.create_profile(
            'wrongcity',
            gender='male',
            city='Lahore',
            marital_status='single',
            education='MBA Finance',
            occupation='Financial Analyst',
        )

        response = self.client.get(
            self.browse_url,
            {
                'q': 'financial',
                'gender': 'male',
                'city': 'kar',
                'marital_status': 'single',
                'education': 'mba',
            },
        )

        self.assertContains(response, 'combinedmatch')
        self.assertNotContains(response, 'wrongcity')
        self.assertContains(response, 'value="financial"')
        self.assertContains(response, 'value="kar"')
        self.assertContains(response, 'value="mba"')

    def test_pagination_shows_twelve_profiles_and_preserves_filters(self):
        self.login_with_complete_profile()
        for index in range(13):
            self.create_profile(f'pageprofile{index:02d}', city='Karachi')

        first_page = self.client.get(self.browse_url, {'city': 'kar'})
        second_page = self.client.get(self.browse_url, {'city': 'kar', 'page': '2'})

        self.assertEqual(first_page.context['page_obj'].paginator.count, 13)
        self.assertEqual(len(first_page.context['profiles']), 12)
        self.assertTrue(first_page.context['page_obj'].has_next())
        self.assertEqual(second_page.context['page_obj'].number, 2)
        self.assertEqual(len(second_page.context['profiles']), 1)
        self.assertEqual(second_page.context['pagination_query'], 'city=kar')
        self.assertContains(first_page, '?city=kar&amp;page=2')
        self.assertEqual(second_page.context['city_filter'], 'kar')

    def test_invalid_page_number_falls_back_to_first_page(self):
        self.login_with_complete_profile()
        self.create_profile('pagecandidate')

        response = self.client.get(self.browse_url, {'page': 'invalid'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].number, 1)

    def test_anonymous_user_cannot_access_profile_details(self):
        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(1,)),
        )

        self.assertRedirects(
            response,
            f'{reverse("accounts:login")}?next={reverse("matchmaking:profile_detail", args=(1,))}',
        )

    def test_completed_user_can_view_public_profile_details(self):
        self.login_with_complete_profile()
        profile = self.create_profile(
            'detailcandidate',
            about='A thoughtful introduction.',
        )

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(profile.pk,)),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'detailcandidate')
        self.assertContains(response, 'Lahore')
        self.assertContains(response, 'Pakistan')
        self.assertContains(response, 'BS Computer Science')
        self.assertContains(response, 'Software Developer')
        self.assertContains(response, 'A thoughtful introduction.')
        self.assertContains(response, profile.profile_picture.url)
        self.assertContains(response, 'Profile created:')
        self.assertContains(response, 'Last updated:')

    def test_user_without_profile_is_redirected_before_profile_detail(self):
        profile = self.create_profile('detailcandidate')
        self.client.force_login(self.user)

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(profile.pk,)),
            follow=True,
        )

        self.assertRedirects(response, reverse('profiles:create'))
        self.assertContains(response, 'Create your matrimonial profile')

    def test_incomplete_user_is_redirected_before_profile_detail(self):
        self.create_profile('viewer', about='')
        profile = self.create_profile('detailcandidate')
        self.client.force_login(self.user)

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(profile.pk,)),
            follow=True,
        )

        self.assertRedirects(response, reverse('profiles:edit'))
        self.assertContains(response, 'Complete your matrimonial profile')

    def test_user_cannot_view_own_profile_through_detail_route(self):
        own_profile = self.login_with_complete_profile()

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(own_profile.pk,)),
        )

        self.assertEqual(response.status_code, 404)

    def test_private_and_nonexistent_profiles_return_not_found(self):
        self.login_with_complete_profile()
        private_profile = self.create_profile('privatecandidate', is_public=False)

        private_response = self.client.get(
            reverse('matchmaking:profile_detail', args=(private_profile.pk,)),
        )
        nonexistent_response = self.client.get(
            reverse('matchmaking:profile_detail', args=(999999,)),
        )

        self.assertEqual(private_response.status_code, 404)
        self.assertEqual(nonexistent_response.status_code, 404)

    def test_detail_displays_age_but_not_birth_date_or_contact_information(self):
        self.login_with_complete_profile()
        profile = self.create_profile(
            'privacycandidate',
            date_of_birth=date(1990, 5, 12),
            about='<script>alert("unsafe")</script>',
        )
        detail_url = reverse('matchmaking:profile_detail', args=(profile.pk,))

        with patch('matchmaking.views.timezone.localdate', return_value=date(2026, 6, 15)):
            response = self.client.get(detail_url)

        self.assertContains(response, '36 years old')
        self.assertNotContains(response, '12 May 1990')
        self.assertNotContains(response, 'privacycandidate-private@example.com')
        self.assertNotContains(response, '+923009991122')
        self.assertNotContains(response, self.user.email)
        self.assertNotContains(response, self.user.phone_number)
        self.assertContains(response, '&lt;script&gt;alert(&quot;unsafe&quot;)&lt;/script&gt;')
        self.assertNotContains(response, '<script>alert("unsafe")</script>')

    def test_missing_profile_picture_uses_detail_page_fallback(self):
        self.login_with_complete_profile()
        profile = self.create_profile('noimagecandidate', profile_picture='')

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(profile.pk,)),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'noimagecandidate')
        self.assertContains(response, 'profile-placeholder')
        self.assertNotContains(response, 'src=""')

    def test_browse_view_profile_button_links_to_detail_and_preserves_filters(self):
        self.login_with_complete_profile()
        profile = self.create_profile('linkedcandidate')

        response = self.client.get(self.browse_url, {'q': 'lahore', 'page': '1'})
        detail_link = (
            f'{reverse("matchmaking:profile_detail", args=(profile.pk,))}'
            '?q=lahore&amp;page=1'
        )

        self.assertContains(response, 'View Profile')
        self.assertContains(response, detail_link)

        detail_response = self.client.get(
            reverse('matchmaking:profile_detail', args=(profile.pk,)),
            {'q': 'lahore', 'page': '1'},
        )
        self.assertContains(
            detail_response,
            f'{reverse("matchmaking:browse")}?q=lahore&amp;page=1',
        )


class InterestRequestTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_dir.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        self.sender = self.create_user('sender')
        self.receiver = self.create_user('receiver')
        self.other_user = self.create_user('otheruser')

    def create_user(self, username):
        return get_user_model().objects.create_user(
            username=username,
            email=f'{username}-secret@example.com',
            phone_number='+923001234567',
            password='test-password-123',
        )

    def create_profile(self, user, **overrides):
        profile_data = {
            'user': user,
            'profile_picture': SimpleUploadedFile(
                f'{user.username}.png',
                b'profile image contents',
                content_type='image/png',
            ),
            'gender': 'female',
            'date_of_birth': date(1995, 5, 12),
            'marital_status': 'single',
            'country': 'Pakistan',
            'city': f'{user.username} City',
            'education': 'BS Computer Science',
            'occupation': 'Software Developer',
            'about': 'A short introduction.',
            'is_public': True,
        }
        profile_data.update(overrides)
        return Profile.objects.create(**profile_data)

    def create_interest(self, sender=None, receiver=None, status=InterestRequest.Status.PENDING):
        return InterestRequest.objects.create(
            sender=sender or self.sender,
            receiver=receiver or self.receiver,
            status=status,
        )

    def send_url(self, profile=None):
        profile = profile or Profile.objects.get(user=self.receiver)
        return reverse('matchmaking:send_interest', args=(profile.pk,))

    def respond_url(self, interest):
        return reverse('matchmaking:respond_interest', args=(interest.pk,))

    def test_authenticated_user_can_send_interest(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.client.force_login(self.sender)

        response = self.client.post(self.send_url(receiver_profile), follow=True)

        interest = InterestRequest.objects.get(sender=self.sender, receiver=self.receiver)
        self.assertRedirects(
            response,
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
        )
        self.assertEqual(interest.status, InterestRequest.Status.PENDING)
        self.assertContains(response, 'Your interest request has been sent.')
        self.assertContains(response, 'Interest Request Sent')

    def test_anonymous_user_is_redirected_and_cannot_create_interest(self):
        self.create_profile(self.receiver)

        response = self.client.post(self.send_url())

        self.assertRedirects(
            response,
            f'{reverse("accounts:login")}?next={self.send_url()}',
        )
        self.assertFalse(InterestRequest.objects.exists())

    def test_sender_without_complete_profile_cannot_send_interest(self):
        self.create_profile(self.sender, about='')
        receiver_profile = self.create_profile(self.receiver)
        self.client.force_login(self.sender)

        response = self.client.post(
            self.send_url(receiver_profile),
            follow=True,
        )

        self.assertRedirects(response, reverse('profiles:edit'))
        self.assertContains(response, 'Complete your matrimonial profile')
        self.assertFalse(InterestRequest.objects.exists())

    def test_user_cannot_send_interest_to_self(self):
        own_profile = self.create_profile(self.sender)
        self.client.force_login(self.sender)

        response = self.client.post(self.send_url(own_profile))

        self.assertEqual(response.status_code, 404)
        self.assertFalse(InterestRequest.objects.exists())

    def test_user_cannot_send_interest_to_private_profile(self):
        self.create_profile(self.sender)
        private_profile = self.create_profile(self.receiver, is_public=False)
        self.client.force_login(self.sender)

        response = self.client.post(self.send_url(private_profile))

        self.assertEqual(response.status_code, 404)
        self.assertFalse(InterestRequest.objects.exists())

    def test_duplicate_interest_request_is_not_created(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.client.force_login(self.sender)

        self.client.post(self.send_url(receiver_profile))
        response = self.client.post(self.send_url(receiver_profile), follow=True)

        self.assertEqual(
            InterestRequest.objects.filter(sender=self.sender, receiver=self.receiver).count(),
            1,
        )
        self.assertContains(response, 'Your interest request has already been sent.')

    def test_get_request_cannot_create_interest(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.client.force_login(self.sender)

        response = self.client.get(self.send_url(receiver_profile))

        self.assertEqual(response.status_code, 405)
        self.assertFalse(InterestRequest.objects.exists())

    def test_send_interest_form_is_csrf_protected(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.sender)

        response = csrf_client.post(self.send_url(receiver_profile))

        self.assertEqual(response.status_code, 403)
        self.assertFalse(InterestRequest.objects.exists())

    def test_receiver_can_accept_or_reject_pending_request(self):
        accepted_request = self.create_interest()
        rejected_request = self.create_interest(
            sender=self.other_user,
            receiver=self.receiver,
        )
        self.client.force_login(self.receiver)

        accept_response = self.client.post(
            self.respond_url(accepted_request),
            {'action': 'accept'},
        )
        reject_response = self.client.post(
            self.respond_url(rejected_request),
            {'action': 'reject'},
        )

        accepted_request.refresh_from_db()
        rejected_request.refresh_from_db()
        self.assertRedirects(accept_response, reverse('matchmaking:received_interests'))
        self.assertRedirects(reject_response, reverse('matchmaking:received_interests'))
        self.assertEqual(accepted_request.status, InterestRequest.Status.ACCEPTED)
        self.assertEqual(rejected_request.status, InterestRequest.Status.REJECTED)

    def test_sender_cannot_accept_or_reject_own_outgoing_request(self):
        interest = self.create_interest()
        self.client.force_login(self.sender)

        for action in ('accept', 'reject'):
            with self.subTest(action=action):
                response = self.client.post(
                    self.respond_url(interest),
                    {'action': action},
                )
                self.assertEqual(response.status_code, 404)

        interest.refresh_from_db()
        self.assertEqual(interest.status, InterestRequest.Status.PENDING)

    def test_unrelated_user_cannot_modify_interest_request(self):
        interest = self.create_interest()
        self.client.force_login(self.other_user)

        response = self.client.post(
            self.respond_url(interest),
            {'action': 'accept'},
        )

        interest.refresh_from_db()
        self.assertEqual(response.status_code, 404)
        self.assertEqual(interest.status, InterestRequest.Status.PENDING)

    def test_terminal_request_status_cannot_be_changed_again(self):
        accepted_request = self.create_interest(status=InterestRequest.Status.ACCEPTED)
        rejected_request = self.create_interest(
            sender=self.other_user,
            receiver=self.receiver,
            status=InterestRequest.Status.REJECTED,
        )
        self.client.force_login(self.receiver)

        accepted_response = self.client.post(
            self.respond_url(accepted_request),
            {'action': 'reject'},
            follow=True,
        )
        rejected_response = self.client.post(
            self.respond_url(rejected_request),
            {'action': 'accept'},
            follow=True,
        )

        accepted_request.refresh_from_db()
        rejected_request.refresh_from_db()
        self.assertEqual(accepted_request.status, InterestRequest.Status.ACCEPTED)
        self.assertEqual(rejected_request.status, InterestRequest.Status.REJECTED)
        self.assertContains(accepted_response, 'already been handled')
        self.assertContains(rejected_response, 'already been handled')

    def test_arbitrary_status_submission_does_not_change_request(self):
        interest = self.create_interest()
        self.client.force_login(self.receiver)

        response = self.client.post(
            self.respond_url(interest),
            {'status': 'accepted'},
            follow=True,
        )

        interest.refresh_from_db()
        self.assertEqual(interest.status, InterestRequest.Status.PENDING)
        self.assertContains(response, 'Choose a valid response')

    def test_rejected_request_cannot_be_resent(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.create_interest(status=InterestRequest.Status.REJECTED)
        self.client.force_login(self.sender)

        response = self.client.post(self.send_url(receiver_profile), follow=True)

        self.assertEqual(InterestRequest.objects.count(), 1)
        self.assertContains(response, 'A previous request was declined')
        self.assertContains(response, 'cannot send another request')

    def test_database_constraints_prevent_duplicate_and_self_requests(self):
        self.create_interest()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                InterestRequest.objects.create(
                    sender=self.sender,
                    receiver=self.receiver,
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                InterestRequest.objects.create(
                    sender=self.sender,
                    receiver=self.sender,
                )

    def test_received_and_sent_lists_are_private_and_hide_contact_details(self):
        self.create_profile(self.sender)
        self.create_profile(self.receiver)
        self.create_profile(self.other_user)
        received_request = self.create_interest(sender=self.sender, receiver=self.receiver)
        sent_request = self.create_interest(sender=self.receiver, receiver=self.other_user)
        self.client.force_login(self.receiver)

        received_response = self.client.get(reverse('matchmaking:received_interests'))
        sent_response = self.client.get(reverse('matchmaking:sent_interests'))

        self.assertContains(received_response, 'sender')
        self.assertNotContains(received_response, 'otheruser')
        self.assertContains(sent_response, 'otheruser')
        self.assertNotContains(sent_response, 'sender')
        for response in (received_response, sent_response):
            self.assertNotContains(response, 'sender-secret@example.com')
            self.assertNotContains(response, 'receiver-secret@example.com')
            self.assertNotContains(response, 'otheruser-secret@example.com')
            self.assertNotContains(response, '+923001234567')
        self.assertEqual(received_request.receiver, self.receiver)
        self.assertEqual(sent_request.sender, self.receiver)

    def test_another_users_lists_show_only_their_own_requests(self):
        self.create_profile(self.sender)
        self.create_profile(self.receiver)
        self.create_profile(self.other_user)
        self.create_interest(sender=self.sender, receiver=self.receiver)
        self.client.force_login(self.other_user)

        received_response = self.client.get(reverse('matchmaking:received_interests'))
        sent_response = self.client.get(reverse('matchmaking:sent_interests'))

        self.assertContains(received_response, 'You have no interest requests yet.')
        self.assertContains(sent_response, 'You have not sent any interest requests yet.')
        self.assertNotContains(received_response, 'sender')
        self.assertNotContains(sent_response, 'receiver')

    def test_interest_lists_and_response_actions_require_authentication(self):
        interest = self.create_interest()

        for url in (
            reverse('matchmaking:received_interests'),
            reverse('matchmaking:sent_interests'),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response,
                    f'{reverse("accounts:login")}?next={url}',
                )

        response = self.client.post(
            self.respond_url(interest),
            {'action': 'accept'},
        )
        self.assertRedirects(
            response,
            f'{reverse("accounts:login")}?next={self.respond_url(interest)}',
        )

    def test_get_request_cannot_change_interest_status(self):
        interest = self.create_interest()
        self.client.force_login(self.receiver)

        response = self.client.get(self.respond_url(interest))

        interest.refresh_from_db()
        self.assertEqual(response.status_code, 405)
        self.assertEqual(interest.status, InterestRequest.Status.PENDING)

    def test_accept_and_reject_forms_are_csrf_protected(self):
        interest = self.create_interest()
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.receiver)

        response = csrf_client.post(
            self.respond_url(interest),
            {'action': 'accept'},
        )

        interest.refresh_from_db()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(interest.status, InterestRequest.Status.PENDING)

    def test_detail_shows_send_button_and_existing_incoming_interest(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.client.force_login(self.sender)

        first_response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
        )
        outgoing_request = self.create_interest()
        pending_response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
        )
        receiver_client = Client()
        receiver_client.force_login(self.receiver)
        receiver_client.post(self.respond_url(outgoing_request), {'action': 'accept'})
        accepted_response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
        )
        self.create_interest(sender=self.receiver, receiver=self.sender)
        incoming_response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
        )

        self.assertContains(first_response, 'Send Interest')
        self.assertContains(pending_response, 'Interest Request Sent')
        self.assertContains(accepted_response, 'Interest Accepted')
        self.assertContains(incoming_response, 'This member has sent you an interest request')

    def test_empty_interest_lists_show_helpful_states(self):
        self.client.force_login(self.sender)

        received_response = self.client.get(reverse('matchmaking:received_interests'))
        sent_response = self.client.get(reverse('matchmaking:sent_interests'))

        self.assertContains(received_response, 'You have no interest requests yet.')
        self.assertContains(sent_response, 'You have not sent any interest requests yet.')

    def test_dashboard_links_to_sent_and_received_interests(self):
        self.client.force_login(self.sender)

        response = self.client.get(reverse('dashboard:home'))

        self.assertContains(response, reverse('matchmaking:sent_interests'))
        self.assertContains(response, reverse('matchmaking:received_interests'))

    def test_pending_request_hides_phone_completely_on_profile_detail(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.create_interest()
        self.client.force_login(self.sender)

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
            follow=True,
        )

        self.assertContains(
            response,
            'Contact information is hidden until the interest request is accepted.',
        )
        self.assertNotContains(response, self.receiver.phone_number)
        self.assertNotContains(response, self.receiver.email)
        self.assertNotContains(response, f'tel:{self.receiver.phone_number}')
        self.assertNotContains(response, f'data-phone="{self.receiver.phone_number}"')

    def test_rejected_request_does_not_grant_contact_access(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.create_interest(status=InterestRequest.Status.REJECTED)
        self.client.force_login(self.sender)

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
        )

        self.assertNotContains(response, self.receiver.phone_number)
        self.assertNotContains(response, f'tel:{self.receiver.phone_number}')
        self.assertContains(
            response,
            'Contact information is hidden until the interest request is accepted.',
        )

    def test_accepted_request_grants_sender_access_to_receiver_phone(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.create_interest(status=InterestRequest.Status.ACCEPTED)
        self.client.force_login(self.sender)

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
        )

        self.assertContains(response, 'Contact access is enabled')
        self.assertContains(response, self.receiver.phone_number)
        self.assertContains(response, f'tel:{self.receiver.phone_number}')
        self.assertNotContains(response, self.receiver.email)

    def test_accepted_request_grants_receiver_access_to_sender_phone(self):
        sender_profile = self.create_profile(self.sender)
        self.create_profile(self.receiver)
        self.create_interest(status=InterestRequest.Status.ACCEPTED)
        self.client.force_login(self.receiver)

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(sender_profile.pk,)),
        )

        self.assertContains(response, self.sender.phone_number)
        self.assertContains(response, f'tel:{self.sender.phone_number}')
        self.assertNotContains(response, self.sender.email)

    def test_accepted_request_between_others_does_not_grant_access(self):
        sender_profile = self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.create_profile(self.other_user)
        self.create_interest(status=InterestRequest.Status.ACCEPTED)
        self.client.force_login(self.other_user)

        for profile in (sender_profile, receiver_profile):
            with self.subTest(profile=profile.user.username):
                response = self.client.get(
                    reverse('matchmaking:profile_detail', args=(profile.pk,)),
                )
                self.assertContains(
                    response,
                    'Contact information is hidden until the interest request is accepted.',
                )
                self.assertNotContains(response, self.sender.phone_number)
                self.assertNotContains(response, self.receiver.phone_number)

    def test_anonymous_user_cannot_access_contact_information(self):
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.create_interest(status=InterestRequest.Status.ACCEPTED)

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
            follow=True,
        )

        self.assertRedirects(
            response,
            f'{reverse("accounts:login")}?next={reverse("matchmaking:profile_detail", args=(receiver_profile.pk,))}',
        )
        self.assertNotContains(response, self.receiver.phone_number)

    def test_accepted_request_with_missing_phone_displays_safe_message(self):
        self.receiver.phone_number = ''
        self.receiver.save(update_fields=['phone_number'])
        self.create_profile(self.sender)
        receiver_profile = self.create_profile(self.receiver)
        self.create_interest(status=InterestRequest.Status.ACCEPTED)
        self.client.force_login(self.sender)

        response = self.client.get(
            reverse('matchmaking:profile_detail', args=(receiver_profile.pk,)),
            follow=True,
        )

        self.assertContains(response, 'Phone number has not been provided.')
        self.assertNotContains(response, 'tel:')

    def test_accepted_interest_lists_show_phone_only_to_participants(self):
        self.create_profile(self.sender)
        self.create_profile(self.receiver)
        self.create_interest(status=InterestRequest.Status.ACCEPTED)
        self.client.force_login(self.sender)
        sent_response = self.client.get(reverse('matchmaking:sent_interests'))

        self.client.force_login(self.receiver)
        received_response = self.client.get(reverse('matchmaking:received_interests'))

        self.assertContains(sent_response, 'Contact Details')
        self.assertContains(sent_response, self.receiver.phone_number)
        self.assertContains(sent_response, f'tel:{self.receiver.phone_number}')
        self.assertContains(received_response, 'Contact Details')
        self.assertContains(received_response, self.sender.phone_number)
        self.assertContains(received_response, f'tel:{self.sender.phone_number}')
        for response in (sent_response, received_response):
            self.assertNotContains(response, self.sender.email)
            self.assertNotContains(response, self.receiver.email)

    def test_pending_and_rejected_interest_lists_do_not_show_phone_numbers(self):
        self.create_profile(self.sender)
        self.create_profile(self.receiver)
        pending = self.create_interest()
        rejected = self.create_interest(sender=self.other_user, receiver=self.receiver,
                                        status=InterestRequest.Status.REJECTED)
        self.client.force_login(self.receiver)

        response = self.client.get(reverse('matchmaking:received_interests'))

        self.assertNotContains(response, self.sender.phone_number)
        self.assertNotContains(response, self.other_user.phone_number)
        self.assertNotContains(response, f'tel:{self.sender.phone_number}')
        self.assertNotContains(response, f'tel:{self.other_user.phone_number}')
        self.assertEqual(pending.status, InterestRequest.Status.PENDING)
        self.assertEqual(rejected.status, InterestRequest.Status.REJECTED)

    def test_private_profile_no_longer_exposes_contact_from_interest_list(self):
        self.create_profile(self.sender, is_public=False)
        self.create_profile(self.receiver)
        self.create_interest(status=InterestRequest.Status.ACCEPTED)
        self.client.force_login(self.receiver)

        response = self.client.get(reverse('matchmaking:received_interests'))

        self.assertNotContains(response, self.sender.phone_number)
        self.assertNotContains(response, 'sender City')
        self.assertContains(response, 'Profile unavailable')
