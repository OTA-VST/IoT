using System;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication.Abstractions;
using Fa.Communication.Modbus;
using Xunit;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>
    /// 自動再接続と、実通信を介した多様なデータ型/エンディアンの往復（Phase 6）。
    /// </summary>
    public class ReconnectAndDataTypeTests
    {
        private const byte UnitId = 1;

        private static DeviceConfig BuildConfig(int port)
        {
            var config = new DeviceConfig
            {
                Host = "127.0.0.1",
                Port = port,
                UnitId = UnitId,
                PollInterval = TimeSpan.FromMilliseconds(100),
                Timeout = TimeSpan.FromSeconds(2),
                RetryCount = 1,
            };
            config.Tags.Add(new TagDefinition
            {
                TagId = "temp",
                ObjectType = ModbusObjectType.HoldingRegister,
                Address = 0,
                ValueType = ModbusValueType.Int16,
                Scale = 0.1,
                Access = TagAccess.ReadWrite,
            });
            config.Tags.Add(new TagDefinition
            {
                TagId = "counterBE",
                ObjectType = ModbusObjectType.HoldingRegister,
                Address = 20,
                ValueType = ModbusValueType.UInt32,
                WordOrder = WordOrder.BigEndian,
                Access = TagAccess.ReadWrite,
            });
            config.Tags.Add(new TagDefinition
            {
                TagId = "counterLE",
                ObjectType = ModbusObjectType.HoldingRegister,
                Address = 30,
                ValueType = ModbusValueType.UInt32,
                WordOrder = WordOrder.LittleEndian,
                Access = TagAccess.ReadWrite,
            });
            return config;
        }

        private static ModbusMasterAdapter BuildMaster(DeviceConfig config, IAdapterLogger logger = null)
            => new ModbusMasterAdapter(config, new NModbusTcpMasterChannel(config.Host, config.Port, config.Timeout), logger);

        private sealed class ListLogger : IAdapterLogger
        {
            private readonly System.Collections.Generic.List<string> _lines = new System.Collections.Generic.List<string>();
            public void Log(AdapterLogLevel level, string message, Exception exception = null)
            {
                lock (_lines)
                    _lines.Add($"{level}: {message}{(exception != null ? " | " + exception.GetType().Name + ": " + exception.Message : "")}");
            }
            public string Dump()
            {
                lock (_lines)
                    return string.Join("\n", _lines);
            }
        }

        [Theory]
        [InlineData("counterBE")]
        [InlineData("counterLE")]
        public async Task Uint32_round_trips_through_master_and_slave(string tagId)
        {
            int port = TestNet.GetFreeTcpPort();
            using (var slave = new ModbusSlaveAdapter(BuildConfig(port)))
            using (var master = BuildMaster(BuildConfig(port)))
            {
                await slave.StartAsync(CancellationToken.None);
                await master.StartAsync(CancellationToken.None);

                await master.WriteTagAsync(tagId, 0x12345678u, CancellationToken.None);
                var value = await master.ReadTagAsync(tagId, CancellationToken.None);

                Assert.Equal(0x12345678u, Assert.IsType<uint>(value.Value));
                Assert.Equal(0x12345678u, Assert.IsType<uint>(slave.GetTagValue(tagId).Value));

                await master.StopAsync();
                await slave.StopAsync();
            }
        }

        [Fact]
        public async Task Master_auto_reconnects_after_slave_restart()
        {
            int port = TestNet.GetFreeTcpPort();
            var logger = new ListLogger();
            using (var master = BuildMaster(BuildConfig(port), logger))
            {
                master.ConnectionStateChanged += (s, e) => logger.Log(AdapterLogLevel.Info, "State=" + e.State);
                // 1) 最初のスレーブで疎通
                var slave1 = new ModbusSlaveAdapter(BuildConfig(port));
                await slave1.StartAsync(CancellationToken.None);
                slave1.SetTagValue("temp", 10.0);

                await master.StartAsync(CancellationToken.None);
                var initial = await master.ReadTagAsync("temp", CancellationToken.None);
                Assert.Equal(10.0, Assert.IsType<double>(initial.Value), 6);

                // 2) スレーブを落とす（通信断）
                await slave1.StopAsync();
                slave1.Dispose();

                // 3) 同じポートで新しいスレーブを起動
                var slave2 = new ModbusSlaveAdapter(BuildConfig(port));
                await slave2.StartAsync(CancellationToken.None);
                slave2.SetTagValue("temp", 55.5);

                // 4) マスタが自動再接続し、新しい値を読めることを確認
                bool recovered = await WaitForTagAsync(master, "temp", 55.5, TimeSpan.FromSeconds(10));
                Assert.True(recovered, "スレーブ再起動後に自動再接続できませんでした。\nログ:\n" + logger.Dump());
                Assert.Equal(ConnectionState.Connected, master.State);

                await master.StopAsync();
                await slave2.StopAsync();
                slave2.Dispose();
            }
        }

        private static async Task<bool> WaitForTagAsync(IFieldDeviceAdapter master, string tagId, double expected, TimeSpan timeout)
        {
            var deadline = DateTime.UtcNow + timeout;
            while (DateTime.UtcNow < deadline)
            {
                try
                {
                    var v = await master.ReadTagAsync(tagId, CancellationToken.None);
                    if (v.IsGood && Math.Abs(Convert.ToDouble(v.Value) - expected) < 1e-6)
                        return true;
                }
                catch
                {
                    // 再接続中は例外になり得るのでリトライ
                }
                await Task.Delay(100);
            }
            return false;
        }
    }
}
