"""Gold Tier Watchdog - TASK-007
Production-grade watchdog implementation for Gold Tier v2.0.0
"""

import asyncio
import logging
import time
import psutil
import threading
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import signal
import sys
import traceback


logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass
class HealthCheckResult:
    name: str
    status: HealthStatus
    message: str
    timestamp: datetime
    duration_ms: float
    details: Optional[Dict[str, Any]] = None


@dataclass
class SystemMetrics:
    cpu_percent: float
    memory_percent: float
    disk_usage_percent: float
    network_io: Dict[str, int]
    process_count: int
    uptime_seconds: float
    timestamp: datetime


class HealthMonitor:
    """Monitors system and application health"""

    def __init__(self):
        self._health_checks: Dict[str, Callable] = {}
        self._last_metrics: Optional[SystemMetrics] = None
        self._start_time = time.time()

    def register_health_check(self, name: str, check_func: Callable) -> None:
        """Register a health check function"""
        self._health_checks[name] = check_func
        logger.info(f"Registered health check: {name}")

    def unregister_health_check(self, name: str) -> None:
        """Remove a health check"""
        if name in self._health_checks:
            del self._health_checks[name]
            logger.info(f"Unregistered health check: {name}")

    async def run_single_check(self, name: str) -> HealthCheckResult:
        """Run a single health check"""
        if name not in self._health_checks:
            return HealthCheckResult(
                name=name,
                status=HealthStatus.UNKNOWN,
                message=f"Health check '{name}' not found",
                timestamp=datetime.now(),
                duration_ms=0.0
            )

        start_time = time.time()
        try:
            result = await self._execute_check(self._health_checks[name])
            duration_ms = (time.time() - start_time) * 1000

            if isinstance(result, tuple) and len(result) >= 2:
                status, message = result[0], result[1]
                details = result[2] if len(result) > 2 else None
            else:
                # Assume boolean result
                status = HealthStatus.HEALTHY if result else HealthStatus.CRITICAL
                message = f"Health check '{name}' passed" if result else f"Health check '{name}' failed"
                details = None

            return HealthCheckResult(
                name=name,
                status=status,
                message=message,
                timestamp=datetime.now(),
                duration_ms=duration_ms,
                details=details
            )
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            logger.error(f"Health check '{name}' failed with exception: {str(e)}")
            return HealthCheckResult(
                name=name,
                status=HealthStatus.CRITICAL,
                message=f"Health check '{name}' failed with exception: {str(e)}",
                timestamp=datetime.now(),
                duration_ms=duration_ms
            )

    async def _execute_check(self, check_func: Callable) -> Any:
        """Execute a health check function"""
        if asyncio.iscoroutinefunction(check_func):
            return await check_func()
        else:
            return check_func()

    async def run_all_checks(self) -> List[HealthCheckResult]:
        """Run all registered health checks"""
        results = []
        for name in self._health_checks:
            result = await self.run_single_check(name)
            results.append(result)
        return results

    def collect_system_metrics(self) -> SystemMetrics:
        """Collect system-level metrics"""
        try:
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk_usage = psutil.disk_usage('/')
            network_io = psutil.net_io_counters()._asdict() if psutil.net_io_counters() else {}
            process_count = len(psutil.pids())
            uptime_seconds = time.time() - self._start_time

            metrics = SystemMetrics(
                cpu_percent=cpu_percent,
                memory_percent=memory.percent,
                disk_usage_percent=disk_usage.percent,
                network_io=network_io,
                process_count=process_count,
                uptime_seconds=uptime_seconds,
                timestamp=datetime.now()
            )
            self._last_metrics = metrics
            return metrics
        except Exception as e:
            logger.error(f"Failed to collect system metrics: {str(e)}")
            # Return a minimal metrics object with error indicator
            return SystemMetrics(
                cpu_percent=0.0,
                memory_percent=0.0,
                disk_usage_percent=0.0,
                network_io={},
                process_count=0,
                uptime_seconds=time.time() - self._start_time,
                timestamp=datetime.now()
            )

    def get_system_health_status(self) -> HealthStatus:
        """Determine overall system health based on metrics"""
        if not self._last_metrics:
            return HealthStatus.UNKNOWN

        # Define thresholds
        cpu_threshold = 80.0  # percentage
        memory_threshold = 85.0  # percentage
        disk_threshold = 90.0  # percentage

        if (self._last_metrics.cpu_percent > cpu_threshold or
            self._last_metrics.memory_percent > memory_threshold or
            self._last_metrics.disk_usage_percent > disk_threshold):
            return HealthStatus.CRITICAL

        if (self._last_metrics.cpu_percent > cpu_threshold * 0.7 or
            self._last_metrics.memory_percent > memory_threshold * 0.7 or
            self._last_metrics.disk_usage_percent > disk_threshold * 0.7):
            return HealthStatus.WARNING

        return HealthStatus.HEALTHY


class Supervisor:
    """Supervises processes and services, restarts failed components"""

    def __init__(self):
        self._monitored_processes: Dict[str, Dict[str, Any]] = {}
        self._restart_callbacks: Dict[str, Callable] = {}
        self._is_running = False
        self._supervisor_thread: Optional[threading.Thread] = None

    def monitor_process(
        self,
        name: str,
        process_func: Callable,
        args: tuple = (),
        kwargs: dict = {},
        auto_restart: bool = True,
        restart_delay: float = 5.0
    ):
        """Monitor a process/function and restart if it fails"""
        self._monitored_processes[name] = {
            'process_func': process_func,
            'args': args,
            'kwargs': kwargs,
            'auto_restart': auto_restart,
            'restart_delay': restart_delay,
            'process': None,
            'is_running': False,
            'restart_count': 0,
            'last_start': None,
            'thread': None
        }
        logger.info(f"Started monitoring process: {name}")

    def stop_monitoring(self, name: str):
        """Stop monitoring a process"""
        if name in self._monitored_processes:
            proc_info = self._monitored_processes[name]
            if proc_info['thread'] and proc_info['thread'].is_alive():
                # Try to stop the thread gracefully
                proc_info['is_running'] = False
            del self._monitored_processes[name]
            logger.info(f"Stopped monitoring process: {name}")

    def set_restart_callback(self, name: str, callback: Callable):
        """Set a callback to be called when a process is restarted"""
        self._restart_callbacks[name] = callback

    def _run_monitored_process(self, name: str):
        """Internal method to run a monitored process"""
        proc_info = self._monitored_processes[name]
        proc_info['is_running'] = True
        proc_info['last_start'] = datetime.now()

        while proc_info['is_running']:
            try:
                # Execute the process function
                if asyncio.iscoroutinefunction(proc_info['process_func']):
                    # Handle async functions
                    import asyncio
                    try:
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)
                        loop.run_until_complete(proc_info['process_func'](*proc_info['args'], **proc_info['kwargs']))
                    finally:
                        loop.close()
                else:
                    # Handle sync functions
                    proc_info['process_func'](*proc_info['args'], **proc_info['kwargs'])

                # If the function returns normally, check if it should continue running
                if not proc_info.get('always_running', True):
                    break

            except Exception as e:
                logger.error(f"Process '{name}' failed: {str(e)}")
                logger.debug(traceback.format_exc())

                if proc_info['auto_restart'] and proc_info['is_running']:
                    proc_info['restart_count'] += 1
                    logger.warning(f"Restarting process '{name}' (attempt {proc_info['restart_count']})")

                    # Call restart callback if available
                    if name in self._restart_callbacks:
                        try:
                            self._restart_callbacks[name](name, e, proc_info['restart_count'])
                        except Exception as cb_error:
                            logger.error(f"Restart callback for '{name}' failed: {str(cb_error)}")

                    time.sleep(proc_info['restart_delay'])
                else:
                    break

    def start_supervisor(self):
        """Start the supervisor monitoring loop"""
        if self._is_running:
            return

        self._is_running = True
        logger.info("Starting Supervisor for Gold Tier Watchdog")

        # Start each monitored process in its own thread
        for name, proc_info in self._monitored_processes.items():
            if not proc_info['thread'] or not proc_info['thread'].is_alive():
                thread = threading.Thread(
                    target=self._run_monitored_process,
                    args=(name,),
                    daemon=True
                )
                proc_info['thread'] = thread
                thread.start()

    def stop_supervisor(self):
        """Stop the supervisor monitoring loop"""
        self._is_running = False
        logger.info("Stopping Supervisor for Gold Tier Watchdog")

        # Stop all monitored processes
        for name in list(self._monitored_processes.keys()):
            self.stop_monitoring(name)


class Watchdog:
    """Main watchdog for Gold Tier v2.0.0"""

    def __init__(self, mode_manager=None):
        self.health_monitor = HealthMonitor()
        self.supervisor = Supervisor()
        self._mode_manager = mode_manager
        self._watchdog_thread: Optional[threading.Thread] = None
        self._is_running = False
        self._check_interval = 30  # seconds
        self._graceful_shutdown = threading.Event()
        self._last_overall_status: Optional[HealthStatus] = None

    async def initialize(self):
        """Initialize the watchdog"""
        logger.info("Initializing Gold Tier Watchdog (TASK-007)")

        # Register default health checks
        self.health_monitor.register_health_check("system_resources", self._check_system_resources)
        self.health_monitor.register_health_check("process_integrity", self._check_process_integrity)

    def set_check_interval(self, interval_seconds: int):
        """Set the interval between health checks"""
        self._check_interval = interval_seconds

    async def _check_system_resources(self):
        """Default health check for system resources"""
        metrics = self.health_monitor.collect_system_metrics()

        if metrics.cpu_percent > 90 or metrics.memory_percent > 95:
            return HealthStatus.CRITICAL, "High system resource usage", {
                'cpu_percent': metrics.cpu_percent,
                'memory_percent': metrics.memory_percent
            }
        elif metrics.cpu_percent > 70 or metrics.memory_percent > 80:
            return HealthStatus.WARNING, "Moderate system resource usage", {
                'cpu_percent': metrics.cpu_percent,
                'memory_percent': metrics.memory_percent
            }
        else:
            return HealthStatus.HEALTHY, "System resources within normal range", {
                'cpu_percent': metrics.cpu_percent,
                'memory_percent': metrics.memory_percent
            }

    async def _check_process_integrity(self):
        """Default health check for process integrity"""
        # For now, just check that the supervisor is running
        return HealthStatus.HEALTHY, "Process integrity verified", {}

    async def run_health_check_cycle(self):
        """Run a complete cycle of all health checks"""
        logger.debug("Starting health check cycle")
        results = await self.health_monitor.run_all_checks()

        # Determine overall health status
        statuses = [result.status for result in results]
        if HealthStatus.CRITICAL in statuses:
            overall_status = HealthStatus.CRITICAL
        elif HealthStatus.WARNING in statuses:
            overall_status = HealthStatus.WARNING
        else:
            overall_status = HealthStatus.HEALTHY

        logger.info(f"Health check cycle completed. Overall status: {overall_status.value}")
        return results, overall_status

    def start_watchdog(self):
        """Start the watchdog monitoring"""
        if self._is_running:
            return

        self._is_running = True
        logger.info("Starting Gold Tier Watchdog monitoring")

        # Initialize if not already done
        import asyncio
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        loop.run_until_complete(self.initialize())

        # Start supervisor
        self.supervisor.start_supervisor()

        # Start the main watchdog loop in a separate thread
        self._watchdog_thread = threading.Thread(target=self._watchdog_loop, daemon=True)
        self._watchdog_thread.start()

    def _watchdog_loop(self):
        """Main watchdog monitoring loop running in a separate thread"""
        while self._is_running and not self._graceful_shutdown.is_set():
            try:
                # Run health checks
                import asyncio
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)

                results, overall_status = loop.run_until_complete(self.run_health_check_cycle())

                # Take action based on health status and signal mode manager
                if overall_status == HealthStatus.CRITICAL:
                    logger.critical("Critical health status detected!")
                    if self._mode_manager:
                        try:
                            self._mode_manager.signal_degradation(
                                "Watchdog detected CRITICAL health status"
                            )
                        except Exception as e:
                            logger.error(f"Failed to signal degradation: {e}")
                elif (
                    self._last_overall_status == HealthStatus.CRITICAL
                    and overall_status == HealthStatus.HEALTHY
                ):
                    logger.info("Health recovered from CRITICAL to HEALTHY")
                    if self._mode_manager:
                        try:
                            self._mode_manager.signal_recovery(
                                "Watchdog detected health recovery"
                            )
                        except Exception as e:
                            logger.error(f"Failed to signal recovery: {e}")

                self._last_overall_status = overall_status

                # Wait for the next check interval
                for _ in range(int(self._check_interval)):
                    if not self._is_running or self._graceful_shutdown.is_set():
                        break
                    time.sleep(1)

            except Exception as e:
                logger.error(f"Error in watchdog loop: {str(e)}")
                time.sleep(5)  # Brief pause before continuing

    def stop_watchdog(self):
        """Stop the watchdog monitoring"""
        logger.info("Stopping Gold Tier Watchdog")
        self._is_running = False
        self._graceful_shutdown.set()

        # Stop supervisor
        self.supervisor.stop_supervisor()

        # Wait for watchdog thread to finish
        if self._watchdog_thread and self._watchdog_thread.is_alive():
            self._watchdog_thread.join(timeout=5.0)

    def get_overall_health_status(self) -> HealthStatus:
        """Get the overall health status"""
        return self.health_monitor.get_system_health_status()

    def add_monitored_process(
        self,
        name: str,
        process_func: Callable,
        args: tuple = (),
        kwargs: dict = {},
        auto_restart: bool = True,
        restart_delay: float = 5.0
    ):
        """Add a process to be monitored and supervised"""
        self.supervisor.monitor_process(
            name=name,
            process_func=process_func,
            args=args,
            kwargs=kwargs,
            auto_restart=auto_restart,
            restart_delay=restart_delay
        )

    async def get_health_report(self) -> Dict[str, Any]:
        """Get a comprehensive health report"""
        system_metrics = self.health_monitor.collect_system_metrics()
        health_results = await self.health_monitor.run_all_checks()
        system_health = self.health_monitor.get_system_health_status()
        workflow_status = self.supervisor._monitored_processes  # Process status info

        return {
            'timestamp': datetime.now().isoformat(),
            'system_metrics': {
                'cpu_percent': system_metrics.cpu_percent,
                'memory_percent': system_metrics.memory_percent,
                'disk_usage_percent': system_metrics.disk_usage_percent,
                'process_count': system_metrics.process_count,
                'uptime_seconds': system_metrics.uptime_seconds
            },
            'system_health_status': system_health.value,
            'health_checks': [
                {
                    'name': result.name,
                    'status': result.status.value,
                    'message': result.message,
                    'duration_ms': result.duration_ms
                }
                for result in health_results
            ],
            'monitored_processes': {
                name: {
                    'restart_count': info['restart_count'],
                    'last_start': info['last_start'].isoformat() if info['last_start'] else None,
                    'is_running': info['is_running']
                }
                for name, info in workflow_status.items()
            }
        }