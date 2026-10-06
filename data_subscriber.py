import paho.mqtt.client as mqtt
import json
import influxdb_client
from influxdb_client.client.write_api import SYNCHRONOUS

# ===== InfluxDB 配置 =====
INFLUX_URL = "http://localhost:8086"
INFLUX_TOKEN = "MY_API_TOKEN"
INFLUX_ORG = "factory"
INFLUX_BUCKET = "factory_monitor"

client_db = influxdb_client.InfluxDBClient(
    url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG
)
write_api = client_db.write_api(write_options=SYNCHRONOUS)

def on_connect(client, userdata, flags, rc):
    print(f"已连接到MQTT Broker，返回码: {rc}")
    client.subscribe("factory/line1/+/data", qos=1)
    print("已订阅主题: factory/line1/+/data")

def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode())
        device_id = data["device_id"]

        point_temp = (
            influxdb_client.Point("device_metrics")
            .tag("device_id", device_id)
            .tag("device_name", data["device_name"])
            .field("temperature", data["temperature"])
        )
        point_vib = (
            influxdb_client.Point("device_metrics")
            .tag("device_id", device_id)
            .tag("device_name", data["device_name"])
            .field("vibration", data["vibration"])
        )
        point_cur = (
            influxdb_client.Point("device_metrics")
            .tag("device_id", device_id)
            .tag("device_name", data["device_name"])
            .field("current", data["current"])
        )

        write_api.write(bucket=INFLUX_BUCKET, org=INFLUX_ORG,
                        record=[point_temp, point_vib, point_cur])
        print(f"[入库] {device_id}: 温度={data['temperature']} "
              f"振动={data['vibration']} 电流={data['current']}")

    except Exception as e:
        print(f"[错误] 处理消息失败: {e}")

mqtt_client = mqtt.Client(client_id="data_subscriber")
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
mqtt_client.connect("localhost", 1883, 60)

print("数据订阅器启动，等待设备数据...")
mqtt_client.loop_forever()
