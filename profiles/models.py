from django.conf import settings
from django.db import models


class Profile(models.Model):

    GENDER_CHOICES = [
        ('male', 'Male'),
        ('female', 'Female'),
    ]

    MARITAL_STATUS_CHOICES = [
        ('single', 'Single'),
        ('divorced', 'Divorced'),
        ('widowed', 'Widowed'),
    ]

    # Relationship with Custom User Model
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile'
    )

    # Compulsory Profile Picture
    profile_picture = models.ImageField(
        upload_to='profile_pictures/',
        blank=False,
        null=False
    )

    # Personal Information
    gender = models.CharField(
        max_length=10,
        choices=GENDER_CHOICES
    )

    date_of_birth = models.DateField()

    marital_status = models.CharField(
        max_length=20,
        choices=MARITAL_STATUS_CHOICES,
        default='single'
    )

    # Location Information
    country = models.CharField(
        max_length=100,
        default='Pakistan'
    )

    city = models.CharField(max_length=100)

    # Education and Profession
    education = models.CharField(max_length=150)

    occupation = models.CharField(max_length=150)

    # Personal Introduction
    about = models.TextField(max_length=1000)

    # Profile Visibility
    is_public = models.BooleanField(default=True)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username}'s Profile"
