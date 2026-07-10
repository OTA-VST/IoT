using System;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;
using NModbus;
using NModbus.Data;

namespace Fa.Communication.Poc.ModbusLoopback
{
    /// <summary>
    /// Phase 0 PoC: Modbus TCP の Slave(サーバ) を in-process で起動し、
    /// Master(クライアント) から書込→読戻しの往復を確認する疎通スパイク。
    /// NModbus 採用可否の検証が目的。
    /// </summary>
    internal static class Program
    {
        private const int Port = 5502;          // 502 は管理者権限が必要なため回避
        private const byte UnitId = 1;

        private static int Main()
        {
            var factory = new ModbusFactory();
            var cts = new CancellationTokenSource();

            // --- Slave (サーバ) 側をバックグラウンドで起動 ---
            var listener = new TcpListener(IPAddress.Loopback, Port);
            listener.Start();

            var dataStore = new DefaultSlaveDataStore();
            IModbusSlave slave = factory.CreateSlave(UnitId, dataStore);
            IModbusSlaveNetwork network = factory.CreateSlaveNetwork(listener);
            network.AddSlave(slave);

            Task listenTask = network.ListenAsync(cts.Token);

            // Slave 側に初期値を仕込んでおく（Master からの読取を検証するため）
            // NModbus の命名: Coils=CoilDiscretes / Discrete Inputs=CoilInputs
            dataStore.InputRegisters.WritePoints(0, new ushort[] { 111, 222, 333 });
            dataStore.CoilInputs.WritePoints(0, new[] { true, false, true, true });

            bool ok = true;
            try
            {
                using (var client = new TcpClient())
                {
                    client.Connect(IPAddress.Loopback, Port);
                    IModbusMaster master = factory.CreateMaster(client);

                    Console.WriteLine("=== Modbus TCP ループバック疎通 PoC ===");
                    Console.WriteLine($"Slave listening on {IPAddress.Loopback}:{Port} (UnitId={UnitId})");
                    Console.WriteLine();

                    // 1) Holding Registers: Master から書込 → 読戻し (FC16 / FC03)
                    ushort[] wrote = { 10, 20, 30, 40 };
                    master.WriteMultipleRegisters(UnitId, 0, wrote);
                    ushort[] read = master.ReadHoldingRegisters(UnitId, 0, (ushort)wrote.Length);
                    ok &= Report("Holding Registers 書込→読戻し", wrote, read);

                    // 2) Coils: Master から書込 → 読戻し (FC15 / FC01)
                    bool[] coilsWrote = { true, false, true, true };
                    master.WriteMultipleCoils(UnitId, 0, coilsWrote);
                    bool[] coilsRead = master.ReadCoils(UnitId, 0, (ushort)coilsWrote.Length);
                    ok &= Report("Coils 書込→読戻し", coilsWrote, coilsRead);

                    // 3) Input Registers: Slave初期値を Master が読取 (FC04, 読取専用)
                    ushort[] inRead = master.ReadInputRegisters(UnitId, 0, 3);
                    ok &= Report("Input Registers 読取", new ushort[] { 111, 222, 333 }, inRead);

                    // 4) Discrete Inputs: Slave初期値を Master が読取 (FC02, 読取専用)
                    bool[] diRead = master.ReadInputs(UnitId, 0, 4);
                    ok &= Report("Discrete Inputs 読取", new[] { true, false, true, true }, diRead);
                }
            }
            catch (Exception ex)
            {
                ok = false;
                Console.WriteLine($"[ERROR] {ex.GetType().Name}: {ex.Message}");
            }
            finally
            {
                cts.Cancel();
                listener.Stop();
                try { listenTask.Wait(TimeSpan.FromSeconds(2)); } catch { /* 停止時例外は無視 */ }
            }

            Console.WriteLine();
            Console.WriteLine(ok ? "RESULT: PASS ✅  全項目で往復成功" : "RESULT: FAIL ❌");
            return ok ? 0 : 1;
        }

        private static bool Report<T>(string title, T[] expected, T[] actual)
        {
            bool match = expected.SequenceEqual(actual);
            Console.WriteLine($"[{(match ? "OK" : "NG")}] {title}");
            Console.WriteLine($"      expected: [{string.Join(", ", expected)}]");
            Console.WriteLine($"      actual  : [{string.Join(", ", actual)}]");
            return match;
        }
    }
}
