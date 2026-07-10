using System.Net;
using System.Net.Sockets;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>テスト用ネットワークユーティリティ。</summary>
    internal static class TestNet
    {
        /// <summary>ローカルの空き TCP ポートを取得する。</summary>
        public static int GetFreeTcpPort()
        {
            var l = new TcpListener(IPAddress.Loopback, 0);
            l.Start();
            int port = ((IPEndPoint)l.LocalEndpoint).Port;
            l.Stop();
            return port;
        }
    }
}
