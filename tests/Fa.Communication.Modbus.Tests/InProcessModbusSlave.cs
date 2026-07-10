using System;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;
using NModbus;
using NModbus.Data;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>
    /// テスト用の in-process Modbus TCP スレーブ（疑似機器）。
    /// 空きポートで待受け、<see cref="DataStore"/> 経由で値を仕込める。
    /// </summary>
    public sealed class InProcessModbusSlave : IDisposable
    {
        private readonly TcpListener _listener;
        private readonly CancellationTokenSource _cts = new CancellationTokenSource();
        private readonly Task _listenTask;

        public int Port { get; }
        public DefaultSlaveDataStore DataStore { get; }

        public InProcessModbusSlave(byte unitId = 1)
        {
            Port = GetFreeTcpPort();
            _listener = new TcpListener(IPAddress.Loopback, Port);
            _listener.Start();

            var factory = new ModbusFactory();
            DataStore = new DefaultSlaveDataStore();
            IModbusSlave slave = factory.CreateSlave(unitId, DataStore);
            IModbusSlaveNetwork network = factory.CreateSlaveNetwork(_listener);
            network.AddSlave(slave);

            _listenTask = network.ListenAsync(_cts.Token);
        }

        private static int GetFreeTcpPort()
        {
            var l = new TcpListener(IPAddress.Loopback, 0);
            l.Start();
            int port = ((IPEndPoint)l.LocalEndpoint).Port;
            l.Stop();
            return port;
        }

        public void Dispose()
        {
            _cts.Cancel();
            try { _listener.Stop(); } catch { /* ignore */ }
            try { _listenTask.Wait(TimeSpan.FromSeconds(1)); } catch { /* ignore */ }
            _cts.Dispose();
        }
    }
}
