#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
实时监控后端服务 - 为 Flutter 提供持续硬件数据流
每秒轮询一次 GPU/CPU/内存数据，供 StreamBuilder 订阅
"""

import threading
import time
from datetime import datetime
from flask import Flask, jsonify, request
from flask_cors import CORS
from hardware_scanner import get_hardware_info


app = Flask(__name__)
CORS(app)


class HardwareMonitor:
    """硬件监控器（后台线程）"""

    def __init__(self, interval=2.0):
        self.interval = interval
        self._current_data = None
        self._running = False
        self._thread = None

    @property
    def current_data(self):
        return self._current_data

    def start(self):
        """启动后台监控线程"""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """停止监控"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _monitor_loop(self):
        """监控循环"""
        while self._running:
            try:
                data = get_hardware_info()
                self._current_data = {
                    'success': True,
                    'is_mock': False,
                    'data': data,
                    'timestamp': datetime.now().isoformat()
                }
            except Exception as e:
                print(f"[Monitor] 采集失败：{e}")
                self._current_data = {
                    'success': False,
                    'error': str(e),
                    'timestamp': datetime.now().isoformat()
                }
            time.sleep(self.interval)


# 全局监控实例
_monitor = HardwareMonitor(interval=2.0)


@app.route('/api/hardware', methods=['GET'])
def get_hardware():
    """单次查询硬件信息"""
    try:
        data = get_hardware_info()
        return jsonify({
            'success': True,
            'is_mock': False,
            'data': data,
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/monitor/status', methods=['GET'])
def monitor_status():
    """获取监控器状态"""
    return jsonify({
        'running': _monitor._running,
        'interval_seconds': _monitor.interval,
        'last_update': datetime.fromisoformat(_monitor._current_data['timestamp']) if _monitor._current_data else None,
        'latest_data': _monitor._current_data
    })


@app.route('/api/monitor/start', methods=['POST'])
def start_monitor():
    """启动监控服务"""
    _monitor.start()
    return jsonify({'status': 'started', 'interval': _monitor.interval})


@app.route('/api/monitor/stop', methods=['POST'])
def stop_monitor():
    """停止监控服务"""
    _monitor.stop()
    return jsonify({'status': 'stopped'})


if __name__ == '__main__':
    print("=" * 60)
    print("🔥 Atropine Realtime Monitor Service")
    print("=" * 60)

    _monitor.start()
    print("\n监控已启动！每 {} 秒自动采集一次".format(_monitor.interval))

    app.run(host='0.0.0.0', port=5001, debug=False)
