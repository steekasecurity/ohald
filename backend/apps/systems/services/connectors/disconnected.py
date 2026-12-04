import logging
import json
import csv
import io
from typing import Dict, Any, List, Union
from .base import BaseConnector

logger = logging.getLogger(__name__)

class DisconnectedConnector(BaseConnector):
    """
    Connector for systems that are not directly connected via API.
    Data is ingested via push (JSON/CSV) to the ingest endpoint.
    """

    SUPPORTS_SNAPSHOT_PRUNING = False

    def sync(self) -> Dict[str, Any]:
        """
        Disconnected systems do not support pull-based sync.
        """
        logger.info(f"Sync requested for disconnected system {self.system.name}, but it is push-based.")
        return {"status": "skipped", "message": "System is disconnected (push-based). Use ingest endpoint."}

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        """
        Disconnected systems do not support pull-based sync.
        """
        return self.sync()

    def test_connection(self) -> bool:
        """
        For disconnected systems, there is no active connection to test.
        We assume it's 'connected' if the system exists and is active.
        """
        return True

    def ingest(self, data: Union[Dict, List, str], format: str = 'json') -> Dict[str, Any]:
        """
        Process ingested data.
        
        Args:
            data: The data to ingest. Can be a dict/list (JSON) or string (CSV).
            format: 'json' or 'csv'.
        
        Returns:
            Statistics of the ingestion.
        """
        logger.info(f"Ingesting data for system {self.system.name} (format: {format})")
        
        parsed_data = []

        try:
            if format.lower() == 'csv':
                if isinstance(data, str):
                    # Parse CSV string
                    f = io.StringIO(data)
                    reader = csv.DictReader(f)
                    parsed_data = list(reader)
                elif isinstance(data, list):
                    parsed_data = data
                else:
                    raise ValueError("For CSV format, data must be a string or list of dicts.")
            elif format.lower() == 'json':
                if isinstance(data, (dict, list)):
                    parsed_data = data if isinstance(data, list) else [data]
                elif isinstance(data, str):
                     parsed_data = json.loads(data)
                     if isinstance(parsed_data, dict):
                         parsed_data = [parsed_data]
                else:
                    raise ValueError("Invalid data format for JSON.")
            else:
                 raise ValueError(f"Unsupported format: {format}")

            # Here we would typically delegate to an inventory service to save the data
            # For now, we will just return the count of items processed
            # In a real implementation, we would map this data to SystemUser/SystemGroup/etc.
            
            # Placeholder for saving logic
            self._process_parsed_data(parsed_data)

            return {
                "status": "success",
                "items_processed": len(parsed_data),
                "format": format
            }

        except Exception as e:
            logger.error(f"Error ingesting data for system {self.system.name}: {str(e)}")
            raise e

    def _process_parsed_data(self, data: List[Dict[str, Any]]):
        """
        Internal method to process and save the parsed data.
        """
        from ...models import SystemUser
        
        field_mapping = self.system.config.get('field_mapping', {})
        # Default mapping
        user_id_field = field_mapping.get('user_id', 'user_id')
        name_field = field_mapping.get('name', 'name')
        email_field = field_mapping.get('email', 'email')
        status_field = field_mapping.get('status', 'status')
        dept_field = field_mapping.get('department', 'department')
        title_field = field_mapping.get('title', 'title')
        role_field = field_mapping.get('role', 'role')

        count = 0
        for row in data:
            raw_user_id = row.get(user_id_field) or row.get('id')
            email_val = row.get(email_field) or ''
            u_id = raw_user_id if raw_user_id else email_val

            if not u_id:
                continue

            name_val = row.get(name_field) or (email_val.split('@')[0] if '@' in email_val else str(u_id))

            SystemUser.all_objects.update_or_create(
                system=self.system,
                user_id=str(u_id),
                defaults={
                    'name': name_val,
                    'email': email_val or f"{u_id}@disconnected.local",
                    'status': row.get(status_field),
                    'department': row.get(dept_field),
                    'title': row.get(title_field),
                    'role': row.get(role_field),
                    'raw_data': row,
                    'organization_id': self.system.organization_id,
                }
            )
            count += 1
        
        logger.info(f"Saved {count} records for {self.system.name}")
