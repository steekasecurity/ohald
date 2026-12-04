import pytest
from unittest.mock import patch, MagicMock, mock_open
import pandas as pd
from apps.systems.services.extraction_service import ExtractionService

@patch('apps.systems.services.extraction_service.Part')
@patch('apps.systems.services.extraction_service.GenerativeModel')
@patch('apps.systems.services.extraction_service.vertexai')
def test_extract_identity_data_from_image(mock_vertexai, mock_model_cls, mock_part):
    mock_model = MagicMock()
    mock_model_cls.return_value = mock_model
    mock_model.generate_content.return_value.text = '[{"username": "testuser"}]'

    service = ExtractionService()
    with patch('builtins.open', mock_open(read_data=b'dummy_image_data')):
        result = service.extract_identity_data('dummy/path/image.jpg', 'image/jpeg')

    assert result == '[{"username": "testuser"}]'

def test_extract_identity_data_from_csv(tmp_path):
    csv_data = "username,email\ntestuser,test@example.com"
    file_path = tmp_path / 'test.csv'
    file_path.write_text(csv_data)

    service = ExtractionService()
    result = service.extract_identity_data(str(file_path), 'text/csv')

    expected_result = pd.DataFrame([{'username': 'testuser', 'email': 'test@example.com'}]).to_json(orient='records')
    assert result == expected_result
