"""CSV import background processor with guaranteed temporary file cleanup and tenant binding."""

import csv
import logging
import os

from ..models import System, SystemUser

logger = logging.getLogger(__name__)


def process_csv(system_id: int, file_path: str) -> None:
    """Process an uploaded CSV file into SystemUser records and always unlink the temp file."""
    try:
        system = System.all_objects.get(id=system_id)
        field_mapping = (system.config or {}).get("field_mapping", {})
        user_id_field = field_mapping.get("user_id", "user_id")
        name_field = field_mapping.get("name", "name")
        email_field = field_mapping.get("email", "email")
        status_field = field_mapping.get("status", "status")
        dept_field = field_mapping.get("department", "department")
        title_field = field_mapping.get("title", "title")
        role_field = field_mapping.get("role", "role")

        with open(file_path, "r", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                raw_user_id = row.get(user_id_field)
                u_id = raw_user_id if raw_user_id else row.get(email_field)
                if not u_id:
                    continue
                SystemUser.all_objects.update_or_create(
                    system=system,
                    user_id=u_id,
                    defaults={
                        "name": row.get(name_field) or u_id,
                        "email": row.get(email_field) or "",
                        "status": row.get(status_field),
                        "department": row.get(dept_field),
                        "title": row.get(title_field),
                        "role": row.get(role_field),
                        "raw_data": dict(row),
                        "organization_id": system.organization_id,
                    },
                )
    except System.DoesNotExist:
        logger.warning("CSV upload target system_id=%s not found.", system_id)
    except Exception as exc:
        logger.error("Failed processing CSV for system_id=%s: %s", system_id, exc)
    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.unlink(file_path)
            except OSError:
                pass
