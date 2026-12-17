from django.contrib.auth import get_user_model
from django.contrib.staticfiles.finders import find
from django.test import TestCase
from django.urls import reverse


class HomepageTests(TestCase):
    def test_homepage_renders_public_sections_and_local_hero_asset(self):
        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your journey to a')
        self.assertContains(response, 'Privacy first')
        self.assertContains(response, 'How It Works')
        self.assertContains(response, reverse('accounts:login'))
        self.assertContains(response, reverse('accounts:register'))
        self.assertIsNotNone(find('core/images/hero-couple.svg'))

    def test_anonymous_navigation_uses_login_and_registration_links(self):
        response = self.client.get(reverse('core:home'))

        self.assertContains(response, f'href="{reverse("accounts:login")}"')
        self.assertContains(response, f'href="{reverse("accounts:register")}"')
        self.assertNotContains(response, reverse('dashboard:home'))
        self.assertNotContains(response, reverse('accounts:logout'))

    def test_privacy_section_uses_local_lazy_loaded_wedding_photo(self):
        response = self.client.get(reverse('core:home'))

        self.assertContains(response, 'src="/static/core/images/hero-couple.jpg"')
        self.assertContains(response, 'alt="Pakistani bride in traditional red attire and groom in a sherwani seated together at their wedding"')
        self.assertContains(response, 'loading="lazy"')
        self.assertIsNotNone(find('core/images/hero-couple.jpg'))

    def test_authenticated_navigation_uses_dashboard_and_post_logout_form(self):
        user = get_user_model().objects.create_user(
            username='homepage-member',
            password='test-password',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{reverse("dashboard:home")}"')
        self.assertContains(response, f'action="{reverse("accounts:logout")}"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(response, reverse('matchmaking:browse'))
        self.assertNotContains(response, f'href="{reverse("accounts:login")}"')
