import paho.mqtt.client as mqtt
import json
import time
import random

BROKER = "localhost"
PORT = 1883

DEVICES = [
    {"id": "motor_01",  "name": "电机", "base_temp": 65.0, "base_vib": 2.5, "base_cur": 12.0},
    {"id": "pump_01",   "name": "泵",   "base_temp": 45.0, "base_vib": 1.8, "base_cur": 8.0},
    {"id": "fan_01",    "name": "风机", "base_temp": 55.0, "base_vib": 3.2, "base_cur": 5.5},
]

def on_connect(client, userdata, flags, rc):
    print(f"设备模拟器已连接到MQTT Broker，返回码: {rc}")

def on_disconnect(client, userdata, rc):
    print(f"设备模拟器与MQTT Broker断开连接，返回码: {rc}，正在尝试重连...")
    while rc != 0:
        time.sleep(2)
        try:
            rc = client.reconnect()
        except Exception as e:
            print(f"重连失败: {e}")

client = mqtt.Client(client_id="device_simulator")
client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.connect(BROKER, PORT, 60)
client.loop_start()  # 开启后台线程自动保活和重连

def generate_data(device):
    return {
        "device_id": device["id"],
        "device_name": device["name"],
        "temperature": round(device["base_temp"] + random.uniform(-5, 10), 2),
        "vibration": round(device["base_vib"] + random.uniform(-0.5, 1.5), 2),
        "current": round(device["base_cur"] + random.uniform(-1, 2), 2),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S+08:00")
    }

print("设备模拟器启动，每5秒发布一次数据...")
while True:
    if client.is_connected():
        for device in DEVICES:
            topic = f"factory/line1/{device['id']}/data"
            payload = json.dumps(generate_data(device))
            client.publish(topic, payload, qos=1)
            print(f"[发布] {topic} -> {payload}")
    else:
        print("[警告] MQTT连接已断开，等待重连...")
    time.sleep(5)
