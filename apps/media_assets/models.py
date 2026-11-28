from django.db import models

from apps.core.tenancy import TenantModel


class Media(TenantModel):
    class Kind(models.TextChoices):
        IMAGE = "image", "Image"
        VIDEO = "video", "Video"

    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.IMAGE)
    storage_key = models.CharField(max_length=512)
    thumb_key = models.CharField(max_length=512, blank=True, default="")
    alt_text = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "media"
        indexes = [
            models.Index(fields=["venue", "kind"], name="idx_media_venue_kind"),
        ]

    def __str__(self) -> str:
        return f"{self.kind}:{self.storage_key}"
