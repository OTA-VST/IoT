using Fa.Communication.Abstractions;
using Fa.Communication.Modbus;
using Xunit;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>レジスタ⇔タグ変換（型解釈・ワード順・スケーリング）の単体テスト。</summary>
    public class TagCodecTests
    {
        [Fact]
        public void Decode_Int16_with_scale_returns_double()
        {
            var tag = new TagDefinition { TagId = "t", ValueType = ModbusValueType.Int16, Scale = 0.1 };
            var value = TagCodec.DecodeRegisters(tag, new ushort[] { 235 });
            Assert.Equal(23.5, Assert.IsType<double>(value), 6);
        }

        [Fact]
        public void Decode_Int16_negative()
        {
            var tag = new TagDefinition { TagId = "t", ValueType = ModbusValueType.Int16 };
            var value = TagCodec.DecodeRegisters(tag, new ushort[] { 0xFFFF }); // -1
            Assert.Equal((short)-1, Assert.IsType<short>(value));
        }

        [Fact]
        public void Decode_UInt16_identity_keeps_native_type()
        {
            var tag = new TagDefinition { TagId = "t", ValueType = ModbusValueType.UInt16 };
            var value = TagCodec.DecodeRegisters(tag, new ushort[] { 40000 });
            Assert.Equal((ushort)40000, Assert.IsType<ushort>(value));
        }

        [Theory]
        [InlineData(WordOrder.BigEndian, 0x1234, 0x5678, 0x12345678u)]
        [InlineData(WordOrder.LittleEndian, 0x5678, 0x1234, 0x12345678u)]
        public void Decode_UInt32_respects_word_order(WordOrder order, ushort r0, ushort r1, uint expected)
        {
            var tag = new TagDefinition { TagId = "t", ValueType = ModbusValueType.UInt32, WordOrder = order };
            var value = TagCodec.DecodeRegisters(tag, new[] { r0, r1 });
            Assert.Equal(expected, Assert.IsType<uint>(value));
        }

        [Fact]
        public void Float32_round_trips_through_encode_decode()
        {
            var tag = new TagDefinition { TagId = "t", ValueType = ModbusValueType.Float32, WordOrder = WordOrder.BigEndian };
            ushort[] regs = TagCodec.EncodeRegisters(tag, 3.14159f);
            var value = TagCodec.DecodeRegisters(tag, regs);
            Assert.Equal(3.14159f, Assert.IsType<float>(value), 5);
        }

        [Fact]
        public void Encode_Int16_with_scale_produces_raw_register()
        {
            var tag = new TagDefinition { TagId = "t", ValueType = ModbusValueType.Int16, Scale = 0.1 };
            ushort[] regs = TagCodec.EncodeRegisters(tag, 50.0); // 論理値50.0 → 生値500
            Assert.Equal(new ushort[] { 500 }, regs);
        }

        [Fact]
        public void Encode_UInt32_little_endian_splits_correctly()
        {
            var tag = new TagDefinition { TagId = "t", ValueType = ModbusValueType.UInt32, WordOrder = WordOrder.LittleEndian };
            ushort[] regs = TagCodec.EncodeRegisters(tag, 0x12345678u);
            Assert.Equal(new ushort[] { 0x5678, 0x1234 }, regs);
        }
    }
}
