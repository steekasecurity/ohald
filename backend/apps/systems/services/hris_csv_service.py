"""Rippling-first vendor-agnostic HRIS CSV import and JML trigger service."""

import csv
import io
import logging
from typing import Any, Dict, Optional

from django.db import transaction
from django.utils import timezone

from apps.systems.models import System, SystemUser
from apps.systems.services.identity_registry import IdentityRegistryService
from apps.users.models import User

logger = logging.getLogger(__name__)

HRIS_PRESETS: Dict[str, Dict[str, str]] = {
    "rippling": {
        "employee_id": "Employee ID",
        "email": "Work Email",
        "name": "Full Name",
        "department": "Department",
        "title": "Job Title",
        "manager_email": "Manager Email",
        "status": "Employment Status",
    },
    "workday": {
        "employee_id": "Worker_ID",
        "email": "Primary_Work_Email",
        "name": "Legal_Name",
        "department": "Cost_Center_Department",
        "title": "Business_Title",
        "manager_email": "Manager_Email",
        "status": "Worker_Status",
    },
    "bamboohr": {
        "employee_id": "id",
        "email": "workEmail",
        "name": "displayName",
        "department": "department",
        "title": "jobTitle",
        "manager_email": "supervisorEmail",
        "status": "status",
    },
}

TERMINATED_STATUSES = {"terminated", "inactive", "offboarded", "separated", "disabled", "deactivated"}


class HRISCSVService:
    """Parses vendor-agnostic HRIS CSV exports (Rippling default) and drives JML automation."""

    def __init__(self) -> None:
        self.registry = IdentityRegistryService()

    @staticmethod
    def _pick_cell(
        row: Dict[str, Any], preferred_col: str, fallbacks: tuple[str, ...]
    ) -> str:
        lower_map = {str(k).strip().lower(): str(v or "").strip() for k, v in row.items() if k}
        if preferred_col and preferred_col.strip().lower() in lower_map:
            return lower_map[preferred_col.strip().lower()]
        for fb in fallbacks:
            if fb.lower() in lower_map:
                return lower_map[fb.lower()]
        return ""

    @transaction.atomic
    def import_csv_text(
        self,
        system: System,
        csv_text: str,
        preset: str = "rippling",
        column_mapping: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Import HRIS CSV rows into User + SystemUser and execute Joiner/Mover/Leaver policies."""
        from apps.reviews.services.lifecycle.jml_service import JMLAutomationService

        mapping = dict(HRIS_PRESETS.get(preset.lower(), HRIS_PRESETS["rippling"]))
        if column_mapping:
            mapping.update(column_mapping)

        reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
        jml_service = JMLAutomationService()

        rows_processed = 0
        joiners = 0
        movers = 0
        leavers = 0
        actions_created = 0

        for row in reader:
            email = self._pick_cell(
                row, mapping.get("email", ""), ("work email", "email", "work_email", "primary_work_email")
            ).lower()
            if not email or "@" not in email:
                continue

            emp_id = self._pick_cell(
                row, mapping.get("employee_id", ""), ("employee id", "employee_id", "worker_id", "id")
            ) or email
            full_name = self._pick_cell(
                row, mapping.get("name", ""), ("full name", "name", "full_name", "displayname", "legal_name")
            ) or email
            department = self._pick_cell(
                row, mapping.get("department", ""), ("department", "dept", "cost_center_department")
            ) or None
            title = self._pick_cell(
                row, mapping.get("title", ""), ("job title", "title", "jobtitle", "business_title")
            ) or None
            manager_email = self._pick_cell(
                row, mapping.get("manager_email", ""), ("manager email", "manager_email", "supervisoremail")
            ) or None
            raw_status = self._pick_cell(
                row, mapping.get("status", ""), ("employment status", "status", "worker_status")
            ) or "ACTIVE"

            is_terminated = raw_status.strip().lower() in TERMINATED_STATUSES
            existing_user = User.objects.filter(email__iexact=email).first()
            if existing_user is not None and (
                existing_user.is_superuser
                or existing_user.role == User.Role.GLOBAL_ADMIN
                or (
                    existing_user.organization_id is not None
                    and existing_user.organization_id != system.organization_id
                )
            ):
                logger.warning(
                    "Blocked cross-tenant or Global Admin HRIS CSV mutation for email=%s", email
                )
                continue

            is_new = existing_user is None
            was_active = bool(existing_user.is_active) if existing_user else False
            old_dept = existing_user.department if existing_user else None
            old_title = existing_user.title if existing_user else None

            if existing_user is None:
                user = User(
                    email=email,
                    name=full_name,
                    role=User.Role.EMPLOYEE,
                    department=department,
                    title=title,
                    manager_email=manager_email,
                    is_active=not is_terminated,
                    organization_id=system.organization_id,
                )
                user.set_unusable_password()
                user.save()
            else:
                user = existing_user
                user.name = full_name or user.name
                user.department = department
                user.title = title
                user.manager_email = manager_email
                user.is_active = not is_terminated
                if not user.organization_id and system.organization_id:
                    user.organization_id = system.organization_id
                user.save()

            sys_user, _ = SystemUser.all_objects.update_or_create(
                system=system,
                user_id=emp_id,
                defaults={
                    "name": full_name,
                    "email": email,
                    "status": "terminated" if is_terminated else "active",
                    "department": department,
                    "title": title,
                    "raw_data": {
                        "department": department,
                        "title": title,
                        "manager_email": manager_email,
                        "employment_status": raw_status,
                    },
                    "organization_id": system.organization_id,
                },
            )
            _ = sys_user

            jml_result = jml_service.process_hris_transition(
                user=user,
                is_new=is_new,
                was_active=was_active,
                old_department=old_dept,
                old_title=old_title,
            )
            joiners += jml_result["joiner"]
            movers += jml_result["mover"]
            leavers += jml_result["leaver"]
            actions_created += len(jml_result["actions"])
            rows_processed += 1

        system.last_sync = timezone.now()
        system.status = System.SystemStatus.ACTIVE
        system.save(update_fields=["last_sync", "status"])

        return {
            "status": "completed",
            "preset": preset,
            "rows_processed": rows_processed,
            "joiners": joiners,
            "movers": movers,
            "leavers": leavers,
            "lifecycle_actions_created": actions_created,
        }
