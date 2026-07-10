using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication.Abstractions;
using NModbus;
using NModbus.Data;
using NModbus.Device;

namespace Fa.Communication.Modbus
{
    /// <summary>
    /// Modbus TCP スレーブ（サーバ）としての <see cref="IFieldDeviceServer"/> 実装。
    /// NModbus のデータストアを保持し、マスタからの読書き要求に応答する。
    /// 上位はタグ単位で値を公開/取得でき、マスタ書込は <see cref="TagValueChanged"/> で通知する。
    /// </summary>
    public sealed class ModbusSlaveAdapter : IFieldDeviceServer
    {
        // AfterWrite はデータストア書込と同一スレッドで同期的に発火する。
        // ホスト自身の書込（SetTagValue）と、マスタからの書込を区別するためのスレッド局所フラグ。
        [ThreadStatic] private static bool _hostWriting;

        private readonly DeviceConfig _config;
        private readonly IAdapterLogger _log;
        private readonly Dictionary<string, TagDefinition> _tags;
        private readonly SlaveDataStore _dataStore = new SlaveDataStore();
        private readonly object _sync = new object();

        private TcpListener _listener;
        private IModbusSlaveNetwork _network;
        private CancellationTokenSource _cts;
        private Task _listenTask;
        private bool _running;

        public ModbusSlaveAdapter(DeviceConfig config, IAdapterLogger logger = null)
        {
            _config = config ?? throw new ArgumentNullException(nameof(config));
            _log = logger ?? NullAdapterLogger.Instance;
            _tags = config.Tags.ToDictionary(t => t.TagId, StringComparer.Ordinal);
        }

        public bool IsRunning => _running;

        public event EventHandler<TagValueChangedEventArgs> TagValueChanged;

        // ==================== ライフサイクル ====================

        public Task StartAsync(CancellationToken cancellationToken)
        {
            if (_running)
                return Task.CompletedTask;

            _cts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);

            IPAddress bindAddress;
            if (!IPAddress.TryParse(_config.Host, out bindAddress))
                bindAddress = IPAddress.Any; // ホスト名指定時は全 NIC で待受け

            _listener = new TcpListener(bindAddress, _config.Port);
            _listener.Start();

            var factory = new ModbusFactory();
            IModbusSlave slave = factory.CreateSlave(_config.UnitId, _dataStore);
            _network = factory.CreateSlaveNetwork(_listener);
            _network.AddSlave(slave);

            SubscribeWriteEvents();

            _listenTask = _network.ListenAsync(_cts.Token);
            _running = true;
            _log.Log(AdapterLogLevel.Info, $"スレーブ待受け開始 {bindAddress}:{_config.Port} (UnitId={_config.UnitId})");
            return Task.CompletedTask;
        }

        public async Task StopAsync()
        {
            if (!_running)
                return;

            _cts.Cancel();

            // リスナー停止だけでは確立済みの接続が残るため、ネットワークを破棄して接続を切る。
            try { _network?.Dispose(); } catch (Exception ex) { _log.Log(AdapterLogLevel.Debug, "network破棄時に例外", ex); }
            try { _listener.Stop(); } catch (Exception ex) { _log.Log(AdapterLogLevel.Debug, "listener停止時に例外", ex); }
            try
            {
                if (_listenTask != null)
                    await _listenTask.ConfigureAwait(false);
            }
            catch (OperationCanceledException) { /* 正常停止 */ }
            catch (Exception ex) { _log.Log(AdapterLogLevel.Warning, "待受け停止時に例外", ex); }

            _running = false;
            _listenTask = null;
            _network = null;
            _cts.Dispose();
            _cts = null;
        }

        // ==================== タグ値の設定/取得 ====================

        public void SetTagValue(string tagId, object value)
        {
            var tag = ResolveTag(tagId);
            lock (_sync)
            {
                _hostWriting = true; // 自身の書込では TagValueChanged を発火させない
                try
                {
                    switch (tag.ObjectType)
                    {
                        case ModbusObjectType.HoldingRegister:
                            _dataStore.HoldingRegisters.WritePoints(tag.Address, TagCodec.EncodeRegisters(tag, value));
                            break;
                        case ModbusObjectType.InputRegister:
                            _dataStore.InputRegisters.WritePoints(tag.Address, TagCodec.EncodeRegisters(tag, value));
                            break;
                        case ModbusObjectType.Coil:
                            _dataStore.CoilDiscretes.WritePoints(tag.Address, new[] { TagCodec.EncodeBit(tag, value) });
                            break;
                        case ModbusObjectType.DiscreteInput:
                            _dataStore.CoilInputs.WritePoints(tag.Address, new[] { TagCodec.EncodeBit(tag, value) });
                            break;
                        default:
                            throw new NotSupportedException($"未対応の領域: {tag.ObjectType}");
                    }
                }
                finally
                {
                    _hostWriting = false;
                }
            }
        }

        public TagValue GetTagValue(string tagId)
        {
            var tag = ResolveTag(tagId);
            lock (_sync)
            {
                return ReadTagFromStore(tag);
            }
        }

        private TagValue ReadTagFromStore(TagDefinition tag)
        {
            object value;
            switch (tag.ObjectType)
            {
                case ModbusObjectType.HoldingRegister:
                    value = TagCodec.DecodeRegisters(tag, _dataStore.HoldingRegisters.ReadPoints(tag.Address, tag.RegisterCount));
                    break;
                case ModbusObjectType.InputRegister:
                    value = TagCodec.DecodeRegisters(tag, _dataStore.InputRegisters.ReadPoints(tag.Address, tag.RegisterCount));
                    break;
                case ModbusObjectType.Coil:
                    value = TagCodec.DecodeBit(tag, _dataStore.CoilDiscretes.ReadPoints(tag.Address, 1)[0]);
                    break;
                case ModbusObjectType.DiscreteInput:
                    value = TagCodec.DecodeBit(tag, _dataStore.CoilInputs.ReadPoints(tag.Address, 1)[0]);
                    break;
                default:
                    throw new NotSupportedException($"未対応の領域: {tag.ObjectType}");
            }
            return TagValue.Good(tag.TagId, value);
        }

        // ==================== マスタ書込の検知 ====================

        private void SubscribeWriteEvents()
        {
            _dataStore.HoldingRegisters.AfterWrite += (s, e) => OnMasterWrite(ModbusObjectType.HoldingRegister, e);
            _dataStore.CoilDiscretes.AfterWrite += (s, e) => OnMasterWrite(ModbusObjectType.Coil, e);
        }

        private void OnMasterWrite(ModbusObjectType area, PointEventArgs e)
        {
            if (_hostWriting)
                return; // ホスト自身の書込は無視

            int writeStart = e.StartAddress;
            int writeEnd = e.StartAddress + e.NumberOfPoints; // 排他的上限

            foreach (var tag in _config.Tags.Where(t => t.ObjectType == area))
            {
                int tagStart = tag.Address;
                int tagEnd = tag.Address + (tag.IsBitArea ? 1 : tag.RegisterCount);
                bool overlaps = tagStart < writeEnd && writeStart < tagEnd;
                if (!overlaps)
                    continue;

                TagValue value;
                lock (_sync)
                {
                    value = ReadTagFromStore(tag);
                }
                TagValueChanged?.Invoke(this, new TagValueChangedEventArgs(value));
            }
        }

        // ==================== 補助 ====================

        private TagDefinition ResolveTag(string tagId)
        {
            if (tagId == null) throw new ArgumentNullException(nameof(tagId));
            if (!_tags.TryGetValue(tagId, out var tag))
                throw new ArgumentException($"未定義のタグです: '{tagId}'", nameof(tagId));
            return tag;
        }

        public void Dispose()
        {
            try { StopAsync().GetAwaiter().GetResult(); }
            catch { /* Dispose では握りつぶす */ }
        }
    }
}
