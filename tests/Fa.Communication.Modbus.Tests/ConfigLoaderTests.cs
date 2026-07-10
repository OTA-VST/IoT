using System;
using Fa.Communication.Abstractions;
using Fa.Communication.Configuration;
using Xunit;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>設定ファイル(JSON)読込の単体テスト。</summary>
    public class ConfigLoaderTests
    {
        private const string SampleJson = @"
        {
          ""host"": ""192.168.0.10"",
          ""port"": 502,
          ""unitId"": 3,
          ""pollIntervalMs"": 250,
          ""timeoutMs"": 1500,
          ""retryCount"": 5,
          ""tags"": [
            { ""tagId"": ""temp"", ""objectType"": ""HoldingRegister"", ""address"": 0,
              ""valueType"": ""Int16"", ""scale"": 0.1, ""access"": ""ReadWrite"", ""deadband"": 0.5 },
            { ""tagId"": ""flow"", ""objectType"": ""InputRegister"", ""address"": 10,
              ""valueType"": ""Float32"", ""wordOrder"": ""LittleEndian"" }
          ]
        }";

        [Fact]
        public void FromJson_maps_device_fields()
        {
            var config = DeviceConfigLoader.FromJson(SampleJson);

            Assert.Equal("192.168.0.10", config.Host);
            Assert.Equal(502, config.Port);
            Assert.Equal((byte)3, config.UnitId);
            Assert.Equal(TimeSpan.FromMilliseconds(250), config.PollInterval);
            Assert.Equal(TimeSpan.FromMilliseconds(1500), config.Timeout);
            Assert.Equal(5, config.RetryCount);
            Assert.Equal(2, config.Tags.Count);
        }

        [Fact]
        public void FromJson_maps_tag_with_string_enums()
        {
            var config = DeviceConfigLoader.FromJson(SampleJson);
            var temp = config.Tags[0];

            Assert.Equal("temp", temp.TagId);
            Assert.Equal(ModbusObjectType.HoldingRegister, temp.ObjectType);
            Assert.Equal(ModbusValueType.Int16, temp.ValueType);
            Assert.Equal(0.1, temp.Scale, 6);
            Assert.Equal(TagAccess.ReadWrite, temp.Access);
            Assert.Equal(0.5, temp.Deadband, 6);
        }

        [Fact]
        public void FromJson_applies_defaults_for_omitted_fields()
        {
            var config = DeviceConfigLoader.FromJson(SampleJson);
            var flow = config.Tags[1];

            Assert.Equal(ModbusValueType.Float32, flow.ValueType);
            Assert.Equal(WordOrder.LittleEndian, flow.WordOrder);
            Assert.Equal(1.0, flow.Scale, 6);            // 既定
            Assert.Equal(TagAccess.ReadOnly, flow.Access); // 既定
            Assert.Equal(0.0, flow.Deadband, 6);          // 既定
        }

        [Fact]
        public void FromJson_throws_on_invalid_json()
        {
            Assert.Throws<FormatException>(() => DeviceConfigLoader.FromJson("{ not valid"));
        }

        [Fact]
        public void FromJson_throws_on_tag_without_id()
        {
            const string json = @"{ ""tags"": [ { ""objectType"": ""Coil"", ""address"": 0 } ] }";
            Assert.Throws<FormatException>(() => DeviceConfigLoader.FromJson(json));
        }
    }
}
