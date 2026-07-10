using System.Text.Json.Serialization;

namespace Fa.Communication.Mqtt
{
    /// <summary>
    /// MQTT へ送出する1タグ分のテレメトリ JSON。NiFi（ConsumeMQTT）が受ける契約スキーマ。
    /// 例: <c>{"deviceId":"plc-1","tagId":"Temperature","value":25.0,"quality":"Good","timestampUtc":"2026-07-10T12:34:56.789Z"}</c>
    /// </summary>
    public sealed class TelemetryPayload
    {
        [JsonPropertyName("deviceId")]
        public string DeviceId { get; set; }

        [JsonPropertyName("tagId")]
        public string TagId { get; set; }

        /// <summary>スケーリング・型変換後の論理値（数値/真偽）。異常時は null。</summary>
        [JsonPropertyName("value")]
        public object Value { get; set; }

        /// <summary>品質（Good / Uncertain / Bad / CommunicationError）。</summary>
        [JsonPropertyName("quality")]
        public string Quality { get; set; }

        /// <summary>値取得時刻（UTC, ISO 8601）。</summary>
        [JsonPropertyName("timestampUtc")]
        public string TimestampUtc { get; set; }
    }
}
