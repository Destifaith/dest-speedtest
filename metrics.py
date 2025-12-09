"""
Metrics and monitoring module for SpeedTest API
"""
from flask import request, Response
import time
import json
from datetime import datetime
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

# Simple metrics storage (use Redis or database in production)
_metrics_store = {
    'requests_total': 0,
    'tests_performed': 0,
    'response_times': [],
    'error_count': 0,
    'start_time': time.time()
}

def init_metrics(app):
    """Initialize metrics middleware"""
    
    @app.before_request
    def before_request():
        """Record request start time"""
        request.start_time = time.time()
        _metrics_store['requests_total'] += 1
    
    @app.after_request
    def after_request(response):
        """Record response metrics"""
        if hasattr(request, 'start_time'):
            response_time = time.time() - request.start_time
            _metrics_store['response_times'].append(response_time)
            
            # Keep only last 1000 response times
            if len(_metrics_store['response_times']) > 1000:
                _metrics_store['response_times'].pop(0)
        
        return response
    
    @app.errorhandler(Exception)
    def handle_error(error):
        """Record errors"""
        _metrics_store['error_count'] += 1
        logger.error(f"Error occurred: {error}")
        # Re-raise for Flask's default error handling
        raise
    
    # Register metrics endpoint
    @app.route('/metrics')
    def metrics_endpoint():
        """Prometheus-style metrics endpoint"""
        try:
            import psutil
            system_info = {
                'cpu_percent': psutil.cpu_percent(),
                'memory_percent': psutil.virtual_memory().percent,
                'disk_percent': psutil.disk_usage('/').percent
            }
        except ImportError:
            system_info = {'error': 'psutil not installed'}
        
        # Calculate average response time
        avg_response_time = 0
        if _metrics_store['response_times']:
            avg_response_time = sum(_metrics_store['response_times']) / len(_metrics_store['response_times'])
        
        metrics = {
            'speedtest_api_info': {
                'version': '1.0',
                'description': 'SpeedTest API Metrics'
            },
            'speedtest_requests_total': _metrics_store['requests_total'],
            'speedtest_tests_total': _metrics_store['tests_performed'],
            'speedtest_response_time_seconds_avg': avg_response_time,
            'speedtest_errors_total': _metrics_store['error_count'],
            'speedtest_uptime_seconds': time.time() - _metrics_store['start_time'],
            'system': system_info,
            'timestamp': datetime.now().isoformat()
        }
        
        # Prometheus format
        prometheus_metrics = []
        prometheus_metrics.append('# HELP speedtest_requests_total Total number of HTTP requests')
        prometheus_metrics.append('# TYPE speedtest_requests_total counter')
        prometheus_metrics.append(f'speedtest_requests_total {_metrics_store["requests_total"]}')
        
        prometheus_metrics.append('# HELP speedtest_tests_total Total number of speed tests performed')
        prometheus_metrics.append('# TYPE speedtest_tests_total counter')
        prometheus_metrics.append(f'speedtest_tests_total {_metrics_store["tests_performed"]}')
        
        prometheus_metrics.append('# HELP speedtest_response_time_seconds_avg Average response time')
        prometheus_metrics.append('# TYPE speedtest_response_time_seconds_avg gauge')
        prometheus_metrics.append(f'speedtest_response_time_seconds_avg {avg_response_time}')
        
        prometheus_metrics.append('# HELP speedtest_uptime_seconds API uptime in seconds')
        prometheus_metrics.append('# TYPE speedtest_uptime_seconds gauge')
        prometheus_metrics.append(f'speedtest_uptime_seconds {time.time() - _metrics_store["start_time"]}')
        
        return Response('\n'.join(prometheus_metrics), mimetype='text/plain')

def record_test_performed(test_type: str = 'full'):
    """Record that a speed test was performed"""
    _metrics_store['tests_performed'] += 1
    logger.info(f"Test performed: {test_type}")

def get_system_metrics() -> Dict[str, Any]:
    """Get system metrics without external dependencies"""
    import platform
    import os
    
    return {
        'python_version': platform.python_version(),
        'platform': platform.platform(),
        'processor': platform.processor(),
        'timestamp': datetime.now().isoformat(),
        'pid': os.getpid(),
        'requests_total': _metrics_store['requests_total'],
        'tests_performed': _metrics_store['tests_performed'],
        'uptime_seconds': time.time() - _metrics_store['start_time']
    }