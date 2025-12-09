import speedtest
import time
import threading
import asyncio
import concurrent.futures
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
import json
import logging
import statistics
from enum import Enum
import socket

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class TestType(Enum):
    FULL = "full"
    QUICK = "quick"
    DOWNLOAD_ONLY = "download"
    UPLOAD_ONLY = "upload"
    PING_ONLY = "ping"

@dataclass
class SpeedTestResult:
    """Data class for speed test results"""
    test_id: str
    test_type: str
    download_speed: Optional[float] = None  # Mbps
    upload_speed: Optional[float] = None    # Mbps
    ping: Optional[float] = None           # ms
    jitter: Optional[float] = None         # ms
    packet_loss: Optional[float] = None    # percentage
    server: Optional[Dict[str, Any]] = None
    client: Optional[Dict[str, Any]] = None
    timestamp: Optional[str] = None
    bytes_sent: Optional[int] = None
    bytes_received: Optional[int] = None
    share_url: Optional[str] = None
    test_duration: Optional[float] = None
    isp_rating: Optional[str] = None
    connection_type: Optional[str] = None
    
    def to_dict(self):
        return {k: v for k, v in asdict(self).items() if v is not None}
    
    def calculate_isp_rating(self) -> str:
        """Calculate ISP rating based on speeds"""
        if self.download_speed and self.upload_speed:
            total_speed = self.download_speed + self.upload_speed
            if total_speed >= 100:
                return "Excellent"
            elif total_speed >= 50:
                return "Good"
            elif total_speed >= 25:
                return "Fair"
            elif total_speed >= 10:
                return "Poor"
        return "Unknown"

class AdvancedSpeedTestManager:
    """Advanced speed test manager with more features"""
    
    def __init__(self):
        self.st = speedtest.Speedtest()
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=5)
        self._cache = {}
        self._history = []
        self.max_history_size = 100
        
    def _get_connection_type(self) -> str:
        """Detect connection type"""
        try:
            # Simple detection based on IP and hostname
            hostname = socket.gethostname()
            ip = socket.gethostbyname(hostname)
            
            # Check if it's localhost or private IP
            if ip.startswith('127.') or ip.startswith('192.168.') or ip.startswith('10.'):
                return "LAN"
            
            # Could add more sophisticated detection here
            return "Internet"
        except:
            return "Unknown"
    
    def _calculate_packet_loss(self, pings: List[float]) -> float:
        """Simulate packet loss calculation (real implementation would require ICMP)"""
        # This is a simplified version
        if len(pings) < 5:
            return 0.0
        
        # Simulate some packet loss based on ping variance
        avg_ping = statistics.mean(pings)
        std_dev = statistics.stdev(pings) if len(pings) > 1 else 0
        
        # Higher standard deviation might indicate packet loss
        if std_dev > avg_ping * 0.5:
            return min(5.0, (std_dev / avg_ping) * 10)
        return 0.0
    
    def perform_test(
        self,
        test_type: TestType = TestType.FULL,
        server_id: Optional[int] = None,
        threads: Optional[int] = None,
        duration: int = 10,  # Duration for single tests
        timeout: int = 30
    ) -> SpeedTestResult:
        """Perform different types of speed tests"""
        start_time = time.time()
        test_id = f"test_{int(start_time)}_{hash(str(server_id))}"
        
        try:
            # Configure speedtest
            self.st.timeout = timeout
            
            # Get server
            if server_id:
                self.st.get_servers([server_id])
                self.st.get_best_server()
            else:
                self.st.get_best_server()
            
            # Configure threads
            if threads:
                self.st.threads = threads
            
            result = SpeedTestResult(
                test_id=test_id,
                test_type=test_type.value,
                timestamp=datetime.now().isoformat(),
                connection_type=self._get_connection_type()
            )
            
            # Perform tests based on type
            if test_type in [TestType.FULL, TestType.DOWNLOAD_ONLY, TestType.PING_ONLY]:
                # Get ping first
                logger.info("Measuring ping...")
                pings = []
                for _ in range(5):  # Multiple ping measurements
                    try:
                        ping_val = self.st.results.ping
                        pings.append(ping_val)
                        time.sleep(0.1)
                    except:
                        pass
                
                if pings:
                    result.ping = round(statistics.mean(pings), 2)
                    result.jitter = round(statistics.stdev(pings), 2) if len(pings) > 1 else 0
                    result.packet_loss = round(self._calculate_packet_loss(pings), 2)
            
            if test_type in [TestType.FULL, TestType.DOWNLOAD_ONLY]:
                logger.info("Starting download test...")
                download_result = self.st.download() / 1_000_000  # Mbps
                result.download_speed = round(download_result, 2)
            
            if test_type in [TestType.FULL, TestType.UPLOAD_ONLY]:
                logger.info("Starting upload test...")
                upload_result = self.st.upload() / 1_000_000  # Mbps
                result.upload_speed = round(upload_result, 2)
            
            # Get additional info
            results_dict = self.st.results.dict()
            result.server = {
                'id': results_dict['server']['id'],
                'name': results_dict['server']['name'],
                'country': results_dict['server']['country'],
                'sponsor': results_dict['server']['sponsor'],
                'host': results_dict['server']['host'],
                'distance': round(results_dict['server']['d'], 2),
                'latency': results_dict['server']['latency']
            }
            
            result.client = {
                'ip': results_dict['client']['ip'],
                'isp': results_dict['client']['isp'],
                'country': results_dict['client']['country'],
                'lat': results_dict['client']['lat'],
                'lon': results_dict['client']['lon']
            }
            
            result.bytes_sent = results_dict.get('bytes_sent', 0)
            result.bytes_received = results_dict.get('bytes_received', 0)
            result.share_url = results_dict.get('share')
            
            result.test_duration = round(time.time() - start_time, 2)
            result.isp_rating = result.calculate_isp_rating()
            
            # Add to history
            self._add_to_history(result)
            
            return result
            
        except Exception as e:
            logger.error(f"Test failed: {e}")
            raise
    
    def _add_to_history(self, result: SpeedTestResult):
        """Add result to history with size limit"""
        self._history.append(result.to_dict())
        if len(self._history) > self.max_history_size:
            self._history.pop(0)
    
    def get_history(self, limit: int = 20) -> List[Dict]:
        """Get test history"""
        return self._history[-limit:] if self._history else []
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics from history"""
        if not self._history:
            return {}
        
        downloads = [h.get('download_speed', 0) for h in self._history if h.get('download_speed')]
        uploads = [h.get('upload_speed', 0) for h in self._history if h.get('upload_speed')]
        pings = [h.get('ping', 0) for h in self._history if h.get('ping')]
        
        stats = {
            'total_tests': len(self._history),
            'average_download': round(statistics.mean(downloads), 2) if downloads else 0,
            'average_upload': round(statistics.mean(uploads), 2) if uploads else 0,
            'average_ping': round(statistics.mean(pings), 2) if pings else 0,
            'best_download': round(max(downloads), 2) if downloads else 0,
            'best_upload': round(max(uploads), 2) if uploads else 0,
            'best_ping': round(min(pings), 2) if pings else 0,
        }
        
        return stats
    
    def benchmark_multiple_servers(self, server_ids: List[int]) -> List[Dict]:
        """Benchmark against multiple servers"""
        results = []
        
        for server_id in server_ids[:5]:  # Limit to 5 servers
            try:
                result = self.perform_test(
                    test_type=TestType.PING_ONLY,
                    server_id=server_id,
                    timeout=10
                )
                
                results.append({
                    'server_id': server_id,
                    'ping': result.ping,
                    'jitter': result.jitter,
                    'server_name': result.server['name'] if result.server else 'Unknown'
                })
                
            except Exception as e:
                logger.error(f"Failed to benchmark server {server_id}: {e}")
        
        # Sort by ping
        results.sort(key=lambda x: x['ping'] if x['ping'] else float('inf'))
        return results

# Global instance
speedtest_manager = AdvancedSpeedTestManager()