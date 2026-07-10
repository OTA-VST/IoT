using System;

namespace Fa.Communication.Abstractions
{
    /// <summary>
    /// 1タグの読取/書込結果を表す不変値。スケーリング・型変換後の論理値を保持する。
    /// </summary>
    public sealed class TagValue
    {
        public TagValue(string tagId, object value, TagQuality quality, DateTimeOffset timestampUtc)
        {
            TagId = tagId ?? throw new ArgumentNullException(nameof(tagId));
            Value = value;
            Quality = quality;
            TimestampUtc = timestampUtc;
        }

        /// <summary>タグ識別子。</summary>
        public string TagId { get; }

        /// <summary>論理値（型は <see cref="ModbusValueType"/> に対応する CLR 型）。異常時は null の場合がある。</summary>
        public object Value { get; }

        /// <summary>値の品質。</summary>
        public TagQuality Quality { get; }

        /// <summary>値を取得した時刻（UTC）。</summary>
        public DateTimeOffset TimestampUtc { get; }

        public bool IsGood => Quality == TagQuality.Good;

        public static TagValue Good(string tagId, object value)
            => new TagValue(tagId, value, TagQuality.Good, DateTimeOffset.UtcNow);

        public static TagValue Error(string tagId)
            => new TagValue(tagId, null, TagQuality.CommunicationError, DateTimeOffset.UtcNow);

        public override string ToString()
            => $"{TagId}={Value} ({Quality}) @{TimestampUtc:O}";
    }
}
