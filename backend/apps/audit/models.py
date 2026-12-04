import hashlib
import json
from django.db import models
from django.utils import timezone
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from apps.users.models import User
from simple_history.models import HistoricalRecords
from apps.core.models import TenantModel

class AuditLog(TenantModel):
    """
    Represents a cryptographically chained audit log entry (Phase 1.2).
    """
    history = HistoricalRecords()
    class Outcome(models.TextChoices):
        SUCCESS = 'SUCCESS', 'Success'
        FAILURE = 'FAILURE', 'Failure'

    timestamp = models.DateTimeField(default=timezone.now, editable=False)
    event_type = models.CharField(max_length=255)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    
    # Generic foreign key to the target resource
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.CharField(max_length=255)
    target_resource = GenericForeignKey('content_type', 'object_id')

    outcome = models.CharField(max_length=50, choices=Outcome.choices)
    metadata = models.JSONField(default=dict)

    # Cryptographic Chain Fields
    previous_hash = models.CharField(max_length=64, editable=False, default="0"*64)
    entry_hash = models.CharField(max_length=64, editable=False, unique=True, default="unset")

    def calculate_hash(self) -> str:
        """
        Calculates SHA-256 hash of the current entry including the previous hash (G30).
        """
        payload = {
            "timestamp": self.timestamp.strftime("%Y-%m-%d %H:%M:%S") if self.timestamp else None,
            "event_type": self.event_type,
            "actor_id": str(self.actor_id) if self.actor_id else None,
            "object_id": str(self.object_id) if self.object_id is not None else None,
            "outcome": self.outcome,
            "metadata": self.metadata,
            "previous_hash": self.previous_hash,
        }
        encoded_payload = json.dumps(payload, sort_keys=True, default=str).encode()
        return hashlib.sha256(encoded_payload).hexdigest()

    def save(self, *args, **kwargs):
        """
        Overrides save to enforce per-tenant cryptographic chaining (G21) with row-level locking.
        """
        from django.db import transaction

        if not self.timestamp:
            from django.utils import timezone

            self.timestamp = timezone.now()

        if not self.organization_id:
            from apps.core.context import get_current_organization_id

            self.organization_id = (
                get_current_organization_id()
                or self._infer_parent_organization_id()
                or (getattr(self.actor, "organization_id", None) if self.actor_id else None)
            )

        if not self.pk:
            with transaction.atomic():
                chain_qs = AuditLog.all_objects.filter(organization_id=self.organization_id)
                latest_entry = chain_qs.select_for_update().order_by("-timestamp", "-id").first()
                self.previous_hash = latest_entry.entry_hash if latest_entry else "0" * 64
                self.entry_hash = self.calculate_hash()
                super().save(*args, **kwargs)
            return

        super().save(*args, **kwargs)

    def verify_chain(self) -> bool:
        """
        Verifies the integrity of the per-tenant hash chain up to this entry (G2).
        """
        current = self
        while current:
            if current.entry_hash != current.calculate_hash():
                return False

            prev_hash = current.previous_hash
            if prev_hash == "0" * 64:
                return True

            current = AuditLog.all_objects.filter(
                organization_id=self.organization_id,
                entry_hash=prev_hash,
            ).first()
            if not current:
                return False
        return True

    def __str__(self):
        return f'{self.event_type} at {self.timestamp} (Hash: {self.entry_hash[:8]})'

class DriftAlert(TenantModel):
    """
    Represents an out-of-band access change detected by the platform (Phase 13.3).
    """
    history = HistoricalRecords()
    
    class RiskLevel(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        CRITICAL = 'CRITICAL', 'Critical'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Open'
        INVESTIGATING = 'INVESTIGATING', 'Investigating'
        RESOLVED = 'RESOLVED', 'Resolved'

    system = models.ForeignKey('systems.System', on_delete=models.CASCADE)
    user_email = models.EmailField()
    access_level = models.CharField(max_length=255)
    
    risk_level = models.CharField(max_length=20, choices=RiskLevel.choices, default=RiskLevel.MEDIUM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    
    detected_at = models.DateTimeField(auto_now_add=True)
    details = models.TextField()

    def __str__(self):
        return f"[{self.risk_level}] Drift on {self.system.name} for {self.user_email}"

class Webhook(TenantModel):
    """
    Represents a tenant-scoped outbound webhook for real-time notifications.
    """
    history = HistoricalRecords()
    name = models.CharField(max_length=120, blank=True, default="")
    service = models.CharField(max_length=40, blank=True, default="generic")
    url = models.URLField()
    events = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    last_triggered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['organization_id', 'url'], name='uniq_org_webhook_url'
            )
        ]

    def __str__(self):
        return self.url
