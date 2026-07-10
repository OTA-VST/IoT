using System;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication.Abstractions;
using Fa.Communication.Modbus;
using Xunit;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>
    /// ModbusSlaveAdapter を、自作 ModbusMasterAdapter をクライアントに用いて検証する
    /// end-to-end 結合テスト（Phase 3 検証）。
    /// </summary>
    public class SlaveAdapterIntegrationTests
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
                TagId = "run",
                ObjectType = ModbusObjectType.Coil,
                Address = 0,
                ValueType = ModbusValueType.Bool,
                Access = TagAccess.ReadWrite,
            });
            return config;
        }

        private static ModbusMasterAdapter BuildMaster(DeviceConfig config)
        {
            var channel = new NModbusTcpMasterChannel(config.Host, config.Port, config.Timeout);
            return new ModbusMasterAdapter(config, channel);
        }

        [Fact]
        public async Task Master_reads_value_published_by_slave_host()
        {
            int port = TestNet.GetFreeTcpPort();
            using (var slave = new ModbusSlaveAdapter(BuildConfig(port)))
            {
                await slave.StartAsync(CancellationToken.None);
                slave.SetTagValue("temp", 23.5); // ホストが公開

                using (var master = BuildMaster(BuildConfig(port)))
                {
                    await master.StartAsync(CancellationToken.None);
                    var value = await master.ReadTagAsync("temp", CancellationToken.None);

                    Assert.True(value.IsGood);
                    Assert.Equal(23.5, Assert.IsType<double>(value.Value), 6);

                    await master.StopAsync();
                }
                await slave.StopAsync();
            }
        }

        [Fact]
        public async Task Master_write_reflects_in_slave_and_raises_event()
        {
            int port = TestNet.GetFreeTcpPort();
            using (var slave = new ModbusSlaveAdapter(BuildConfig(port)))
            {
                var tcs = new TaskCompletionSource<TagValue>();
                slave.TagValueChanged += (s, e) =>
                {
                    if (e.Value.TagId == "temp")
                        tcs.TrySetResult(e.Value);
                };

                await slave.StartAsync(CancellationToken.None);

                using (var master = BuildMaster(BuildConfig(port)))
                {
                    await master.StartAsync(CancellationToken.None);
                    await master.WriteTagAsync("temp", 30.0, CancellationToken.None); // マスタが書込

                    var completed = await Task.WhenAny(tcs.Task, Task.Delay(TimeSpan.FromSeconds(3)));
                    Assert.True(completed == tcs.Task, "3秒以内に TagValueChanged が発火しませんでした。");

                    var raised = await tcs.Task;
                    Assert.Equal(30.0, Assert.IsType<double>(raised.Value), 6);

                    // スレーブ側の現在値にも反映されている
                    var current = slave.GetTagValue("temp");
                    Assert.Equal(30.0, Assert.IsType<double>(current.Value), 6);

                    await master.StopAsync();
                }
                await slave.StopAsync();
            }
        }

        [Fact]
        public async Task Master_writes_and_reads_coil_through_slave()
        {
            int port = TestNet.GetFreeTcpPort();
            using (var slave = new ModbusSlaveAdapter(BuildConfig(port)))
            {
                await slave.StartAsync(CancellationToken.None);

                using (var master = BuildMaster(BuildConfig(port)))
                {
                    await master.StartAsync(CancellationToken.None);

                    await master.WriteTagAsync("run", true, CancellationToken.None);
                    var value = await master.ReadTagAsync("run", CancellationToken.None);
                    Assert.True(Assert.IsType<bool>(value.Value));
                    Assert.True(Assert.IsType<bool>(slave.GetTagValue("run").Value));

                    await master.StopAsync();
                }
                await slave.StopAsync();
            }
        }

        [Fact]
        public async Task SetTagValue_does_not_raise_TagValueChanged()
        {
            int port = TestNet.GetFreeTcpPort();
            using (var slave = new ModbusSlaveAdapter(BuildConfig(port)))
            {
                int raised = 0;
                slave.TagValueChanged += (s, e) => Interlocked.Increment(ref raised);

                await slave.StartAsync(CancellationToken.None);
                slave.SetTagValue("temp", 12.3); // ホスト書込は発火しない
                await Task.Delay(200);

                Assert.Equal(0, raised);
                await slave.StopAsync();
            }
        }
    }
}
