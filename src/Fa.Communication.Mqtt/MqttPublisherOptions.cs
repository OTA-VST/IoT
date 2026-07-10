using System;

namespace Fa.Communication.Mqtt
{
    /// <summary>
    /// <see cref="MqttTagPublisher"/> の接続・送出設定。
    /// 送信トピックは <c>{TopicPrefix}/{DeviceId}/{tagId}</c> で構成される
    /// （例: <c>fa/telemetry/plc-1/Temperature</c>）。NiFi 側は <c>{TopicPrefix}/#</c> を購読する。
    /// </summary>
    public sealed class MqttPublisherOptions
    {
        /// <summary>MQTT ブローカのホスト名/IP。</summary>
        public string Host { get; set; } = "localhost";

        /// <summary>MQTT ブローカのポート。</summary>
        public int Port { get; set; } = 1883;

        /// <summary>クライアントID（ブローカ上で一意）。</summary>
        public string ClientId { get; set; } = "fa-bridge";

        /// <summary>送信元デバイス識別子。トピックと payload に載る。</summary>
        public string DeviceId { get; set; } = "plc-1";

        /// <summary>トピック接頭辞。</summary>
        public string TopicPrefix { get; set; } = "fa/telemetry";

        /// <summary>QoS（0/1/2）。既定は 1（AtLeastOnce）。</summary>
        public int Qos { get; set; } = 1;

        /// <summary>切断時の自動再接続間隔。</summary>
        public TimeSpan ReconnectDelay { get; set; } = TimeSpan.FromSeconds(5);

        /// <summary>
        /// 環境変数から設定を構築する（未設定項目は既定値）。
        /// <list type="bullet">
        /// <item><c>MQTT_HOST</c>, <c>MQTT_PORT</c>, <c>MQTT_CLIENT_ID</c></item>
        /// <item><c>MQTT_DEVICE_ID</c>, <c>MQTT_TOPIC_PREFIX</c>, <c>MQTT_QOS</c></item>
        /// </list>
        /// </summary>
        public static MqttPublisherOptions FromEnvironment()
        {
            var o = new MqttPublisherOptions();
            string host = Environment.GetEnvironmentVariable("MQTT_HOST");
            if (!string.IsNullOrWhiteSpace(host)) o.Host = host;

            if (int.TryParse(Environment.GetEnvironmentVariable("MQTT_PORT"), out int port)) o.Port = port;

            string clientId = Environment.GetEnvironmentVariable("MQTT_CLIENT_ID");
            if (!string.IsNullOrWhiteSpace(clientId)) o.ClientId = clientId;

            string deviceId = Environment.GetEnvironmentVariable("MQTT_DEVICE_ID");
            if (!string.IsNullOrWhiteSpace(deviceId)) o.DeviceId = deviceId;

            string prefix = Environment.GetEnvironmentVariable("MQTT_TOPIC_PREFIX");
            if (!string.IsNullOrWhiteSpace(prefix)) o.TopicPrefix = prefix;

            if (int.TryParse(Environment.GetEnvironmentVariable("MQTT_QOS"), out int qos) && qos >= 0 && qos <= 2)
                o.Qos = qos;

            return o;
        }
    }
}
