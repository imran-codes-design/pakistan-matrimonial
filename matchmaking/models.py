from django.conf import settings
from django.db import models
from django.db.models import F, Q


class InterestRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACCEPTED = 'accepted', 'Accepted'
        REJECTED = 'rejected', 'Rejected'

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_interest_requests',
    )
    receiver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_interest_requests',
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('sender', 'receiver'),
                name='uniq_interest_sender_receiver',
            ),
            models.CheckConstraint(
                condition=~Q(sender=F('receiver')),
                name='interest_sender_not_receiver',
            ),
        ]
        indexes = [
            models.Index(
                fields=('receiver', 'status', '-created_at'),
                name='ir_received_status_date_idx',
            ),
            models.Index(
                fields=('sender', '-created_at'),
                name='ir_sent_created_idx',
            ),
        ]

    def __str__(self):
        return f'{self.sender.username} -> {self.receiver.username} [{self.status}]'
