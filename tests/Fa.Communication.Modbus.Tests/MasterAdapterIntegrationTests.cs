using System;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication.Abstractions;
using Fa.Communication.Modbus;
using Xunit;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>
    /// ModbusMasterAdapter を in-process スレーブ相手に動かす結合テスト（Phase 2 検証）。
    /// </summary>
    public class MasterAdapterIntegrationTests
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
                TagId = "flow",
                ObjectType = ModbusObjectType.HoldingRegister,
                Address = 10,
                ValueType = ModbusValueType.Float32,
                WordOrder = WordOrder.BigEndian,
                Access = TagAccess.ReadWrite,
            });
            return config;
        }

        private static ModbusMasterAdapter BuildAdapter(DeviceConfig config)
        {
            var channel = new NModbusTcpMasterChannel(config.Host, config.Port, config.Timeout);
            return new ModbusMasterAdapter(config, channel);
        }

        [Fact]
        public async Task ReadTag_decodes_scaled_holding_register()
        {
            using (var slave = new InProcessModbusSlave(UnitId))
            {
                slave.DataStore.HoldingRegisters.WritePoints(0, new ushort[] { 235 }); // 23.5

                var config = BuildConfig(slave.Port);
                using (var adapter = BuildAdapter(config))
                {
                    await adapter.StartAsync(CancellationToken.None);

                    var value = await adapter.ReadTagAsync("temp", CancellationToken.None);

                    Assert.True(value.IsGood);
                    Assert.Equal(23.5, Assert.IsType<double>(value.Value), 6);

                    await adapter.StopAsync();
                }
            }
        }

        [Fact]
        public async Task WriteTag_then_ReadTag_round_trips_float()
        {
            using (var slave = new InProcessModbusSlave(UnitId))
            {
                var config = BuildConfig(slave.Port);
                using (var adapter = BuildAdapter(config))
                {
                    await adapter.StartAsync(CancellationToken.None);

                    await adapter.WriteTagAsync("flow", 3.14f, CancellationToken.None);
                    var value = await adapter.ReadTagAsync("flow", CancellationToken.None);

                    Assert.Equal(3.14f, Assert.IsType<float>(value.Value), 4);

                    await adapter.StopAsync();
                }
            }
        }

        [Fact]
        public async Task Polling_raises_TagValueChanged()
        {
            using (var slave = new InProcessModbusSlave(UnitId))
            {
                slave.DataStore.HoldingRegisters.WritePoints(0, new ushort[] { 100 }); // temp=10.0

                var config = BuildConfig(slave.Port);
                using (var adapter = BuildAdapter(config))
                {
                    var tcs = new TaskCompletionSource<TagValue>();
                    adapter.TagValueChanged += (s, e) =>
                    {
                        if (e.Value.TagId == "temp")
                            tcs.TrySetResult(e.Value);
                    };

                    await adapter.StartAsync(CancellationToken.None);

                    var completed = await Task.WhenAny(tcs.Task, Task.Delay(TimeSpan.FromSeconds(3)));
                    Assert.True(completed == tcs.Task, "3秒以内に TagValueChanged が発火しませんでした。");
                    var raised = await tcs.Task;
                    Assert.Equal(10.0, Assert.IsType<double>(raised.Value), 6);

                    await adapter.StopAsync();
                }
            }
        }

        [Fact]
        public async Task WriteTag_on_read_only_tag_throws()
        {
            using (var slave = new InProcessModbusSlave(UnitId))
            {
                var config = BuildConfig(slave.Port);
                config.Tags.Add(new TagDefinition
                {
                    TagId = "ro",
                    ObjectType = ModbusObjectType.InputRegister,
                    Address = 0,
                    ValueType = ModbusValueType.UInt16,
                    Access = TagAccess.ReadOnly,
                });

                using (var adapter = BuildAdapter(config))
                {
                    await adapter.StartAsync(CancellationToken.None);
                    await Assert.ThrowsAsync<InvalidOperationException>(
                        () => adapter.WriteTagAsync("ro", (ushort)1, CancellationToken.None));
                    await adapter.StopAsync();
                }
            }
        }
    }
}
