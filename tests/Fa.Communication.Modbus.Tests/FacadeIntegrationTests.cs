using System;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication;
using Fa.Communication.Abstractions;
using Xunit;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>統合ファサード <see cref="ModbusAdapters"/> の検証（Phase 5）。</summary>
    public class FacadeIntegrationTests
    {
        private static string SampleJson(int port) => $@"
        {{
          ""host"": ""127.0.0.1"",
          ""port"": {port},
          ""unitId"": 1,
          ""pollIntervalMs"": 100,
          ""timeoutMs"": 2000,
          ""tags"": [
            {{ ""tagId"": ""temp"", ""objectType"": ""HoldingRegister"", ""address"": 0,
               ""valueType"": ""Int16"", ""scale"": 0.1, ""access"": ""ReadWrite"" }}
          ]
        }}";

        [Fact]
        public async Task Facade_creates_master_and_slave_that_interoperate()
        {
            int port = TestNet.GetFreeTcpPort();
            var config = ModbusAdapters.LoadConfig(WriteTempConfig(port));

            using (IFieldDeviceServer slave = ModbusAdapters.CreateSlave(config))
            using (IFieldDeviceAdapter master = ModbusAdapters.CreateMaster(config))
            {
                await slave.StartAsync(CancellationToken.None);
                slave.SetTagValue("temp", 21.0);

                await master.StartAsync(CancellationToken.None);
                var value = await master.ReadTagAsync("temp", CancellationToken.None);

                Assert.True(value.IsGood);
                Assert.Equal(21.0, Assert.IsType<double>(value.Value), 6);

                await master.StopAsync();
                await slave.StopAsync();
            }
        }

        [Fact]
        public void LoadConfig_reads_from_file()
        {
            string path = WriteTempConfig(5502);
            try
            {
                var config = ModbusAdapters.LoadConfig(path);
                Assert.Equal(5502, config.Port);
                Assert.Single(config.Tags);
                Assert.Equal("temp", config.Tags[0].TagId);
            }
            finally
            {
                File.Delete(path);
            }
        }

        private static string WriteTempConfig(int port)
        {
            string path = Path.Combine(Path.GetTempPath(), $"fa-cfg-{Guid.NewGuid():N}.json");
            File.WriteAllText(path, SampleJson(port));
            return path;
        }
    }
}
