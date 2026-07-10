using System;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication.Abstractions;
using MQTTnet;
using MQTTnet.Client;
using MQTTnet.Extensions.ManagedClient;
using MQTTnet.Protocol;

namespace Fa.Communication.Mqtt
{
    /// <summary>
    /// <see cref="IFieldDeviceAdapter"/> が発火する <see cref="TagValue"/> を JSON 化して MQTT へ publish する送出層。
    /// ブローカ切断中もメッセージは内部キューへ退避され、再接続後に送出される（ManagedClient）。
    /// </summary>
    /// <example>
    /// <code>
    /// using var publisher = new MqttTagPublisher(MqttPublisherOptions.FromEnvironment());
    /// await publisher.StartAsync(CancellationToken.None);
    /// publisher.Attach(master);   // master.TagValueChanged を購読
    /// </code>
    /// </example>
    public sealed class MqttTagPublisher : IDisposable
    {
        private readonly MqttPublisherOptions _options;
        private readonly IAdapterLogger _logger;
        private readonly IManagedMqttClient _client;
        private readonly MqttQualityOfServiceLevel _qos;
        private static readonly JsonSerializerOptions JsonOptions = new JsonSerializerOptions
        {
            // 値は数値/真偽のみのため最小構成。null 値も明示的に載せる。
            DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.Never,
        };

        private IFieldDeviceAdapter _attached;
        private bool _disposed;

        public MqttTagPublisher(MqttPublisherOptions options, IAdapterLogger logger = null)
        {
            _options = options ?? throw new ArgumentNullException(nameof(options));
            _logger = logger ?? NullAdapterLogger.Instance;
            _client = new MqttFactory().CreateManagedMqttClient();
            _qos = ToQos(options.Qos);

            _client.ConnectedAsync += e =>
            {
                _logger.Log(AdapterLogLevel.Info, $"MQTT connected to {_options.Host}:{_options.Port}");
                return Task.CompletedTask;
            };
            _client.DisconnectedAsync += e =>
            {
                _logger.Log(AdapterLogLevel.Warning, "MQTT disconnected (will auto-reconnect)", e?.Exception);
                return Task.CompletedTask;
            };
            _client.ConnectingFailedAsync += e =>
            {
                _logger.Log(AdapterLogLevel.Error, "MQTT connect failed", e?.Exception);
                return Task.CompletedTask;
            };
        }

        /// <summary>ブローカへの接続を開始する（非同期に確立・再接続を維持）。</summary>
        public async Task StartAsync(CancellationToken cancellationToken)
        {
            var clientOptions = new MqttClientOptionsBuilder()
                .WithClientId(_options.ClientId)
                .WithTcpServer(_options.Host, _options.Port)
                .WithCleanSession(true)
                .Build();

            var managedOptions = new ManagedMqttClientOptionsBuilder()
                .WithClientOptions(clientOptions)
                .WithAutoReconnectDelay(_options.ReconnectDelay)
                .Build();

            await _client.StartAsync(managedOptions).ConfigureAwait(false);
        }

        /// <summary>アダプタの値変化イベントを購読し、以後の値を自動送出する。</summary>
        public void Attach(IFieldDeviceAdapter adapter)
        {
            if (adapter == null) throw new ArgumentNullException(nameof(adapter));
            if (_attached != null) throw new InvalidOperationException("already attached");
            _attached = adapter;
            adapter.TagValueChanged += OnTagValueChanged;
        }

        private void OnTagValueChanged(object sender, TagValueChangedEventArgs e)
        {
            // イベントハンドラは同期。キュー投入(EnqueueAsync)は即時なので待たずに投げる。
            _ = PublishAsync(e.Value);
        }

        /// <summary>1タグ値を送出（内部キューへ投入）する。</summary>
        public async Task PublishAsync(TagValue value)
        {
            if (value == null) throw new ArgumentNullException(nameof(value));
            try
            {
                string topic = $"{_options.TopicPrefix}/{_options.DeviceId}/{value.TagId}";
                byte[] payload = Serialize(value);

                var message = new MqttApplicationMessageBuilder()
                    .WithTopic(topic)
                    .WithPayload(payload)
                    .WithQualityOfServiceLevel(_qos)
                    .WithRetainFlag(false)
                    .Build();

                await _client.EnqueueAsync(message).ConfigureAwait(false);
            }
            catch (Exception ex)
            {
                _logger.Log(AdapterLogLevel.Error, $"MQTT publish failed for {value.TagId}", ex);
            }
        }

        private byte[] Serialize(TagValue value)
        {
            var payload = new TelemetryPayload
            {
                DeviceId = _options.DeviceId,
                TagId = value.TagId,
                Value = value.Value,
                Quality = value.Quality.ToString(),
                TimestampUtc = value.TimestampUtc.UtcDateTime.ToString("O"),
            };
            return Encoding.UTF8.GetBytes(JsonSerializer.Serialize(payload, JsonOptions));
        }

        /// <summary>送出を停止し接続を閉じる。</summary>
        public async Task StopAsync()
        {
            if (_attached != null)
            {
                _attached.TagValueChanged -= OnTagValueChanged;
                _attached = null;
            }
            await _client.StopAsync().ConfigureAwait(false);
        }

        private static MqttQualityOfServiceLevel ToQos(int qos)
        {
            switch (qos)
            {
                case 0: return MqttQualityOfServiceLevel.AtMostOnce;
                case 2: return MqttQualityOfServiceLevel.ExactlyOnce;
                default: return MqttQualityOfServiceLevel.AtLeastOnce;
            }
        }

        public void Dispose()
        {
            if (_disposed) return;
            _disposed = true;
            if (_attached != null)
            {
                _attached.TagValueChanged -= OnTagValueChanged;
                _attached = null;
            }
            _client.Dispose();
        }
    }
}
