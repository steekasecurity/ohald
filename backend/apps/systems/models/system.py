from django.db import models
from simple_history.models import HistoricalRecords
from encrypted_model_fields.fields import EncryptedTextField
from apps.core.models import TenantModel

class System(TenantModel):
    """
    Represents an external system integrated with the platform.
    """
    history = HistoricalRecords(excluded_fields=['credentials'])
    class SystemType(models.TextChoices):
        HRIS = 'HRIS', 'HRIS'
        SAAS = 'SAAS', 'SaaS'
        CSV = 'CSV', 'CSV Upload'
        TICKETING = 'TICKETING', 'Ticketing System'

    class SystemStatus(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        INACTIVE = 'INACTIVE', 'Inactive'
        SYNCING = 'SYNCING', 'Syncing'

    class ConnectionMethod(models.TextChoices):
        API = 'API', 'API'
        MANUAL_UPLOAD = 'MANUAL_UPLOAD', 'Manual Upload'

    class ConnectorType(models.TextChoices):
        AWS = 'AWS', 'AWS'
        GCP = 'GCP', 'GCP'
        GOOGLE_WORKSPACE = 'GOOGLE_WORKSPACE', 'Google Workspace'
        AZURE_AD = 'AZURE_AD', 'Azure AD (Entra ID)'
        ATLASSIAN = 'ATLASSIAN', 'Atlassian'
        ZOOM = 'ZOOM', 'Zoom'
        AMPLITUDE = 'AMPLITUDE', 'Amplitude'
        GONG = 'GONG', 'Gong.io'
        SALESFORCE = 'SALESFORCE', 'Salesforce'
        SLACK = 'SLACK', 'Slack'
        S3_CSV = 'S3_CSV', 'S3 CSV File'
        DISCONNECTED = 'DISCONNECTED', 'Disconnected'
        JIRA = 'JIRA', 'Jira'
        SERVICENOW = 'SERVICENOW', 'ServiceNow'
        GITHUB = 'GITHUB', 'GitHub'
        GITLAB = 'GITLAB', 'GitLab'
        CLOUDFLARE = 'CLOUDFLARE', 'Cloudflare'
        HEYMARKET = 'HEYMARKET', 'Heymarket'
        CHILIPIPER = 'CHILIPIPER', 'Chili Piper'
        CLAUDE = 'CLAUDE', 'Claude.ai (Anthropic Admin)'
        HRIS_CSV = 'HRIS_CSV', 'HRIS CSV (Rippling/Workday/Agnostic)'
        CUSTOM_REST = 'CUSTOM_REST', 'Declarative REST Connector'
        SCIM = 'SCIM', 'SCIM 2.0'

    name = models.CharField(max_length=255)
    type = models.CharField(max_length=50, choices=SystemType.choices)
    connector_type = models.CharField(max_length=50, choices=ConnectorType.choices, default=ConnectorType.DISCONNECTED)
    external_id = models.CharField(max_length=255, null=True, blank=True, help_text="ID in the external system (e.g. AWS Account ID)")
    status = models.CharField(max_length=50, choices=SystemStatus.choices)
    connection_method = models.CharField(max_length=50, choices=ConnectionMethod.choices, default=ConnectionMethod.API)
    system_owner_email = models.EmailField(null=True, blank=True)
    system_owner_slack_id = models.CharField(max_length=50, null=True, blank=True)
    csv_template_url = models.URLField(null=True, blank=True)
    last_sync = models.DateTimeField(null=True, blank=True)
    credentials = EncryptedTextField()
    is_system_of_truth = models.BooleanField(default=False)
    config = models.JSONField(default=dict)

    def __str__(self):
        return self.name

class SystemAccount(TenantModel):
    """
    Represents a specific account or project within an integrated system (e.g., an AWS account or a GCP project).
    """
    history = HistoricalRecords()
    class AccountStatus(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        INACTIVE = 'INACTIVE', 'Inactive'

    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='accounts')
    account_id = models.CharField(max_length=255, help_text="The unique identifier for the account (e.g., AWS Account ID, GCP Project ID).")
    name = models.CharField(max_length=255)
    status = models.CharField(max_length=50, choices=AccountStatus.choices, default=AccountStatus.ACTIVE)
    metadata = models.JSONField(default=dict)

    class Meta:
        unique_together = ('system', 'account_id')

    def __str__(self):
        return f"{self.name} ({self.account_id})"



class SystemUser(TenantModel):
    """
    Represents a user as defined in an external system.
    """
    history = HistoricalRecords()
    class UserType(models.TextChoices):
        HUMAN = 'HUMAN', 'Human'
        SERVICE_ACCOUNT = 'SERVICE_ACCOUNT', 'Service Account'

    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='users')
    account = models.ForeignKey(SystemAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name='users')
    user_id = models.CharField(max_length=255, help_text="The unique identifier for the user in the external system.")
    name = models.CharField(max_length=255)
    email = models.EmailField()
    user_type = models.CharField(max_length=50, choices=UserType.choices, default=UserType.HUMAN)
    status = models.CharField(max_length=50, null=True, blank=True)
    department = models.CharField(max_length=255, null=True, blank=True)
    title = models.CharField(max_length=255, null=True, blank=True)
    role = models.CharField(max_length=255, null=True, blank=True)
    last_login = models.DateTimeField(null=True, blank=True)
    raw_data = models.JSONField(default=dict)

    class Meta:
        # If account is present, user_id should be unique within that account. 
        # If not, it's unique within the system.
        # However, for simplicity and backward compatibility, we'll keep it at system level
        # but consider that user_id might contain account info (like ARN).
        unique_together = ('system', 'user_id')

    def __str__(self):
        return f"{self.name} ({self.email}) on {self.system}"

class SystemGroup(TenantModel):
    """
    Represents a group in an external system.
    """
    history = HistoricalRecords()
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name='groups')
    account = models.ForeignKey(SystemAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name='groups')
    group_id = models.CharField(max_length=255, help_text="The unique identifier for the group in the external system.")
    name = models.CharField(max_length=255)
    members = models.ManyToManyField(SystemUser, related_name='groups')

    class Meta:
        unique_together = ('system', 'group_id')

    def __str__(self):
        return f"{self.name} on {self.system}"

class SystemAccess(TenantModel):
    """
    Represents a user's access to a resource in an external system.
    """
    history = HistoricalRecords()
    user = models.ForeignKey(SystemUser, on_delete=models.CASCADE, related_name='accesses')
    account = models.ForeignKey(SystemAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name='accesses')
    resource_type = models.CharField(max_length=50, help_text="e.g., 'group', 'role', 'application'.")
    resource_id = models.CharField(max_length=255)
    access_level = models.CharField(max_length=50, help_text="e.g., 'member', 'owner', 'admin'.")
    entitlements = models.JSONField(default=list, help_text="List of granular permissions or actions.")
    metadata = models.JSONField(default=dict, help_text="Additional context for the access.")

    def __str__(self):
        return f"{self.user} has {self.access_level} access to {self.resource_type} {self.resource_id}"


class SlackToken(models.Model):
    """
    Represents a Slack token for a user.
    """
    history = HistoricalRecords(excluded_fields=['access_token'])
    user = models.OneToOneField('users.User', on_delete=models.CASCADE)
    access_token = EncryptedTextField()
    scopes = models.JSONField(default=list)

    def __str__(self):
        return f"Slack token for {self.user}"

class DataCollectionRequest(models.Model):
    """
    Represents a request for data collection from a system owner.
    """
    class Status(models.TextChoices):
        REQUESTED = 'REQUESTED', 'Requested'
        FILE_RECEIVED = 'FILE_RECEIVED', 'File Received'
        FAILED = 'FAILED', 'Failed'

    history = HistoricalRecords()
    system = models.ForeignKey(System, on_delete=models.CASCADE)
    status = models.CharField(max_length=50, choices=Status.choices, default=Status.REQUESTED)
    slack_thread_ts = models.CharField(max_length=50, null=True, blank=True)
    received_file_url = models.URLField(null=True, blank=True)

    def __str__(self):
        return f"Data collection request for {self.system} ({self.status})"

class DiscoveredSystem(TenantModel):
    """
    Staging table for shadow systems found via discovery (Phase 18.3).
    """
    history = HistoricalRecords()
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Review'
        IGNORED = 'IGNORED', 'Ignored'
        ONBOARDED = 'ONBOARDED', 'Onboarded to Ohlad'

    name = models.CharField(max_length=255)
    external_id = models.CharField(max_length=255)
    system_type = models.CharField(max_length=100) # e.g. "AWS_ACCOUNT"
    source_hub = models.ForeignKey(System, on_delete=models.CASCADE, related_name='discovered_peers')
    
    status = models.CharField(max_length=50, choices=Status.choices, default=Status.PENDING)
    discovered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('source_hub', 'external_id')

    def __str__(self):
        return f"Discovered {self.system_type}: {self.name} ({self.status})"

