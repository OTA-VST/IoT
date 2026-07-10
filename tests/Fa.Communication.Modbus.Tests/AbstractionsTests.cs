using Fa.Communication.Abstractions;
using Xunit;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>
    /// Phase 1: Abstractions 層の骨格が意図通り組み立つことの最小検証。
    /// Master↔Slave ループバック統合テストは Phase 6 で追加する。
    /// </summary>
    public class AbstractionsTests
    {
        [Theory]
        [InlineData(ModbusValueType.Bool, 1)]
        [InlineData(ModbusValueType.Int16, 1)]
        [InlineData(ModbusValueType.UInt16, 1)]
        [InlineData(ModbusValueType.Int32, 2)]
        [InlineData(ModbusValueType.UInt32, 2)]
        [InlineData(ModbusValueType.Float32, 2)]
        public void RegisterCount_matches_value_width(ModbusValueType type, ushort expected)
        {
            var tag = new TagDefinition { TagId = "t", ValueType = type };
            Assert.Equal(expected, tag.RegisterCount);
        }

        [Fact]
        public void TagValue_Good_factory_sets_quality()
        {
            var v = TagValue.Good("t", 42);
            Assert.True(v.IsGood);
            Assert.Equal(42, v.Value);
            Assert.Equal(TagQuality.Good, v.Quality);
        }

        [Fact]
        public void DeviceConfig_defaults_are_sane()
        {
            var c = new DeviceConfig();
            Assert.Equal(502, c.Port);
            Assert.Equal((byte)1, c.UnitId);
            Assert.Empty(c.Tags);
        }
    }
}
