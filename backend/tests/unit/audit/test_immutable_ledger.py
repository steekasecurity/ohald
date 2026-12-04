import pytest
from apps.audit.models import AuditLog
from apps.users.models import User
from django.contrib.contenttypes.models import ContentType

@pytest.mark.django_db
class TestCryptographicAuditLog:
    """
    Tests for Phase 1.2: Immutable Audit Ledger.
    """

    def test_audit_log_has_cryptographic_chain(self):
        """
        Verify that each audit log entry has a hash and references the previous entry's hash.
        """
        # Create first entry
        log1 = AuditLog.objects.create(
            event_type="TEST_START",
            outcome=AuditLog.Outcome.SUCCESS,
            content_type=ContentType.objects.get_for_model(User),
            object_id="1"
        )
        
        assert log1.entry_hash is not None
        assert log1.previous_hash == "0" * 64 # Genesis entry

        # Create second entry
        log2 = AuditLog.objects.create(
            event_type="TEST_SECOND",
            outcome=AuditLog.Outcome.SUCCESS,
            content_type=ContentType.objects.get_for_model(User),
            object_id="2"
        )

        assert log2.entry_hash is not None
        assert log2.previous_hash == log1.entry_hash
        assert log2.entry_hash != log1.entry_hash

    def test_audit_log_detects_tampering(self):
        """
        Verify that we can detect if a middle record's metadata was changed.
        """
        log1 = AuditLog.objects.create(event_type="X", outcome="SUCCESS", content_type=ContentType.objects.get_for_model(User), object_id="1")
        log2 = AuditLog.objects.create(event_type="Y", outcome="SUCCESS", content_type=ContentType.objects.get_for_model(User), object_id="2")
        
        # Tamper with log1
        AuditLog.objects.filter(id=log1.id).update(metadata={"hacked": True})
        
        # Validation should fail
        assert log2.verify_chain() is False

    def test_audit_log_verify_chain_empty(self):
        """
        Verify that a single genesis record passes verification.
        """
        log1 = AuditLog.objects.create(event_type="X", outcome="SUCCESS", content_type=ContentType.objects.get_for_model(User), object_id="1")
        assert log1.verify_chain() is True

    def test_audit_log_verify_chain_corrupted_previous_hash(self):
        """
        Verify that tampering with the previous_hash field is detected as a broken link.
        """
        log1 = AuditLog.objects.create(event_type="X", outcome="SUCCESS", content_type=ContentType.objects.get_for_model(User), object_id="1")
        log2 = AuditLog.objects.create(event_type="Y", outcome="SUCCESS", content_type=ContentType.objects.get_for_model(User), object_id="2")
        
        # Corrupt the chain link by manually updating log2's previous_hash
        AuditLog.objects.filter(id=log2.id).update(previous_hash="corrupt_hash_value_12345")
        
        log2.refresh_from_db()
        assert log2.verify_chain() is False
