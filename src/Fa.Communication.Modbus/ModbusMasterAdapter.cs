using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication.Abstractions;

namespace Fa.Communication.Modbus
{
    /// <summary>
    /// Modbus TCP マスタとしての <see cref="IFieldDeviceAdapter"/> 実装。
    /// 接続管理・自動再接続・周期ポーリング・即時読書きを担う。
    /// 実通信は差し替え可能な <see cref="IModbusChannel"/> に委譲する。
    /// </summary>
    public sealed class ModbusMasterAdapter : IFieldDeviceAdapter
    {
        private readonly DeviceConfig _config;
        private readonly IModbusChannel _channel;
        private readonly IAdapterLogger _log;
        private readonly Dictionary<string, TagDefinition> _tags;
        private readonly Dictionary<string, object> _lastValues = new Dictionary<string, object>();

        // Modbus TCP は1コネクション上で要求/応答が直列。ポーリングと即時要求を直列化する。
        private readonly SemaphoreSlim _ioGate = new SemaphoreSlim(1, 1);

        private CancellationTokenSource _cts;
        private Task _pollTask;
        private ConnectionState _state = ConnectionState.Disconnected;

        public ModbusMasterAdapter(DeviceConfig config, IModbusChannel channel, IAdapterLogger logger = null)
        {
            _config = config ?? throw new ArgumentNullException(nameof(config));
            _channel = channel ?? throw new ArgumentNullException(nameof(channel));
            _log = logger ?? NullAdapterLogger.Instance;
            _tags = config.Tags.ToDictionary(t => t.TagId, StringComparer.Ordinal);
        }

        public ConnectionState State => _state;

        public event EventHandler<ConnectionStateChangedEventArgs> ConnectionStateChanged;
        public event EventHandler<TagValueChangedEventArgs> TagValueChanged;

        // ==================== ライフサイクル ====================

        public async Task StartAsync(CancellationToken cancellationToken)
        {
            if (_pollTask != null)
                return; // 既に開始済み

            _cts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);

            // 初回接続はリトライ付きで確立し、失敗時は例外を通知する。
            await ConnectWithRetryAsync(_cts.Token).ConfigureAwait(false);

            _pollTask = Task.Run(() => PollLoopAsync(_cts.Token));
        }

        public async Task StopAsync()
        {
            if (_cts == null)
                return;

            _cts.Cancel();
            try
            {
                if (_pollTask != null)
                    await _pollTask.ConfigureAwait(false);
            }
            catch (OperationCanceledException) { /* 正常停止 */ }
            catch (Exception ex) { _log.Log(AdapterLogLevel.Warning, "停止時に例外", ex); }

            await SafeDisconnectAsync().ConfigureAwait(false);
            SetState(ConnectionState.Disconnected);

            _pollTask = null;
            _cts.Dispose();
            _cts = null;
        }

        // ==================== 即時読書き ====================

        public Task<TagValue> ReadTagAsync(string tagId, CancellationToken cancellationToken)
            => ReadTagCoreAsync(ResolveTag(tagId), cancellationToken);

        public Task WriteTagAsync(string tagId, object value, CancellationToken cancellationToken)
        {
            var tag = ResolveTag(tagId);
            if (tag.Access != TagAccess.ReadWrite)
                throw new InvalidOperationException($"タグ '{tagId}' は読取専用です。");
            return WriteTagCoreAsync(tag, value, cancellationToken);
        }

        // ==================== ポーリング ====================

        private async Task PollLoopAsync(CancellationToken ct)
        {
            while (!ct.IsCancellationRequested)
            {
                try
                {
                    if (!_channel.IsConnected)
                    {
                        await ReconnectAsync(ct).ConfigureAwait(false);
                    }
                    else
                    {
                        await PollOnceAsync(ct).ConfigureAwait(false);
                    }
                }
                catch (OperationCanceledException)
                {
                    break;
                }
                catch (Exception ex)
                {
                    // 通信断とみなし、切断して次サイクルで再接続する。
                    _log.Log(AdapterLogLevel.Error, "ポーリング中に通信異常", ex);
                    SetState(ConnectionState.Faulted);
                    await SafeDisconnectAsync().ConfigureAwait(false);
                }

                await DelayQuietAsync(_config.PollInterval, ct).ConfigureAwait(false);
            }
        }

        private async Task PollOnceAsync(CancellationToken ct)
        {
            foreach (var tag in _config.Tags)
            {
                ct.ThrowIfCancellationRequested();
                TagValue value = await ReadTagCoreAsync(tag, ct).ConfigureAwait(false);
                RaiseIfChanged(value);
            }
        }

        private void RaiseIfChanged(TagValue value)
        {
            bool hasPrev = _lastValues.TryGetValue(value.TagId, out var prev);
            if (!ChangeDetector.IsSignificant(_tags[value.TagId], prev, value.Value, hasPrev))
                return;

            // 通知したときだけ基準値を更新する（不感帯の基準は「前回通知値」）。
            _lastValues[value.TagId] = value.Value;
            TagValueChanged?.Invoke(this, new TagValueChangedEventArgs(value));
        }

        // ==================== コア I/O ====================

        private async Task<TagValue> ReadTagCoreAsync(TagDefinition tag, CancellationToken ct)
        {
            await _ioGate.WaitAsync(ct).ConfigureAwait(false);
            try
            {
                object value;
                switch (tag.ObjectType)
                {
                    case ModbusObjectType.HoldingRegister:
                    {
                        var regs = await _channel.ReadHoldingRegistersAsync(_config.UnitId, tag.Address, tag.RegisterCount, ct).ConfigureAwait(false);
                        value = TagCodec.DecodeRegisters(tag, regs);
                        break;
                    }
                    case ModbusObjectType.InputRegister:
                    {
                        var regs = await _channel.ReadInputRegistersAsync(_config.UnitId, tag.Address, tag.RegisterCount, ct).ConfigureAwait(false);
                        value = TagCodec.DecodeRegisters(tag, regs);
                        break;
                    }
                    case ModbusObjectType.Coil:
                    {
                        var bits = await _channel.ReadCoilsAsync(_config.UnitId, tag.Address, 1, ct).ConfigureAwait(false);
                        value = TagCodec.DecodeBit(tag, bits[0]);
                        break;
                    }
                    case ModbusObjectType.DiscreteInput:
                    {
                        var bits = await _channel.ReadDiscreteInputsAsync(_config.UnitId, tag.Address, 1, ct).ConfigureAwait(false);
                        value = TagCodec.DecodeBit(tag, bits[0]);
                        break;
                    }
                    default:
                        throw new NotSupportedException($"未対応の領域: {tag.ObjectType}");
                }

                return TagValue.Good(tag.TagId, value);
            }
            finally
            {
                _ioGate.Release();
            }
        }

        private async Task WriteTagCoreAsync(TagDefinition tag, object value, CancellationToken ct)
        {
            await _ioGate.WaitAsync(ct).ConfigureAwait(false);
            try
            {
                switch (tag.ObjectType)
                {
                    case ModbusObjectType.HoldingRegister:
                        await _channel.WriteHoldingRegistersAsync(_config.UnitId, tag.Address, TagCodec.EncodeRegisters(tag, value), ct).ConfigureAwait(false);
                        break;
                    case ModbusObjectType.Coil:
                        await _channel.WriteCoilsAsync(_config.UnitId, tag.Address, new[] { TagCodec.EncodeBit(tag, value) }, ct).ConfigureAwait(false);
                        break;
                    default:
                        throw new InvalidOperationException($"領域 {tag.ObjectType} は書込不可です。");
                }
            }
            finally
            {
                _ioGate.Release();
            }
        }

        // ==================== 接続管理 ====================

        private async Task ConnectWithRetryAsync(CancellationToken ct)
        {
            SetState(ConnectionState.Connecting);
            int attempts = Math.Max(1, _config.RetryCount + 1);
            Exception last = null;

            for (int i = 0; i < attempts; i++)
            {
                ct.ThrowIfCancellationRequested();
                try
                {
                    await _channel.ConnectAsync(ct).ConfigureAwait(false);
                    SetState(ConnectionState.Connected);
                    return;
                }
                catch (OperationCanceledException)
                {
                    throw;
                }
                catch (Exception ex)
                {
                    last = ex;
                    _log.Log(AdapterLogLevel.Warning, $"接続失敗 (試行 {i + 1}/{attempts})", ex);
                    if (i < attempts - 1)
                        await DelayQuietAsync(_config.PollInterval, ct).ConfigureAwait(false);
                }
            }

            SetState(ConnectionState.Faulted);
            throw new InvalidOperationException($"{_config.Host}:{_config.Port} への接続に失敗しました。", last);
        }

        /// <summary>ポーリングループからの再接続（1サイクル1試行、例外は投げない）。</summary>
        private async Task ReconnectAsync(CancellationToken ct)
        {
            SetState(ConnectionState.Connecting);
            try
            {
                await _channel.ConnectAsync(ct).ConfigureAwait(false);
                SetState(ConnectionState.Connected);
                _log.Log(AdapterLogLevel.Info, "再接続しました。");
            }
            catch (OperationCanceledException)
            {
                throw;
            }
            catch (Exception ex)
            {
                SetState(ConnectionState.Faulted);
                _log.Log(AdapterLogLevel.Warning, "再接続失敗", ex);
            }
        }

        private async Task SafeDisconnectAsync()
        {
            try { await _channel.DisconnectAsync().ConfigureAwait(false); }
            catch (Exception ex) { _log.Log(AdapterLogLevel.Debug, "切断時に例外", ex); }
        }

        // ==================== 補助 ====================

        private TagDefinition ResolveTag(string tagId)
        {
            if (tagId == null) throw new ArgumentNullException(nameof(tagId));
            if (!_tags.TryGetValue(tagId, out var tag))
                throw new ArgumentException($"未定義のタグです: '{tagId}'", nameof(tagId));
            return tag;
        }

        private void SetState(ConnectionState next)
        {
            if (_state == next)
                return;
            _state = next;
            ConnectionStateChanged?.Invoke(this, new ConnectionStateChangedEventArgs(next));
        }

        private static async Task DelayQuietAsync(TimeSpan delay, CancellationToken ct)
        {
            try { await Task.Delay(delay, ct).ConfigureAwait(false); }
            catch (OperationCanceledException) { /* 停止要求 */ }
        }

        public void Dispose()
        {
            try { StopAsync().GetAwaiter().GetResult(); }
            catch { /* Dispose では握りつぶす */ }
            _ioGate.Dispose();
            _channel.Dispose();
        }
    }
}
