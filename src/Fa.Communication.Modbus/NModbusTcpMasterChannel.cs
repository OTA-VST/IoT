using System;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication.Abstractions;
using NModbus;

namespace Fa.Communication.Modbus
{
    /// <summary>
    /// NModbus を用いた Modbus TCP マスタの <see cref="IModbusChannel"/> 実装。
    /// 生のレジスタ/コイル読書きのみを担い、型変換は上位に委ねる。
    /// </summary>
    public sealed class NModbusTcpMasterChannel : IModbusChannel
    {
        private readonly string _host;
        private readonly int _port;
        private readonly TimeSpan _timeout;
        private readonly ModbusFactory _factory = new ModbusFactory();

        private TcpClient _client;
        private IModbusMaster _master;

        public NModbusTcpMasterChannel(string host, int port, TimeSpan timeout)
        {
            _host = host ?? throw new ArgumentNullException(nameof(host));
            _port = port;
            _timeout = timeout;
        }

        public bool IsConnected => _client != null && _client.Connected;

        public async Task ConnectAsync(CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();

            Dispose(); // 再接続時の後始末
            _client = new TcpClient();
            await _client.ConnectAsync(_host, _port).ConfigureAwait(false);

            _master = _factory.CreateMaster(_client);
            var ms = (int)_timeout.TotalMilliseconds;
            _master.Transport.ReadTimeout = ms;
            _master.Transport.WriteTimeout = ms;
        }

        public Task DisconnectAsync()
        {
            Dispose();
            return Task.CompletedTask;
        }

        public Task<ushort[]> ReadHoldingRegistersAsync(byte unitId, ushort startAddress, ushort count, CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            return EnsureMaster().ReadHoldingRegistersAsync(unitId, startAddress, count);
        }

        public Task<ushort[]> ReadInputRegistersAsync(byte unitId, ushort startAddress, ushort count, CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            return EnsureMaster().ReadInputRegistersAsync(unitId, startAddress, count);
        }

        public Task<bool[]> ReadCoilsAsync(byte unitId, ushort startAddress, ushort count, CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            return EnsureMaster().ReadCoilsAsync(unitId, startAddress, count);
        }

        public Task<bool[]> ReadDiscreteInputsAsync(byte unitId, ushort startAddress, ushort count, CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            return EnsureMaster().ReadInputsAsync(unitId, startAddress, count);
        }

        public Task WriteHoldingRegistersAsync(byte unitId, ushort startAddress, ushort[] values, CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            return EnsureMaster().WriteMultipleRegistersAsync(unitId, startAddress, values);
        }

        public Task WriteCoilsAsync(byte unitId, ushort startAddress, bool[] values, CancellationToken cancellationToken)
        {
            cancellationToken.ThrowIfCancellationRequested();
            return EnsureMaster().WriteMultipleCoilsAsync(unitId, startAddress, values);
        }

        private IModbusMaster EnsureMaster()
        {
            if (_master == null)
                throw new InvalidOperationException("未接続です。先に ConnectAsync を呼び出してください。");
            return _master;
        }

        public void Dispose()
        {
            _master?.Dispose();
            _master = null;
            _client?.Close();
            _client?.Dispose();
            _client = null;
        }
    }
}
