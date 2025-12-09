from celery import Celery
from speedtest_utils import speedtest_manager, TestType
import time

# Initialize Celery
celery_app = Celery(
    'speedtest_tasks',
    broker='redis://localhost:6379/0',
    backend='redis://localhost:6379/0'
)

@celery_app.task
def perform_background_test(test_type='full', server_id=None):
    """Perform speed test in background"""
    try:
        test_type_enum = TestType.FULL
        if test_type == 'download':
            test_type_enum = TestType.DOWNLOAD_ONLY
        elif test_type == 'upload':
            test_type_enum = TestType.UPLOAD_ONLY
        elif test_type == 'ping':
            test_type_enum = TestType.PING_ONLY
        
        result = speedtest_manager.perform_test(
            test_type=test_type_enum,
            server_id=server_id
        )
        
        return {
            'status': 'success',
            'test_id': result.test_id,
            'result': result.to_dict()
        }
    except Exception as e:
        return {'status': 'error', 'error': str(e)}

@celery_app.task
def scheduled_test_job(test_id, test_type):
    """Job for scheduled tests"""
    print(f"Running scheduled test {test_id}")
    # Implement scheduled test logic here
    return {'test_id': test_id, 'status': 'completed'}