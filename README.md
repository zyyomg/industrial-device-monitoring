# 工业设备状态监控看板 (Industrial Device Monitoring Dashboard)

##  项目简介
基于 MQTT + InfluxDB + Grafana 的工业设备实时监控系统。模拟产线 3 台核心设备（电机、泵、风机），通过 MQTT 协议上报温度、振动、电流数据，使用 InfluxDB 存储时序数据，用 Grafana 搭建实时监控看板，并设置阈值告警。

##  技术栈
- **开发语言**: Python 3.10+
- **消息协议**: MQTT (Mosquitto Broker)
- **数据库**: InfluxDB 2.x (时序数据库)
- **可视化**: Grafana
- **操作系统**: Ubuntu 22.04 LTS

##  系统架构
`设备模拟(Python)` → `MQTT Broker(Mosquitto)` → `订阅入库(Python)` → `InfluxDB` → `Grafana看板`

##  快速开始
1. 安装并配置 Mosquitto / InfluxDB / Grafana
2. 配置 InfluxDB Token 并替换 `data_subscriber.py` 中的 `INFLUX_TOKEN`
3. 启动数据订阅器：`python data_subscriber.py`
4. 启动设备模拟器：`python device_simulator.py`
5. 访问 Grafana `http://localhost:3000` 查看看板

##  告警配置
- 规则：温度超过 80°C 持续 1 分钟触发告警。
- 验证：支持告警状态 `Firing` -> `Normal` 的完整闭环恢复。

## 核心难点与解决思路
1. **解决工业时序数据采集中的时区错乱问题**：排查并修复了本地时间与数据库 UTC 时间不匹配导致的“数据在时间窗口内丢失”问题。
2. **解决 MQTT 长连接保活难题**：针对模拟器运行中出现的 TCP 静默断连，引入心跳保活与断线重连机制（`loop_start()` 及 `on_disconnect` 回调），保障数据采集的稳定性。

##  项目截图



###1.终端数据流

![终端数据流](Screenshot_terminal.png)


### 2.Grafana 监控看板
![Grafana 看板1](Screenshot_dashboard1.png)
![Grafana 看板2](Screenshot_dashboard2.png)


### 3.Grafana 告警与对比分析
![Grafana 告警与对比分析](Screenshot_alerts1.png)
![Grafana 告警与对比分析](Screenshot_alerts2.png)
![Grafana 告警与对比分析](Screenshot_alerts_recover.png)
