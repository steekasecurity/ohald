"""Zero-downtime Fernet key rotation command for encrypted database columns."""

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction


class Command(BaseCommand):
    """Re-encrypts `System.credentials`, `SlackToken.access_token`, and `User.totp_secret`."""

    help = "Re-encrypt all EncryptedTextField database columns from the active key to --new-key."

    def add_arguments(self, parser):
        parser.add_argument(
            "--new-key",
            required=True,
            help="Target base64-encoded 32-byte Fernet key.",
        )

    def handle(self, *args, **options):
        old_key = getattr(settings, "FIELD_ENCRYPTION_KEY", None)
        new_key = options["new_key"].strip()
        if not old_key:
            raise CommandError("Current FIELD_ENCRYPTION_KEY is not configured.")
        try:
            old_fernet = Fernet(old_key.encode() if isinstance(old_key, str) else old_key)
            new_fernet = Fernet(new_key.encode())
        except Exception as exc:
            raise CommandError(f"Invalid Fernet key format: {exc}") from exc

        targets = [
            ("systems_system", "id", "credentials"),
            ("systems_slacktoken", "id", "access_token"),
            ("users_user", "id", "totp_secret"),
        ]
        rotated = 0
        with transaction.atomic(), connection.cursor() as cursor:
            for table, pk_col, col in targets:
                cursor.execute(f"SELECT {pk_col}, {col} FROM {table} WHERE {col} IS NOT NULL AND {col} != ''")  # nosec B608
                rows = cursor.fetchall()
                for pk_val, ciphertext in rows:
                    raw = ciphertext.encode() if isinstance(ciphertext, str) else bytes(ciphertext)
                    plaintext = old_fernet.decrypt(raw)
                    re_encrypted = new_fernet.encrypt(plaintext).decode("ascii")
                    cursor.execute(
                        f"UPDATE {table} SET {col} = %s WHERE {pk_col} = %s",  # nosec B608
                        [re_encrypted, pk_val],
                    )
                    rotated += 1

        self.stdout.write(self.style.SUCCESS(f"Rotated {rotated} encrypted field values."))
