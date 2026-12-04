import uuid
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from encrypted_model_fields.fields import EncryptedTextField
from simple_history.models import HistoricalRecords

class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        # Note: We rely on User.set_password() to handle validation
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', 'GLOBAL_ADMIN')

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(email, password, **extra_fields)

class User(AbstractBaseUser, PermissionsMixin):
    """
    Represents a user in the system.
    """
    history = HistoricalRecords(excluded_fields=['password', 'totp_secret'])
    class Role(models.TextChoices):
        GLOBAL_ADMIN = 'GLOBAL_ADMIN', 'Global Admin'
        COMPANY_ADMIN = 'COMPANY_ADMIN', 'Company Admin'
        ANALYST = 'ANALYST', 'Analyst'
        EMPLOYEE = 'EMPLOYEE', 'Employee'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=255)
    role = models.CharField(max_length=50, choices=Role.choices)
    organization_id = models.UUIDField(null=True, blank=True)
    slack_id = models.CharField(max_length=50, null=True, blank=True, unique=True)
    department = models.CharField(max_length=255, null=True, blank=True)
    title = models.CharField(max_length=255, null=True, blank=True)
    manager_email = models.EmailField(null=True, blank=True)
    permissions = models.JSONField(default=list)
    totp_secret = EncryptedTextField(null=True, blank=True)
    totp_enabled = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']

    # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
    def set_password(self, raw_password):
        if raw_password:
             import django.contrib.auth.password_validation as validators
             validators.validate_password(raw_password, self)
        super().set_password(raw_password)

    def __str__(self):
        return self.email

class DeviceCode(models.Model):
    """
    Tracks a pending CLI login request (RFC 8628).
    """
    history = HistoricalRecords(excluded_fields=['device_code', 'user_code'])
    device_code = models.CharField(max_length=255, unique=True)
    user_code = models.CharField(max_length=10, unique=True)
    user = models.ForeignKey('User', on_delete=models.CASCADE, null=True, blank=True)
    is_authorized = models.BooleanField(default=False)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    def is_expired(self):
        from django.utils import timezone
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"Device Code {self.user_code} (Authorized: {self.is_authorized})"
