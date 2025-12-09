from flask import Flask, jsonify, request
from flask_restx import Api, Resource, fields, reqparse
from flask_cors import CORS
import time
import uuid
from datetime import datetime
import logging
import threading

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Store app start time
app.start_time = time.time()

# Initialize API with Swagger
api = Api(
    app,
    title="SpeedTest API",
    version="1.0",
    description="Internet Speed Testing API",
    doc='/swagger/',
    default='SpeedTest',
    default_label='Speed Testing Endpoints'
)

# Namespaces
ns_speedtest = api.namespace('speedtest', description='Speed test operations')
ns_servers = api.namespace('servers', description='Server management')
ns_history = api.namespace('history', description='Test history')

# ============= Metrics Module =============
from flask import Response
from typing import Dict, Any

_metrics_store = {
    'requests_total': 0,
    'tests_performed': 0,
    'response_times': [],
    'error_count': 0,
    'start_time': time.time()
}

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

# ============= SpeedTest Manager =============
import speedtest
import statistics
from typing import List, Optional
from dataclasses import dataclass, asdict
from enum import Enum

class TestType(Enum):
    FULL = "full"
    DOWNLOAD_ONLY = "download"
    UPLOAD_ONLY = "upload"
    PING_ONLY = "ping"

@dataclass
class SpeedTestResult:
    test_id: str
    test_type: str
    download_speed: Optional[float] = None
    upload_speed: Optional[float] = None
    ping: Optional[float] = None
    jitter: Optional[float] = None
    server: Optional[Dict[str, Any]] = None
    client: Optional[Dict[str, Any]] = None
    timestamp: Optional[str] = None
    test_duration: Optional[float] = None
    share_url: Optional[str] = None
    
    def to_dict(self):
        return {k: v for k, v in asdict(self).items() if v is not None}

class SpeedTestManager:
    def __init__(self):
        self.st = speedtest.Speedtest()
        self._history = []
        self.max_history_size = 100
    
    def perform_test(self, test_type: TestType = TestType.FULL, 
                    server_id: Optional[int] = None,
                    threads: Optional[int] = None,
                    timeout: int = 30) -> SpeedTestResult:
        
        start_time = time.time()
        test_id = f"test_{int(start_time)}_{uuid.uuid4().hex[:8]}"
        
        try:
            # Configure
            self.st.timeout = timeout
            
            # Get servers
            if server_id:
                self.st.get_servers([server_id])
                self.st.get_best_server()
            else:
                self.st.get_servers()
                self.st.get_best_server()
            
            if threads:
                self.st.threads = threads
            
            # Initialize result
            result = SpeedTestResult(
                test_id=test_id,
                test_type=test_type.value,
                timestamp=datetime.now().isoformat()
            )
            
            # Perform tests based on type
            if test_type in [TestType.FULL, TestType.PING_ONLY]:
                pings = []
                for _ in range(3):
                    try:
                        ping_val = self.st.results.ping
                        pings.append(ping_val)
                        time.sleep(0.1)
                    except:
                        pass
                
                if pings:
                    result.ping = round(statistics.mean(pings), 2)
                    if len(pings) > 1:
                        result.jitter = round(statistics.stdev(pings), 2)
            
            if test_type in [TestType.FULL, TestType.DOWNLOAD_ONLY]:
                download_speed = self.st.download() / 1_000_000
                result.download_speed = round(download_speed, 2)
            
            if test_type in [TestType.FULL, TestType.UPLOAD_ONLY]:
                upload_speed = self.st.upload() / 1_000_000
                result.upload_speed = round(upload_speed, 2)
            
            # Get server/client info
            results_dict = self.st.results.dict()
            
            result.server = {
                'id': results_dict['server']['id'],
                'name': results_dict['server']['name'],
                'country': results_dict['server']['country'],
                'sponsor': results_dict['server']['sponsor'],
                'host': results_dict['server']['host'],
                'distance': round(results_dict['server']['d'], 2)
            }
            
            result.client = {
                'ip': results_dict['client']['ip'],
                'isp': results_dict['client']['isp'],
                'country': results_dict['client']['country']
            }
            
            result.test_duration = round(time.time() - start_time, 2)
            result.share_url = results_dict.get('share')
            
            # Add to history
            self._add_to_history(result)
            
            # Record metrics
            record_test_performed(test_type.value)
            
            return result
            
        except Exception as e:
            logger.error(f"Speed test failed: {e}")
            raise
    
    def _add_to_history(self, result: SpeedTestResult):
        self._history.append(result.to_dict())
        if len(self._history) > self.max_history_size:
            self._history.pop(0)
    
    def get_history(self, limit: int = 20) -> List[Dict]:
        return self._history[-limit:] if self._history else []
    
    def get_statistics(self) -> Dict[str, Any]:
        if not self._history:
            return {}
        
        downloads = [h.get('download_speed', 0) for h in self._history if h.get('download_speed')]
        uploads = [h.get('upload_speed', 0) for h in self._history if h.get('upload_speed')]
        pings = [h.get('ping', 0) for h in self._history if h.get('ping')]
        
        stats = {'total_tests': len(self._history)}
        
        if downloads:
            stats['average_download'] = round(statistics.mean(downloads), 2)
            stats['best_download'] = round(max(downloads), 2)
        
        if uploads:
            stats['average_upload'] = round(statistics.mean(uploads), 2)
            stats['best_upload'] = round(max(uploads), 2)
        
        if pings:
            stats['average_ping'] = round(statistics.mean(pings), 2)
            stats['best_ping'] = round(min(pings), 2)
        
        return stats
    
    def get_server_list(self, count: int = 10) -> List[Dict]:
        try:
            self.st.get_servers()
            servers = self.st.get_closest_servers()
            
            return [
                {
                    'id': s['id'],
                    'name': s['name'],
                    'country': s['country'],
                    'sponsor': s['sponsor'],
                    'host': s['host'],
                    'distance': s['d']
                }
                for s in servers[:count]
            ]
        except Exception as e:
            logger.error(f"Failed to get server list: {e}")
            return []

# Global instance
speedtest_manager = SpeedTestManager()

# ============= API Routes =============

# Request parsers
test_parser = reqparse.RequestParser()
test_parser.add_argument('server_id', type=int, help='Server ID')
test_parser.add_argument('threads', type=int, default=4)
test_parser.add_argument('timeout', type=int, default=30)
test_parser.add_argument('test_type', type=str, default='full', 
                        choices=['full', 'download', 'upload', 'ping'])

# Data models
server_model = api.model('Server', {
    'id': fields.Integer,
    'name': fields.String,
    'country': fields.String,
    'sponsor': fields.String,
    'host': fields.String,
    'distance': fields.Float
})

test_result_model = api.model('TestResult', {
    'test_id': fields.String,
    'test_type': fields.String,
    'download_speed': fields.Float,
    'upload_speed': fields.Float,
    'ping': fields.Float,
    'jitter': fields.Float,
    'server': fields.Nested(server_model),
    'client': fields.Raw,
    'timestamp': fields.String,
    'test_duration': fields.Float,
    'share_url': fields.String
})

@ns_speedtest.route('/')
class SpeedTestResource(Resource):
    @ns_speedtest.expect(test_parser)
    @ns_speedtest.marshal_with(test_result_model)
    def get(self):
        """Perform a speed test"""
        args = test_parser.parse_args()
        
        test_type_map = {
            'full': TestType.FULL,
            'download': TestType.DOWNLOAD_ONLY,
            'upload': TestType.UPLOAD_ONLY,
            'ping': TestType.PING_ONLY
        }
        
        try:
            result = speedtest_manager.perform_test(
                test_type=test_type_map.get(args['test_type'], TestType.FULL),
                server_id=args['server_id'],
                threads=args['threads'],
                timeout=args['timeout']
            )
            return result.to_dict(), 200
        except Exception as e:
            ns_speedtest.abort(500, str(e))

@ns_speedtest.route('/quick')
class QuickTestResource(Resource):
    @ns_speedtest.marshal_with(test_result_model)
    def get(self):
        """Perform a quick ping-only test"""
        try:
            result = speedtest_manager.perform_test(
                test_type=TestType.PING_ONLY,
                timeout=10
            )
            return result.to_dict(), 200
        except Exception as e:
            ns_speedtest.abort(500, str(e))

@ns_servers.route('/list')
class ServerListResource(Resource):
    def get(self):
        """Get list of available servers"""
        try:
            count = request.args.get('count', default=10, type=int)
            servers = speedtest_manager.get_server_list(count)
            return {'servers': servers}, 200
        except Exception as e:
            ns_servers.abort(500, str(e))

@ns_history.route('/')
class HistoryResource(Resource):
    def get(self):
        """Get test history"""
        try:
            limit = request.args.get('limit', default=20, type=int)
            history = speedtest_manager.get_history(limit)
            return {'tests': history}, 200
        except Exception as e:
            ns_history.abort(500, str(e))

@ns_history.route('/statistics')
class StatisticsResource(Resource):
    def get(self):
        """Get test statistics"""
        try:
            stats = speedtest_manager.get_statistics()
            return stats, 200
        except Exception as e:
            ns_history.abort(500, str(e))

# Health check endpoint
@app.route('/health')
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'service': 'SpeedTest API',
        'version': '1.0',
        'uptime': round(time.time() - app.start_time, 2)
    })

# Root endpoint
@app.route('/')
def index():
    """Root endpoint"""
    return jsonify({
        'message': 'Welcome to SpeedTest API',
        'endpoints': {
            'documentation': '/swagger/',
            'health': '/health',
            'metrics': '/metrics',
            'speedtest': '/speedtest/',
            'servers': '/servers/list',
            'history': '/history/',
            'statistics': '/history/statistics'
        }
    })

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f'Internal server error: {error}')
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    print("🚀 SpeedTest API Starting...")
    print(f"📚 Swagger UI: http://localhost:5000/swagger/")
    print(f"🏥 Health Check: http://localhost:5000/health")
    print(f"📊 Metrics: http://localhost:5000/metrics")
    
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True,
        threaded=True
    )