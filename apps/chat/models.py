from django.conf import settings
from django.db import models


class Conversation(models.Model):
    class Kind(models.TextChoices):
        AI = "ai", "AI Assistant"
        DOCTOR = "doctor", "My Doctor"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_conversations",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("user", "kind"),
                name="chat_one_conversation_per_user_kind",
            ),
        ]

    def __str__(self):
        return f"{self.user_id} {self.kind} chat"


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    blocked = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(
                fields=("conversation", "created_at"),
                name="chat_msg_conv_created_idx",
            ),
        ]
        ordering = ("created_at", "pk")

    def __str__(self):
        return f"{self.role} message in conversation {self.conversation_id}"


class ChatPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_preference",
    )
    use_profile_context = models.BooleanField(default=False)
    ai_consent_accepted_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Chat preferences for user {self.user_id}"
