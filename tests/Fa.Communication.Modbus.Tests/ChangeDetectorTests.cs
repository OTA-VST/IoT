using Fa.Communication.Abstractions;
using Fa.Communication.Modbus;
using Xunit;

namespace Fa.Communication.Modbus.Tests
{
    /// <summary>不感帯付き変化検出の単体テスト。</summary>
    public class ChangeDetectorTests
    {
        [Fact]
        public void First_sample_is_always_significant()
        {
            var tag = new TagDefinition { TagId = "t", Deadband = 1.0 };
            Assert.True(ChangeDetector.IsSignificant(tag, null, 10.0, hasPrevious: false));
        }

        [Fact]
        public void Change_within_deadband_is_not_significant()
        {
            var tag = new TagDefinition { TagId = "t", Deadband = 1.0 };
            Assert.False(ChangeDetector.IsSignificant(tag, 10.0, 10.5, hasPrevious: true));
        }

        [Fact]
        public void Change_beyond_deadband_is_significant()
        {
            var tag = new TagDefinition { TagId = "t", Deadband = 1.0 };
            Assert.True(ChangeDetector.IsSignificant(tag, 10.0, 12.0, hasPrevious: true));
        }

        [Fact]
        public void Zero_deadband_reports_any_change()
        {
            var tag = new TagDefinition { TagId = "t", Deadband = 0.0 };
            Assert.True(ChangeDetector.IsSignificant(tag, 10.0, 10.0001, hasPrevious: true));
            Assert.False(ChangeDetector.IsSignificant(tag, 10.0, 10.0, hasPrevious: true));
        }

        [Fact]
        public void Bool_changes_are_compared_by_equality()
        {
            var tag = new TagDefinition { TagId = "t", ValueType = ModbusValueType.Bool, Deadband = 5.0 };
            Assert.True(ChangeDetector.IsSignificant(tag, false, true, hasPrevious: true));
            Assert.False(ChangeDetector.IsSignificant(tag, true, true, hasPrevious: true));
        }
    }
}
